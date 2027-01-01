# -*- coding: utf-8 -*-
"""Reading and writing Frostbite 1 .fbrb archives (Bad Company 2 PC).

Works on Python 2.7 and 3.x.

Layout of an .fbrb file:
    "FbRB"  u32 size_of_part1 (big endian)
    part1:  gzip of the file table
    part2:  payload, gzip compressed when the table's compressed flag is set

Uncompressed file table:
    u32 version, u32 strings_length, strings (null terminated),
    u32 entry_count, entry_count * 6 u32:
        name_offset, flags, payload_offset, size, size_again, type_offset
    u8 payload_compressed, u32 payload_total_size
"""
from __future__ import print_function

import gzip
import io
import os
import struct
import time
import zlib

MAGIC = b'FbRB'
CHUNK = 1 << 20


class FbrbError(Exception):
    pass


def _u32(data, pos):
    return struct.unpack('>I', data[pos:pos + 4])[0]


class Entry(object):
    __slots__ = ('name', 'type', 'flags', 'offset', 'size', 'archive')

    def __init__(self, name, typ, flags, offset, size, archive=None):
        self.name = name
        self.type = typ
        self.flags = flags
        self.offset = offset
        self.size = size
        self.archive = archive

    @property
    def is_deleted(self):
        return self.type == '*deleted*'

    @property
    def display_name(self):
        """Name the way BFBC2 Toolkit / fbrb.pyw write it to disk.

        .res files get their resource type as extension
        (RU_rgl_AEK971_Mesh.res + SkinnedMeshSet -> RU_rgl_AEK971_Mesh.skinnedmeshset).
        """
        base, ext = os.path.splitext(self.name)
        t = self.type
        if t == '*deleted*':
            return self.name + 'deleted' if ext in ('.dbx', '.bin', '.dbmanifest') else base + '.resdeleted'
        if t == '<non-resource>':
            return base + '.nonres' if ext == '.res' else self.name
        return base + '.' + t.lower()

    def __repr__(self):
        return '<Entry %s %s %d>' % (self.name, self.type, self.size)


class Archive(object):
    """An .fbrb archive. Opening it reads only the small file table."""

    def __init__(self, path):
        self.path = path
        self.version = 2
        self.compressed = True
        self.entries = []
        self._read_table()

    def _read_table(self):
        f = open(self.path, 'rb')
        try:
            if f.read(4) != MAGIC:
                raise FbrbError('not an fbrb archive: %s' % self.path)
            n = struct.unpack('>I', f.read(4))[0]
            raw = f.read(n)
        finally:
            f.close()
        self.payload_start = 8 + n
        p1 = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        self.version, sl = struct.unpack('>II', p1[:8])
        strings = p1[8:8 + sl]
        pos = 8 + sl
        count = _u32(p1, pos)
        pos += 4

        def s(off):
            return strings[off:strings.index(b'\0', off)].decode('latin-1')

        entries = []
        for _ in range(count):
            no, fl, off, sz, _usz, to = struct.unpack('>6I', p1[pos:pos + 24])
            pos += 24
            entries.append(Entry(s(no), s(to), fl, off, sz, self))
        trailer = p1[pos:]
        self.compressed = bool(trailer[0:1] == b'\x01') if trailer else True
        self.entries = entries

    @property
    def name(self):
        return os.path.splitext(os.path.basename(self.path))[0]

    def find(self, name):
        for e in self.entries:
            if e.name == name or e.display_name == name:
                return e
        return None

    # ---- payload -------------------------------------------------------
    def _payload_stream(self):
        """Yields (position, bytes) chunks of the uncompressed payload."""
        f = open(self.path, 'rb')
        try:
            f.seek(self.payload_start)
            pos = 0
            if not self.compressed:
                while True:
                    block = f.read(CHUNK)
                    if not block:
                        return
                    yield pos, block
                    pos += len(block)
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            while True:
                block = f.read(CHUNK)
                if not block:
                    tail = d.flush()
                    if tail:
                        yield pos, tail
                    return
                out = d.decompress(block)
                _yield_gui()
                if out:
                    yield pos, out
                    pos += len(out)
        finally:
            f.close()

    def read_many(self, entries):
        """Returns {entry: bytes} for the given entries in one pass over the payload."""
        wanted = sorted(entries, key=lambda e: e.offset)
        result = {}
        if not wanted:
            return result
        bufs = dict((id(e), []) for e in wanted)
        end = max(e.offset + e.size for e in wanted)
        todo, going = 0, []                                   # wanted is in file order: only look at what this block can hold
        for pos, block in self._payload_stream():
            bend = pos + len(block)
            while todo < len(wanted) and wanted[todo].offset < bend:
                going.append(wanted[todo])
                todo += 1
            for e in going:
                s, t = e.offset, e.offset + e.size
                if t > pos:
                    bufs[id(e)].append(block[max(s, pos) - pos:min(t, bend) - pos])
            going = [e for e in going if e.offset + e.size > bend]
            if bend >= end:
                break
        for e in wanted:
            data = b''.join(bufs[id(e)])
            if len(data) != e.size:
                raise FbrbError('archive is truncated reading %s' % e.name)
            result[e] = data
        return result

    def read(self, entry):
        return self.read_many([entry])[entry]

    def read_all(self):
        return self.read_many(self.entries)

    def extract(self, folder, entries=None, progress=None):
        """Extracts to folder using toolkit-style names. Returns written paths."""
        entries = list(entries if entries is not None else self.entries)
        data = self.read_many(entries)
        out = []
        for i, e in enumerate(entries):
            parts = e.display_name.replace('\\', '/').split('/')
            if any(p in ('', '.', '..') or ':' in p for p in parts):       # nothing may land outside the folder
                raise FbrbError('This archive holds an unsafe file name, so it was not extracted: %s' % e.display_name)
            path = os.path.join(folder, *parts)
            d = os.path.dirname(path)
            if d and not os.path.isdir(d):
                os.makedirs(d)
            fh = open(path, 'wb')
            fh.write(data[e])
            fh.close()
            out.append(path)
            if progress:
                progress(i + 1, len(entries))
        return out


def write_archive(path, entries_data, version=2, compressed=True, level=6):
    """Writes an archive.

    entries_data: list of (name, type, flags, bytes), in the order to store them.
    """
    strings = bytearray()
    index = {}

    def add(text):
        if text not in index:
            index[text] = len(strings)
            strings.extend(text.encode('latin-1') + b'\0')
        return index[text]

    table = bytearray()
    payload = io.BytesIO()
    pos = 0
    for name, typ, flags, data in entries_data:
        no = add(name)
        to = add(typ)
        table.extend(struct.pack('>6I', no, flags, pos, len(data), len(data), to))
        payload.write(data)
        pos += len(data)
    p1 = (struct.pack('>II', version, len(strings)) + bytes(strings) +
          struct.pack('>I', len(entries_data)) + bytes(table) +
          (b'\x01' if compressed else b'\x00') + struct.pack('>I', pos))
    c1 = _gzip(p1, level)
    p2 = payload.getvalue()
    c2 = _gzip(p2, level) if compressed else p2
    tmp = path + '.tmp'
    fh = open(tmp, 'wb')
    fh.write(MAGIC + struct.pack('>I', len(c1)) + c1 + c2)
    fh.close()
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)


def _gzip(data, level):
    buf = io.BytesIO()
    g = gzip.GzipFile(fileobj=buf, mode='wb', compresslevel=level, mtime=0)
    g.write(data)
    g.close()
    return buf.getvalue()


def replace_files(src_path, dst_path, replacements, level=6):
    """Copies an archive, swapping the contents of the named files.

    replacements: {archive_file_name: bytes}  (names as stored, e.g. ...Mesh.res)
    Returns the list of names that were replaced.
    """
    arc = Archive(src_path)
    data = arc.read_all()
    done = []
    rows = []
    for e in arc.entries:
        if e.name in replacements:
            rows.append((e.name, e.type, e.flags, replacements[e.name]))
            done.append(e.name)
        else:
            rows.append((e.name, e.type, e.flags, data[e]))
    write_archive(dst_path, rows, arc.version, arc.compressed, level)
    return done


def modify_archive(src_path, dst_path, replace=None, add=None, level=None, remove=None):
    """Copies an archive with some files replaced and some added, streaming the payload
    so even multi-hundred-MB archives (level-00) use little memory.

    replace: {stored_name: bytes} for files that already exist
    add:     list of (stored_name, type, bytes) for new files (or to revive a deleted marker)
    remove:  stored names to leave out (for example files a mod moves to another archive)
    Returns (replaced_names, added_names).
    """
    remove = set(remove or ())
    replace = dict(replace or {})
    add = list(add or [])
    arc = Archive(src_path)
    if level is None:
        level = 6 if os.path.getsize(src_path) < 64 * 1024 * 1024 else 3
    add_map = dict((n, (t, d)) for n, t, d in add)
    rows = []        # (name, type, flags, source entry or None, new bytes or None)
    done, added = [], []
    for e in arc.entries:
        if e.name in remove:
            continue
        if e.name in add_map:
            t, d = add_map.pop(e.name)
            rows.append((e.name, t, 0x10000, None, d))
            added.append(e.name)
        elif e.name in replace and e.type != '*deleted*':
            rows.append((e.name, e.type, e.flags, None, replace[e.name]))
            done.append(e.name)
        else:
            rows.append((e.name, e.type, e.flags, e, None))
    for n, t, d in add:
        if n in add_map:
            rows.append((n, t, 0x10000, None, d))
            added.append(n)

    # file table
    strings = bytearray()
    index = {}

    def sidx(text):
        if text not in index:
            index[text] = len(strings)
            strings.extend(text.encode('latin-1') + b'\0')
        return index[text]
    table = bytearray()
    pos = 0
    for name, typ, flags, src, data in rows:
        size = src.size if src is not None else len(data)
        table.extend(struct.pack('>6I', sidx(name), flags, pos, size, size, sidx(typ)))
        pos += size
    p1 = (struct.pack('>II', arc.version, len(strings)) + bytes(strings) +
          struct.pack('>I', len(rows)) + bytes(table) +
          (b'\x01' if arc.compressed else b'\x00') + struct.pack('>I', pos))
    c1 = _gzip(p1, level)

    tmp = dst_path + '.tmp'
    out = open(tmp, 'wb')
    try:
        out.write(MAGIC + struct.pack('>I', len(c1)) + c1)
        sink = gzip.GzipFile(fileobj=out, mode='wb', compresslevel=level, mtime=0) if arc.compressed else out
        kept = [r[3] for r in rows if r[3] is not None]
        in_order = all(kept[i].offset <= kept[i + 1].offset for i in range(len(kept) - 1))
        if in_order:
            _stream_rows(arc, rows, sink)
        else:
            data = arc.read_many(kept)
            for name, typ, flags, src, new in rows:
                sink.write(new if src is None else data[src])
        if sink is not out:
            sink.close()
    finally:
        out.close()
    if os.path.exists(dst_path):
        os.remove(dst_path)
    os.rename(tmp, dst_path)
    return done, added


def _yield_gui():
    """Lets other threads (the window) run: Python 2's lock otherwise starves them during long rewrites."""
    time.sleep(0.001)


class _BatchWriter(object):
    """Collects small writes into ~1 MB blocks: far fewer calls into gzip."""

    def __init__(self, sink, size=1 << 20):
        self.sink, self.size, self.buf = sink, size, bytearray()

    def write(self, data):
        self.buf += data
        if len(self.buf) >= self.size:
            self.flush()

    def flush(self):
        if self.buf:
            self.sink.write(bytes(self.buf))
            self.buf = bytearray()
            _yield_gui()


def _stream_rows(arc, rows, sink):
    """Writes rows in order, copying kept files straight from the source payload stream."""
    out = _BatchWriter(sink)
    stream = arc._payload_stream()
    buf = bytearray()
    buf_start = 0            # payload offset of buf[0]
    pos = 0                  # bytes of buf already used (dropped only now and then, not per file)
    for name, typ, flags, src, new in rows:
        if src is None:
            out.write(new)
            continue
        start, end = src.offset, src.offset + src.size
        while buf_start + len(buf) < end:
            try:
                _pos, block = next(stream)
            except StopIteration:
                raise FbrbError('archive is truncated reading %s' % src.name)
            if pos > (1 << 22) and pos > len(buf) // 2:
                del buf[:pos]
                buf_start += pos
                pos = 0
            buf.extend(block)
        a, b = start - buf_start, end - buf_start
        out.write(memoryview(buf)[a:b])
        pos = b
    out.flush()
    for _ in stream:
        pass
