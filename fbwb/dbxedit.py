# -*- coding: utf-8 -*-
"""Edit binary .dbx files: parse into nodes, change values, write back.

The XML that dbx.to_xml produces has exactly one line per node (opening tag, leaf, or closing tag).
apply_xml() takes that XML after a person edited it, matches it line by line against the original
file, and writes the changed values back into the binary. The structure (which nodes exist and their
order) must stay the same; values, attribute values (such as ref="...") and text may change.
Python 2.7 and 3.x.
"""
from __future__ import print_function

import copy
import difflib
import re
import struct

from . import dbx

HEADER = b'{binary}'


class DbxEditError(Exception):
    pass


# ---------------------------------------------------------------- low level
class _Reader(object):
    def __init__(self, data, pos):
        self.d = data
        self.p = pos

    def byte(self):
        if self.p >= len(self.d):
            raise EOFError
        b = self.d[self.p:self.p + 1]
        self.p += 1
        return ord(b)

    def read(self, n):
        out = self.d[self.p:self.p + n]
        if len(out) < n:
            raise EOFError
        self.p += n
        return out

    def r128(self):
        result = shift = 0
        while True:
            b = self.byte()
            result |= (b & 127) << shift
            shift += 7
            if not b >> 7:
                return result


def _w128(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        if n:
            out.append(b | 128)
        else:
            out.append(b)
            return bytes(out)


class Node(object):
    """One line of the XML. kind: 'open', 'close', 'string', 'array', 'byte'."""
    __slots__ = ('kind', 'prefix', 'tb', 'attrs', 'extra', 'value', 'nl', 'raws')

    def __init__(self, kind):
        self.kind = kind
        self.prefix = 0       # string index of the tag name
        self.tb = 0           # type/attribute-count byte
        self.attrs = []       # [(name index, value index)]
        self.extra = b''      # the unknown byte some kinds carry
        self.value = None     # string index (string) / byte value (byte)
        self.nl = 0           # element size (array)
        self.raws = []        # raw element bytes (array)


class Doc(object):
    def __init__(self, data):
        if data[:8] != HEADER:
            raise DbxEditError('not a binary dbx file')
        self.original = data
        tot, self.zero, rel, n = struct.unpack('>IIII', data[8:24])
        offs = struct.unpack('>' + 'I' * n, data[24:24 + 4 * n])
        base = 24 + 4 * n
        lens = [offs[i + 1] - offs[i] for i in range(n - 1)] + [rel - 4 * n - offs[-1]]
        self.strings = [data[base + offs[i]: base + offs[i] + lens[i]][:-1].decode('latin-1') for i in range(n)]
        # strings whose stored bytes are not "text + one zero" cannot be re-created: keep the raw blob
        self._raw_table = data[24:24 + rel]
        self._table_dirty = False
        self.nodes = []
        r = _Reader(data, 8 + 16 + rel)
        if 8 + 16 + rel != tot:
            # some files may differ; we only rely on rel
            pass
        self._parse(r)
        self.trailer = data[r.p:]

    def _parse(self, r):
        level = 0
        try:
            while True:
                p = r.r128()
                if p == 0:
                    level -= 1
                    self.nodes.append(Node('close'))
                    if level == 0:
                        break
                    continue
                tb = r.byte()
                typ, na = tb >> 4, tb & 15
                attrs = [(r.r128(), r.r128()) for _ in range(na)]
                if typ == 0xa:
                    nd = Node('open')
                    nd.extra = r.read(1)
                    level += 1
                elif typ == 2:
                    nd = Node('string')
                    nd.value = r.r128()
                elif typ == 7:
                    nd = Node('array')
                    nn, nd.nl = r.r128(), r.r128()
                    nd.raws = [r.read(nd.nl) for _ in range(nn)]
                else:
                    nd = Node('byte')
                    nd.extra = r.read(1)
                    nd.value = r.byte()
                nd.prefix, nd.tb, nd.attrs = p, tb, attrs
                self.nodes.append(nd)
        except EOFError:
            pass

    # ------------------------------------------------------------ strings
    def sidx(self, text):
        """Index of a string, adding it to the table when it is new."""
        try:
            return self.strings.index(text)
        except ValueError:
            self.strings.append(text)
            self._table_dirty = True
            return len(self.strings) - 1

    # ------------------------------------------------------------ write
    def to_bytes(self):
        if self._table_dirty:
            blobs = [s.encode('latin-1') + b'\0' for s in self.strings]
            offs, pos = [], 0
            for b in blobs:
                offs.append(pos)
                pos += len(b)
            table = struct.pack('>' + 'I' * len(offs), *offs) + b''.join(blobs)
        else:
            table = self._raw_table
        body = bytearray()
        for nd in self.nodes:
            if nd.kind == 'close':
                body += b'\0'
                continue
            body += _w128(nd.prefix) + struct.pack('B', nd.tb)
            for a, b in nd.attrs:
                body += _w128(a) + _w128(b)
            if nd.kind == 'open':
                body += nd.extra
            elif nd.kind == 'string':
                body += _w128(nd.value)
            elif nd.kind == 'array':
                body += _w128(len(nd.raws)) + _w128(nd.nl) + b''.join(nd.raws)
            else:
                body += nd.extra + struct.pack('B', nd.value)
        rel = len(table)
        head = HEADER + struct.pack('>IIII', 24 + rel, self.zero, rel, len(self.strings))
        return head + table + bytes(body) + self.trailer

    # ------------------------------------------------------------ edit through XML
    def xml(self):
        return dbx.to_xml(self.to_bytes())

    def apply_xml(self, edited):
        """Applies an edited copy of xml() and returns a list of change descriptions.

        Values may change on any line. Single item lines may also be added or removed: an added line must
        look like the line above or below it (same tag and attribute names), e.g. one more <item ref="..." />
        in a list. Blocks (opening/closing tags) cannot be added or removed."""
        old = _body_lines(self.xml())
        new = _body_lines(edited)
        if len(new) == len(old):
            changes = []
            for i, (nd, o, n) in enumerate(zip(self.nodes, old, new)):
                if o != n:
                    changes.append(self._apply_line(nd, o.strip(), n.strip(), i + 2))
            return changes
        changes, out = [], []
        for tag, i1, i2, j1, j2 in line_ops(old, new):
            if tag == 'equal':
                out.extend(self.nodes[i1:i2])
                continue
            k = min(i2 - i1, j2 - j1) if tag == 'replace' else 0
            for t in range(k):
                nd = self.nodes[i1 + t]
                if old[i1 + t] != new[j1 + t]:
                    changes.append(self._apply_line(nd, old[i1 + t].strip(), new[j1 + t].strip(), j1 + t + 2))
                out.append(nd)
            for t in range(i1 + k, i2):                      # removed lines
                nd = self.nodes[t]
                if nd.kind in ('open', 'close'):
                    raise DbxEditError('Line %d: only single item lines can be removed, not the start or end '
                                       'of a block:\n  %s' % (t + 2, old[t].strip()))
                changes.append('removed line %d: %s' % (t + 2, old[t].strip()))
            added = [new[t].strip() for t in range(j1 + k, j2)]
            if added and any(_is_tag_line(x) for x in added):
                n_ = len(added)
                out.extend(self._clone_block(out, added, j1 + k + 2, new[j1 + k - n_:j1 + k]))
                changes.append('added block at line %d: %s' % (j1 + k + 2, ' '.join(added[:2])[:120]))
                continue
            for t in range(j1 + k, j2):                      # added lines
                tmpl = None
                for cand in ([out[-1]] if out else []) + ([self.nodes[i2]] if i2 < len(self.nodes) else []):
                    if cand.kind in ('string', 'byte'):
                        tmpl = cand
                        break
                line = new[t].strip()
                pn = _split_line(line)
                if tmpl is None or pn is None or pn[2] is None:
                    raise DbxEditError('Line %d: an added line must be a single item that looks like the line above '
                                       'or below it (for example one more <item ref="..." /> in a list):\n  %s'
                                       % (t + 2, line))
                tname = self.strings[tmpl.prefix]
                tattrs = [self.strings[a] for a, _ in tmpl.attrs]
                if pn[0] != tname or [k_ for k_, _ in pn[1]] != tattrs:
                    raise DbxEditError('Line %d: an added line must have the same tag and attribute names as the '
                                       'line next to it (<%s %s>):\n  %s'
                                       % (t + 2, tname, ' '.join('%s="..."' % x for x in tattrs), line))
                nd = copy.copy(tmpl)
                nd.attrs = [(a, self.sidx(v)) for (a, _), (_k, v) in zip(tmpl.attrs, pn[1])]
                if nd.kind == 'string':
                    nd.value = self.sidx(pn[2])
                else:
                    self._set_value(nd, '', pn[2], t + 2)
                out.append(nd)
                changes.append('added line %d: %s' % (t + 2, line))
        self.nodes = out
        return changes

    def insert_block_after(self, line_text_index, lines):
        """Adds a new list entry after the entry that contains body line line_text_index (0-based, as in
        _body_lines(self.xml())). The entry is copied and given the values in lines (one XML line each, same
        shape as that entry). '{index}' / '{index-1}' in lines become the new entry's position in its list."""
        nodes = self.nodes
        i = line_text_index
        if nodes[i].kind == 'open':
            start = i
        else:                                            # walk back to the opening of the enclosing entry
            depth, start = 0, i
            while start > 0:
                start -= 1
                if nodes[start].kind == 'close':
                    depth += 1
                elif nodes[start].kind == 'open':
                    if depth == 0:
                        break
                    depth -= 1
        depth, end = 0, start
        while True:                                      # matching close of that entry
            end += 1
            if nodes[end].kind == 'open':
                depth += 1
            elif nodes[end].kind == 'close':
                if depth == 0:
                    break
                depth -= 1
        tmpl = nodes[start:end + 1]
        # position of the new entry among its siblings
        n, depth, j = 0, 0, end + 1
        while j > 0:
            j -= 1
            nd = nodes[j]
            if nd.kind == 'close':
                depth += 1
            elif nd.kind == 'open':
                if depth == 0:
                    break                                # the list's own opening
                if depth == 1 and nd.prefix == tmpl[0].prefix:
                    n += 1
                depth -= 1
        lines = [l.replace('{index-1}', str(n - 1)).replace('{index}', str(n)) for l in lines]
        body = _body_lines(self.xml())
        made = self._clone_block(tmpl, lines, line_text_index + 2, body[start:end + 1])
        self.nodes = nodes[:end + 1] + made + nodes[end + 1:]
        return n

    def remove_block(self, line_text_index):
        """Takes out the list entry that contains this body line (0-based, as in insert_block_after)."""
        nodes, depth, start = self.nodes, 0, line_text_index
        if nodes[start].kind != 'open':
            while True:
                start -= 1
                if start < 0:
                    raise DbxEditError('This line is not in a list entry.')
                if nodes[start].kind == 'close':
                    depth += 1
                elif nodes[start].kind == 'open':
                    if depth == 0:
                        break
                    depth -= 1
        depth, end = 0, start
        while True:
            end += 1
            if nodes[end].kind == 'open':
                depth += 1
            elif nodes[end].kind == 'close':
                if depth == 0:
                    break
                depth -= 1
        self.nodes = nodes[:start] + nodes[end + 1:]

    def _clone_block(self, out, lines, lineno, tmpl_lines=None):
        """Added lines that open and close tags: a new list entry (e.g. one more <complex> in an array). It must
        have the same shape as the lines just before it (same tags and attribute names, line by line); that
        entry's nodes are copied and given the new values."""
        n = len(lines)
        tmpl = out[-n:] if len(out) >= n else []
        tmpl_lines = tmpl_lines or [None] * n
        if len(tmpl) != n or tmpl[0].kind != 'open' or tmpl[-1].kind != 'close':
            raise DbxEditError('Line %d: an added block must look exactly like the block just before it '
                               '(one more entry in the same list).' % lineno)
        made = []
        for i, (nd, line, tline) in enumerate(zip(tmpl, lines, tmpl_lines)):
            if nd.kind == 'close':
                if not line.startswith('</'):
                    raise DbxEditError('Line %d: expected a closing tag here, like the block above:\n  %s'
                                       % (lineno + i, line))
                made.append(copy.copy(nd))
                continue
            pn = _split_line(line)
            name = self.strings[nd.prefix]
            tattrs = [self.strings[a] for a, _ in nd.attrs]
            if pn is None or pn[0] != name or [k_ for k_, _ in pn[1]] != tattrs:
                raise DbxEditError('Line %d: in an added block every line must match the block above '
                                   '(<%s %s>):\n  %s' % (lineno + i, name, ' '.join('%s="..."' % x for x in tattrs), line))
            c = copy.copy(nd)
            c.attrs = [(a, self.sidx(v)) for (a, _), (_k, v) in zip(nd.attrs, pn[1])]
            if nd.kind == 'string' and pn[2] is not None:
                c.value = self.sidx(pn[2])
            elif nd.kind == 'byte' and pn[2] is not None:
                self._set_value(c, '', pn[2], lineno + i)
            elif nd.kind == 'array':
                c.raws = list(nd.raws)
                if pn[2] is not None and tline is not None:
                    tp = _split_line(tline.strip())
                    if tp and tp[2] is not None and tp[2] != pn[2]:
                        self._set_value(c, tp[2], pn[2], lineno + i)
            made.append(c)
        return made

    def _apply_line(self, nd, old, new, lineno):
        po, pn = _split_line(old), _split_line(new)
        if po is None or pn is None or po[0] != pn[0] or [k for k, _ in po[1]] != [k for k, _ in pn[1]]:
            raise DbxEditError('Line %d: only values can change; the tag and attribute names must stay the same.\n'
                               '  was: %s\n  now: %s' % (lineno, old, new))
        tag, oattrs, otext = po
        _t, nattrs, ntext = pn
        desc = []
        for j, ((k, ov), (_k, nv)) in enumerate(zip(oattrs, nattrs)):
            if ov != nv:
                nd.attrs[j] = (nd.attrs[j][0], self.sidx(nv))
                desc.append('%s="%s"' % (k, nv))
        if otext != ntext:
            self._set_value(nd, otext, ntext, lineno)
            desc.append(ntext if len(ntext) < 80 else ntext[:77] + '...')
        name = dict(nattrs).get('name') or tag
        return 'line %d %s: %s' % (lineno, name, ', '.join(desc))

    def _set_value(self, nd, otext, ntext, lineno):
        if nd.kind == 'string':
            nd.value = self.sidx(ntext)
        elif nd.kind == 'byte':
            t = ntext.strip().lower()
            if t in ('true', 'false'):
                nd.value = 1 if t == 'true' else 0
            else:
                try:
                    v = int(t)
                except ValueError:
                    raise DbxEditError('Line %d: expected true, false or a whole number, got "%s".' % (lineno, ntext))
                if not 0 <= v <= 255:
                    raise DbxEditError('Line %d: %d is out of range (0-255).' % (lineno, v))
                nd.value = v
        elif nd.kind == 'array':
            ov, nv = otext.split('/'), ntext.split('/')
            if len(ov) != len(nv):
                raise DbxEditError('Line %d: this list has %d values; keep the same number (separated by /).'
                                   % (lineno, len(ov)))
            floaty = any('.' in x or 'e' in x.lower() for x in ov if x not in ('*zero*', '*nonzero*'))
            for k, (a, b) in enumerate(zip(ov, nv)):
                if a == b:
                    continue
                nd.raws[k] = _pack(nd.nl, a, b, lineno, floaty)
        else:
            raise DbxEditError('Line %d: this line has no value to change.' % lineno)


def _is_tag_line(line):
    """True for a line that only opens or closes a block: <complex>, <instance ...>, </complex>."""
    line = line.strip()
    return line.startswith('</') or (line.startswith('<') and line.endswith('>') and not line.endswith('/>')
                                     and '</' not in line)


def _body_lines(text):
    lines = text.splitlines()
    if lines and lines[0].startswith('<?xml'):
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def line_ops(old, new):
    """Opcodes like difflib's. Early Python 2.7 builds (2.7.0) have no autojunk switch, and with it on,
    difflib ignores lines that repeat often (like </complex>), so there we use our own matcher."""
    try:
        return difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
    except TypeError:
        return _simple_ops(old, new)


def _simple_ops(old, new, look=200, confirm=3):
    """Line alignment for edits that change, add or remove a few lines: walks both lists and, where they
    differ, picks the smallest insert or delete after which the next few lines agree again."""
    ops, i, j = [], 0, 0
    n, m = len(old), len(new)

    def agrees(a, b):
        k = 0
        while k < confirm and a + k < n and b + k < m:
            if old[a + k] != new[b + k]:
                return False
            k += 1
        return k == confirm or (a + k == n and b + k == m)

    def emit(tag, i1, i2, j1, j2):
        if ops and ops[-1][0] == tag and ops[-1][2] == i1 and ops[-1][4] == j1:
            ops[-1] = (tag, ops[-1][1], i2, ops[-1][3], j2)
        else:
            ops.append((tag, i1, i2, j1, j2))

    while i < n or j < m:
        if i < n and j < m and old[i] == new[j]:
            emit('equal', i, i + 1, j, j + 1)
            i += 1
            j += 1
            continue
        best = None
        for k in range(1, look + 1):
            if j + k <= m and i < n and agrees(i, j + k):          # k lines added
                best = ('insert', 0, k)
                break
            if i + k <= n and j < m and agrees(i + k, j):          # k lines removed
                best = ('delete', k, 0)
                break
        if best is None:
            if i < n and j < m:                                    # a changed line
                emit('replace', i, i + 1, j, j + 1)
                i += 1
                j += 1
            elif j < m:
                emit('insert', i, i, j, m)
                j = m
            else:
                emit('delete', i, n, j, j)
                i = n
            continue
        tag, d, a = best
        emit(tag, i, i + d, j, j + a)
        i += d
        j += a
    return ops


def patch_lines(orig, edited, target):
    """Applies the edit orig -> edited to another copy of the file (target). All lists of lines.
    Returns the new lines, or None when the copy differs where the edit touches it."""
    if len(target) != len(orig):
        return None
    if len(edited) == len(orig):
        out = list(target)
        for i, (o, n) in enumerate(zip(orig, edited)):
            if o != n:
                if target[i] != o:
                    return None
                out[i] = n
        return out
    out = []
    for tag, i1, i2, j1, j2 in line_ops(orig, edited):
        if tag == 'equal':
            out.extend(target[i1:i2])
            continue
        lo, hi = max(i1 - 1, 0), min(i2 + 1, len(orig))     # the touched lines and one line either side
        if target[lo:hi] != orig[lo:hi]:
            return None
        out.extend(edited[j1:j2])
    return out


_TAG = re.compile(r'^<\s*([A-Za-z_][\w.\-]*)((?:\s+[\w.\-]+="[^"]*")*)\s*(/?)>(.*)$')
_ATTR = re.compile(r'([\w.\-]+)="([^"]*)"')


def _split_line(line):
    """'<field name="X">v</field>' -> ('field', [('name','X')], 'v'). Closing tags -> (tag, [], None)."""
    if line.startswith('</'):
        return (line[2:-1].strip(), [], None)
    m = _TAG.match(line)
    if not m:
        return None
    tag, attrs, selfclose, rest = m.groups()
    attrs = _ATTR.findall(attrs)
    if selfclose:
        return (tag, attrs, '')
    end = '</' + tag + '>'
    if rest.endswith(end):
        return (tag, attrs, rest[:-len(end)])
    return (tag, attrs, None)         # opening tag of a block


def _pack(nl, old_tok, tok, lineno, floaty=False):
    tok = tok.strip()
    if tok in ('*zero*',):
        return b'\0' * nl
    if tok == '*nonzero*':
        return b'\xcd' * nl
    try:
        if nl == 8:
            return struct.pack('>d', float(tok))
        if nl == 2:
            return struct.pack('>H', int(tok))
        if nl == 4:
            # follow how the original value was shown: whole numbers stay ints, others are floats
            # whole numbers stay whole unless the value had or has a decimal point, or its list holds decimals
            looks_int = (not floaty and re.match(r'^-?\d+$', old_tok.strip()) is not None
                         and re.match(r'^-?\d+$', tok) is not None)
            if looks_int:
                return struct.pack('>i', int(tok))
            return struct.pack('>f', float(tok))
    except (ValueError, struct.error):
        pass
    raise DbxEditError('Line %d: "%s" is not a valid number here.' % (lineno, tok))
