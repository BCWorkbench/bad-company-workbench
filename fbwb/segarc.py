# -*- coding: utf-8 -*-
"""Fast archive rebuilds for big .fbrb archives.

A rebuild normally decompresses the whole original payload and compresses it again (tens of seconds for a
level archive), even when a mod changes three files out of 14,000. Here the original payload is compressed
once more into independent deflate blocks of a few MB, each covering whole files ("segments", like pigz
--independent). The blocks join into one ordinary gzip stream. After that, a rebuild only recompresses the
segments that contain changed files and copies every other segment's compressed bytes as they are.

The segment cache lives next to the backup and is rebuilt automatically if the backup changes.
Python 2.7 and 3.x.
"""
from __future__ import print_function

import json
import os
import struct
import threading
import zlib

from . import fbrb

SEG_TARGET = 4 << 20          # uncompressed bytes per segment
LEVEL = 6
CACHE_VERSION = 1


# ---------------------------------------------------------------- crc32_combine (zlib's, in Python)
def _gf2_times(mat, vec):
    s, i = 0, 0
    while vec:
        if vec & 1:
            s ^= mat[i]
        vec >>= 1
        i += 1
    return s


def _gf2_square(mat):
    return [_gf2_times(mat, mat[n]) for n in range(32)]


def crc32_combine(crc1, crc2, len2):
    """CRC-32 of A+B from crc(A), crc(B) and len(B)."""
    if len2 <= 0:
        return crc1
    odd = [0xEDB88320] + [1 << (n - 1) for n in range(1, 32)]
    even = _gf2_square(odd)
    odd = _gf2_square(even)
    while True:
        even = _gf2_square(odd)
        if len2 & 1:
            crc1 = _gf2_times(even, crc1)
        len2 >>= 1
        if not len2:
            break
        odd = _gf2_square(even)
        if len2 & 1:
            crc1 = _gf2_times(odd, crc1)
        len2 >>= 1
        if not len2:
            break
    return (crc1 ^ crc2) & 0xffffffff


def _deflate_segment(data, level=LEVEL):
    """Raw deflate that ends on a byte boundary without the 'last block' flag: segments can be joined."""
    c = zlib.compressobj(level, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush(zlib.Z_SYNC_FLUSH)


def _inflate_segment(blob):
    return zlib.decompressobj(-15).decompress(blob)


def _crc(data):
    return zlib.crc32(data) & 0xffffffff


# ---------------------------------------------------------------- parallel compression helper
def _compress_ordered(jobs, workers, sink):
    """jobs: iterator of (key, bytes). Compresses with several threads, calls sink(key, raw, comp) in order."""
    lock = threading.Lock()
    cond = threading.Condition(lock)
    results = {}
    state = {'next_in': 0, 'next_out': 0, 'done': False, 'error': None}
    it = iter(jobs)

    def worker():
        while True:
            with lock:
                if state['error'] or state['done']:
                    return
                try:
                    key, raw = next(it)
                except StopIteration:
                    state['done'] = True
                    cond.notify_all()
                    return
                except Exception as ex:
                    state['error'] = ex
                    cond.notify_all()
                    return
                idx = state['next_in']
                state['next_in'] += 1
            try:
                comp = _deflate_segment(raw)
            except Exception as ex:
                with lock:
                    state['error'] = ex
                    cond.notify_all()
                return
            with lock:
                results[idx] = (key, raw, comp)
                cond.notify_all()
                # keep memory bounded: wait if far ahead of the writer
                while idx - state['next_out'] > workers * 3 and not state['error']:
                    cond.wait(0.5)

    threads = [threading.Thread(target=worker) for _ in range(workers)]
    for t in threads:
        t.daemon = True
        t.start()
    while True:
        with lock:
            while state['next_out'] not in results and not state['error'] and \
                    not (state['done'] and state['next_out'] >= state['next_in']):
                cond.wait(0.5)
            if state['error']:
                raise state['error']
            if state['next_out'] not in results:
                break
            key, raw, comp = results.pop(state['next_out'])
            state['next_out'] += 1
            cond.notify_all()
        sink(key, raw, comp)
        fbrb._yield_gui()
    for t in threads:
        t.join()


def _workers():
    try:
        import multiprocessing
        n = multiprocessing.cpu_count()
    except Exception:
        n = 2
    return max(1, min(4, n))


# ---------------------------------------------------------------- the segment cache of an original archive
def cache_paths(base):
    return base + '.seg.bin', base + '.seg.json'


def build_cache(orig_path, base, progress=None):
    """Compresses the original archive's payload into independent segments. Returns the index dict."""
    arc = fbrb.Archive(orig_path)
    if not arc.compressed:
        return None
    ents = arc.entries
    if any(ents[i].offset > ents[i + 1].offset for i in range(len(ents) - 1)):
        return None                                     # unusual layout: use the normal path
    st = os.stat(orig_path)
    bin_path, idx_path = cache_paths(base)
    d = os.path.dirname(bin_path)
    if d and not os.path.isdir(d):
        os.makedirs(d)

    def segments():
        stream = arc._payload_stream()
        buf = bytearray()
        buf_start = 0
        first = 0
        acc = 0
        row = 0
        seg_parts = []
        for row, e in enumerate(ents):
            end = e.offset + e.size
            while buf_start + len(buf) < end:
                _p, block = next(stream)
                buf.extend(block)
            a, b = e.offset - buf_start, end - buf_start
            seg_parts.append(bytes(buf[a:b]))
            acc += e.size
            if b > (1 << 22):
                del buf[:b]
                buf_start = end
            if acc >= SEG_TARGET:
                yield (first, row + 1), b''.join(seg_parts)
                first, acc, seg_parts = row + 1, 0, []
        if seg_parts or first < len(ents):
            yield (first, len(ents)), b''.join(seg_parts)
        for _ in stream:
            pass

    segs = []
    out = open(bin_path + '.tmp', 'wb')
    pos = [0]

    def sink(key, raw, comp):
        out.write(comp)
        segs.append({'rows': list(key), 'ulen': len(raw), 'crc': _crc(raw), 'coff': pos[0], 'clen': len(comp)})
        pos[0] += len(comp)
        if progress:
            progress(key[1], len(ents))
    try:
        _compress_ordered(segments(), _workers(), sink)
    finally:
        out.close()
    index = {'version': CACHE_VERSION, 'orig_size': st.st_size, 'orig_mtime': int(st.st_mtime),
             'names': [e.name for e in ents], 'sizes': [e.size for e in ents], 'segments': segs}
    if os.path.exists(bin_path):
        os.remove(bin_path)
    os.rename(bin_path + '.tmp', bin_path)
    fh = open(idx_path + '.tmp', 'w')
    json.dump(index, fh)
    fh.close()
    if os.path.exists(idx_path):
        os.remove(idx_path)
    os.rename(idx_path + '.tmp', idx_path)
    return index


def load_cache(orig_path, base):
    bin_path, idx_path = cache_paths(base)
    if not (os.path.exists(bin_path) and os.path.exists(idx_path)):
        return None
    try:
        fh = open(idx_path)
        index = json.load(fh)
        fh.close()
    except Exception:
        return None
    st = os.stat(orig_path)
    if index.get('version') != CACHE_VERSION or index.get('orig_size') != st.st_size or \
            index.get('orig_mtime') != int(st.st_mtime):
        return None
    return index


def drop_cache(base):
    for p in cache_paths(base):
        try:
            os.remove(p)
        except OSError:
            pass


# ---------------------------------------------------------------- rebuild
def rebuild(orig_path, dst_path, base, replace=None, add=None, progress=None):
    """Writes dst = original archive with files replaced/added, reusing compressed segments where possible.
    replace: {stored name: bytes}; add: [(stored name, type, bytes)]. Returns False when not possible
    (the caller then uses fbrb.modify_archive)."""
    replace = dict(replace or {})
    add = list(add or [])
    index = load_cache(orig_path, base)
    if index is None:
        index = build_cache(orig_path, base, progress)
        if index is None:
            return False
    arc = fbrb.Archive(orig_path)
    ents = arc.entries
    if [e.name for e in ents] != index['names']:
        drop_cache(base)
        return False
    add_map = dict((n, (t, d)) for n, t, d in add)
    # rows: (name, type, flags, size, new bytes or None)
    rows = []
    for e in ents:
        if e.name in add_map:                      # reviving a *deleted* marker
            t, d = add_map.pop(e.name)
            rows.append((e.name, t, 0x10000, len(d), d))
        elif e.name in replace and e.type != '*deleted*':
            d = replace[e.name]
            rows.append((e.name, e.type, e.flags, len(d), d))
        else:
            rows.append((e.name, e.type, e.flags, e.size, None))
    extra = [(n, t, 0x10000, len(d), d) for n, t, d in add if n in add_map]

    bin_path, _ = cache_paths(base)
    src = open(bin_path, 'rb')
    tmp = dst_path + '.tmp'
    out = open(tmp, 'wb')
    try:
        # file table (part 1)
        all_rows = rows + extra
        strings, sindex = bytearray(), {}

        def sidx(text):
            if text not in sindex:
                sindex[text] = len(strings)
                strings.extend(text.encode('latin-1') + b'\0')
            return sindex[text]
        table = bytearray()
        pos = 0
        for name, typ, flags, size, _d in all_rows:
            table.extend(struct.pack('>6I', sidx(name), flags, pos, size, size, sidx(typ)))
            pos += size
        p1 = (struct.pack('>II', arc.version, len(strings)) + bytes(strings) + struct.pack('>I', len(all_rows)) +
              bytes(table) + b'\x01' + struct.pack('>I', pos))
        c1 = fbrb._gzip(p1, 6)
        out.write(fbrb.MAGIC + struct.pack('>I', len(c1)) + c1)
        # payload: one gzip member made of segments
        out.write(b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff')
        crc, total = 0, 0
        segs = index['segments']
        for n, s in enumerate(segs):
            a, b = s['rows']
            changed = any(rows[r][4] is not None for r in range(a, b))
            if not changed:
                src.seek(s['coff'])
                out.write(src.read(s['clen']))
                crc = crc32_combine(crc, s['crc'], s['ulen'])
                total += s['ulen']
            else:
                src.seek(s['coff'])
                raw = _inflate_segment(src.read(s['clen']))
                parts, p = [], 0
                for r in range(a, b):
                    size = index['sizes'][r]
                    new = rows[r][4]
                    parts.append(raw[p:p + size] if new is None else new)
                    p += size
                data = b''.join(parts)
                out.write(_deflate_segment(data))
                crc = crc32_combine(crc, _crc(data), len(data))
                total += len(data)
            if progress and n % 8 == 0:
                progress(n + 1, len(segs) + 1)
            fbrb._yield_gui()
        for name, typ, flags, size, d in extra:
            out.write(_deflate_segment(d))
            crc = crc32_combine(crc, _crc(d), len(d))
            total += len(d)
        out.write(zlib.compressobj(LEVEL, zlib.DEFLATED, -15).flush())   # empty final block
        out.write(struct.pack('<II', crc, total & 0xffffffff))
    finally:
        out.close()
        src.close()
    if os.path.exists(dst_path):
        os.remove(dst_path)
    os.rename(tmp, dst_path)
    return True
