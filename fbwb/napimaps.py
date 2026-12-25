# -*- coding: utf-8 -*-
"""Napisal's maps (BBC2 ModPack v5) next to the maps the game has. His installer puts its own lists over the game's; this
reads the user's copy of the pack (the .exe says what goes where, the .nsisbin holds the files), without running anything, and
adds: the map folders, his entries to package.mft and bundleManifest, and a small mod with the map descriptions. All of it
can be taken out again. Nothing of the pack comes with Workbench."""
import hashlib
import json
import os
import re
import struct
import zipfile
import zlib

from . import mods

EXE, DATA = 'BBC2 ModPack v5.exe', 'BBC2 ModPack v5.nsisbin'
DATA_SIZE = 7757742552
RECORD = 'Napisal maps (Workbench).json'
MFT, MANIFEST, STARTUP = 'Dist/win32/package.mft', 'Dist/win32/bundleManifest', 'Package/async/startup-00.fbrb'
MOD_NAME = "Napisal's Map List"
STEP = 4 << 20


class PackError(Exception):
    pass


def find(places):
    """The pack's .exe with its data file beside it, or None."""
    for d in places:
        if os.path.isfile(os.path.join(d, EXE)) and os.path.isfile(os.path.join(d, DATA)):
            return os.path.join(d, EXE)
    return None


def plan(exe):
    """What the installer places: [(path in the game folder with /, position in the data file)]."""
    with open(exe, 'rb') as fh:
        d = fh.read(4 << 20)
    i = d.find(b'\xef\xbe\xad\xdeNullsoftInst')
    try:
        h = zlib.decompressobj(-15).decompress(d[i + 36:], 1 << 20)
        entries, count, strings, _none, langs = struct.unpack_from('<5I', h, 20)
        size = (strings - entries) // count
        if i < 0 or size != 36:
            raise ValueError
    except (zlib.error, struct.error, ValueError, ZeroDivisionError):
        raise PackError('This is not the ModPack v5 installer Workbench knows.')
    s = h[strings:langs]

    def text(at):
        return s[at:].split(b'\0', 1)[0] if 0 <= at < len(s) else b''
    folder, out = b'', []
    for n in range(count):
        e = struct.unpack_from('<9i', h, entries + 36 * n)
        if e[0] == 11 and e[2]:                              # SetOutPath
            folder = text(e[1])
        elif e[0] == 20 and folder.startswith(b'\x03\x95\x80\\'):      # File, into the game folder
            name = text(e[2])
            if re.match(br'^[\w.-]+$', name):
                pos = (e[3] & 0xffffffff) | (e[4] & 0xffffffff) << 32
                out.append(((folder[4:] + b'\\' + name).decode('ascii').replace('\\', '/'), pos))
    if not out:
        raise PackError('This is not the ModPack v5 installer Workbench knows.')
    return out


def chunks(fh, pos):
    """One file of the pack, in pieces: 4 bytes size (highest bit: deflated), then the data."""
    fh.seek(pos)
    head = fh.read(4)
    if len(head) < 4:
        raise PackError('The data file of the pack ends too early. Is the download complete?')
    size, = struct.unpack('<I', head)
    z = zlib.decompressobj(-15) if size >> 31 else None
    left = size & 0x7fffffff
    while left:
        b = fh.read(min(left, STEP))
        if not b:
            raise PackError('The data file of the pack ends too early. Is the download complete?')
        left -= len(b)
        try:
            yield z.decompress(b) if z else b
        except zlib.error:
            raise PackError('The data file of the pack is damaged.')
    if z:
        yield z.flush()


def blocks(text):
    """package.mft: {source: [its lines]}, in order as a list."""
    out = []
    for b in re.split(r'\n\n+', text.replace('\r', '')):
        ls = [x for x in b.split('\n') if x]
        src = [x for x in ls if x.startswith('BundleSource ')]
        if src:
            out.append((src[0].split(':', 1)[-1].lower(), ls))
    return out


def ours(source, levels):
    """Is this list entry about one of the added maps?"""
    m = re.match(r'(?:async/)?levels/([^/\t]+)', source.lower())
    return bool(m) and m.group(1) in levels


def _read(path):
    with open(path, 'rb') as fh:
        return fh.read()


def _write(path, data):
    with open(path + '.new', 'wb') as fh:
        fh.write(data)
    if os.path.exists(path):
        os.remove(path)
    os.rename(path + '.new', path)


def add_blocks(have, his, levels):
    """have with his entries for the added maps at the end; returns (text, added sources)."""
    known = set(k for k, _ in blocks(have.decode('latin-1')))
    new = [(k, ls) for k, ls in blocks(his.decode('latin-1')) if k not in known and ours(k, levels)]
    text = have.rstrip(b'\r\n') + b'\r\n\r\n' + b''.join('\r\n'.join(ls).encode('latin-1') + b'\r\n\r\n' for _k, ls in new)
    return (text if new else have), [k for k, _ in new]


def drop_blocks(have, sources):
    gone, keep = set(sources), []
    for part in re.split(r'(?:\r?\n){2,}', have.decode('latin-1')):
        b = blocks(part)
        if not (b and b[0][0] in gone):
            keep.append(part)
    return '\r\n\r\n'.join(keep).encode('latin-1')


def add_lines(have, his, levels):
    nl = b'\r\n' if b'\r\n' in have else b'\n'
    known = set(have.replace(b'\r', b'').split(b'\n'))
    new = [x for x in his.replace(b'\r', b'').split(b'\n') if x and x not in known and ours(x.decode('latin-1'), levels)]
    return (have.rstrip(b'\r\n') + nl + nl.join(new) + nl if new else have), [x.decode('latin-1') for x in new]


def drop_lines(have, lines):
    gone = set(x.encode('latin-1') for x in lines)
    return b''.join(x for x in have.splitlines(True) if x.rstrip(b'\r\n') not in gone)


def record(game):
    try:
        with open(os.path.join(game, RECORD)) as fh:
            return json.load(fh)
    except (IOError, OSError, ValueError):
        return None


def free(folder):
    try:
        import shutil
        return shutil.disk_usage(folder).free
    except (AttributeError, OSError):
        return None


def install(game, exe, progress=None):
    """Adds the map files and list entries. Returns (level names, bytes of his startup file, for map_list_mod)."""
    if record(game):
        raise PackError("Napisal's maps are in this game already.")
    data = os.path.join(os.path.dirname(exe), DATA)
    if not os.path.isfile(data) or os.path.getsize(data) != DATA_SIZE:
        raise PackError('"%s" is missing or not complete. It belongs next to the .exe.' % DATA)
    todo, seen = [], set()
    for rel, pos in plan(exe):
        low = rel.lower()
        if low not in seen and re.match(r'(package/levels|dist/win32/levels|output/win32/ai/levels)/', low):
            seen.add(low)
            todo.append((rel, pos))
    mine = dict((r.lower(), p) for r, p in reversed(plan(exe)))                    # the installing part comes first
    levels = set(r.lower().split('/')[2] for r, _ in todo if r.lower().startswith('package/levels/'))
    levels |= set(r.lower().split('/')[3] for r, _ in todo if r.lower().startswith('dist/win32/levels/'))
    room = free(game)
    if room is not None and room < 9 << 30:
        raise PackError('The maps need 9 GB on the drive of the game, and %.1f GB are free.' % (room / float(1 << 30)))
    done = {'files': [], 'mft': [], 'manifest': [], 'before': {}, 'after': {}}
    rec = os.path.join(game, RECORD)

    def note():
        with open(rec, 'w') as fh:
            json.dump(done, fh)
    try:
        with open(data, 'rb') as fh:
            for n, (rel, pos) in enumerate(todo):
                if progress:
                    progress(n, len(todo), rel)
                p = os.path.join(game, *rel.split('/'))
                if os.path.exists(p):                         # the game's own file stays
                    continue
                if not os.path.isdir(os.path.dirname(p)):
                    os.makedirs(os.path.dirname(p))
                done['files'].append(rel)
                note()
                with open(p, 'wb') as out:
                    for b in chunks(fh, pos):
                        out.write(b)
            his = dict((k, b''.join(chunks(fh, mine[k.lower()]))) for k in (MFT, MANIFEST, STARTUP))
        for key, rel, add in (('mft', MFT, add_blocks), ('manifest', MANIFEST, add_lines)):
            p = os.path.join(game, *rel.split('/'))
            old = _read(p)
            text, done[key] = add(old, his[rel], levels)
            done['before'][key], done['after'][key] = old.decode('latin-1'), hashlib.sha1(text).hexdigest()
            note()
            _write(p, text)
    except Exception:
        remove(game)
        raise
    return sorted(levels), his[STARTUP]


def remove(game):
    """Takes the maps out again: only what install added."""
    done = record(game)
    if not done:
        return 0
    for key, rel, drop in (('mft', MFT, drop_blocks), ('manifest', MANIFEST, drop_lines)):
        p = os.path.join(game, *rel.split('/'))
        if done.get(key):                                     # untouched since: byte for byte the old file
            now = _read(p)
            same = hashlib.sha1(now).hexdigest() == done['after'].get(key)
            _write(p, done['before'][key].encode('latin-1') if same else drop(now, done[key]))
    for rel in done['files']:
        if '..' in rel or not re.match(r'(?i)(package|dist|output)/', rel):
            continue
        p = os.path.join(game, *rel.split('/'))
        if os.path.isfile(p):
            os.remove(p)
        d = os.path.dirname(p)
        while os.path.basename(d).lower() not in ('levels', 'win32') and len(d) > len(game):
            try:
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)
    os.remove(os.path.join(game, RECORD))
    return len(done['files'])


def map_list_mod(startup, original, folder):
    """The map descriptions as a mod package: what his startup file (bytes) has more than
    the game's own (path), and the list of all maps."""
    from . import fbrb
    tmp = os.path.join(folder, 'napisal-startup-00.fbrb')
    with open(tmp, 'wb') as fh:
        fh.write(startup)
    try:
        his = fbrb.Archive(tmp)
        have = set(e.name.lower() for e in fbrb.Archive(original).entries)
        path = os.path.join(folder, 'Napisals_Map_List.zip')
        z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED)
        n = 0
        try:
            z.writestr('ModInfo.ini', mods.modinfo_text(MOD_NAME, 'Napisal', '5.0', "The descriptions of Napisal's maps, "
                                                        'which the game needs to load them. From his BBC2 ModPack v5.'))
            for e in his.entries:                             # not his changes to the HUD and the playlists
                low = e.name.lower()
                if low == 'levellistquery.dbx' or (low.startswith('levels/') and low not in have):
                    z.writestr(STARTUP[:-5] + ' FbRB/' + e.display_name, his.read(e))
                    n += 1
        finally:
            z.close()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    if not n:
        raise PackError('His map list has nothing new for this game.')
    return path
