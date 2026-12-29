# -*- coding: utf-8 -*-
"""The game's texts: Localization/bin/language_<language>_normal.bin in Dist/win32/overlay-00.fbrb.

    0   229376 + 4096 (0x39000)          8 + to   n x (number of the key, where its text starts), by number
    4   length of the file - 8           8 + so   the texts, each closed by a 0
    8   n, 12 to, 16 so                  20       'NORMAL'

The number of a key: start with 0xFFFFFFFF, then for each letter times 33 plus the letter ('MP_002_NAME' -> 'VALPARAISO').
"""
import struct

ARCHIVE = 'Dist/win32/overlay-00.fbrb'
FILES = 'Localization/bin/language_%s_normal.bin'
LANGUAGES = ('english', 'french', 'german', 'italian', 'spanish', 'polish', 'russian', 'japanese')


class TextError(Exception):
    pass


def number(key):
    h = 0xFFFFFFFF
    for c in bytearray(key.encode('latin-1')):
        h = (h * 33 + c) & 0xFFFFFFFF
    return h


def _open(data):
    if len(data) < 48 or struct.unpack('<I', data[:4])[0] != 0x39000:
        raise TextError('This is not a text file of the game.')
    size, n, to, so = struct.unpack('<4I', data[4:20])
    if size != len(data) - 8 or so != to + 8 * n:
        raise TextError('This text file is built in another way.')
    return n, 8 + to, 8 + so


def get(data, key):
    """The text of a key as bytes, or None."""
    n, a, b = _open(data)
    want, lo, hi = number(key), 0, n
    while lo < hi:
        mid = (lo + hi) // 2
        if struct.unpack('<I', data[a + 8 * mid:a + 8 * mid + 4])[0] < want:
            lo = mid + 1
        else:
            hi = mid
    if lo < n:
        h, o = struct.unpack('<2I', data[a + 8 * lo:a + 8 * lo + 8])
        if h == want:
            return data[b + o:data.index(b'\0', b + o)]
    return None


def add(data, texts):
    """The file with these texts ({key: bytes}); one that is there already gets the new words. The others keep theirs."""
    n, a, b = _open(data)
    rows = dict(struct.unpack('<2I', data[a + 8 * k:a + 8 * k + 8]) for k in range(n))
    if len(rows) != n:
        raise TextError('Two texts have the same number.')
    pool = data[b:]
    if not pool.endswith(b'\0'):
        pool += b'\0'
    for key in sorted(texts):
        if get(data, key) != texts[key]:
            rows[number(key)] = len(pool)
            pool += texts[key].replace(b'\0', b'') + b'\0'
    table = b''.join(struct.pack('<2I', h, rows[h]) for h in sorted(rows))
    to = a - 8
    head = struct.pack('<4I', len(data[:a]) + len(table) + len(pool) - 8, len(rows), to, to + len(table))
    return data[:4] + head + data[20:a] + table + pool
