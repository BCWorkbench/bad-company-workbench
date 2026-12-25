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
# his maps: what they are called in his installer, and MB on the disk
MAPS = {
    'mp_sp_004': ('Snow Blind - Conquest, co-op', 238), 'mp_sp_006': ('Sangre del Toro - Conquest, co-op', 441),
    'mp_sp_008cq': ('Las Montanas - Conquest, co-op', 369), 'mp_tankbattle_002': ('Tank Battle against bots - Conquest', 245),
    'mp_sp_001gr': ('Aurora - Rush, with bots', 432), 'mp_sp_004gr': ('Snow Blind - Rush, co-op', 269),
    'mp_sp_008gr': ('Las Montanas - Rush, with bots', 221), 'ons_mp_002': ('Onslaught Valparaiso - Rush, co-op', 322),
    'ons_mp_004': ('Onslaught Isla Inocentes - Rush, co-op', 364), 'ons_mp_005gr': ('Onslaught Atacama Desert - Rush, co-op', 352),
    'mp_sp_001cq': ('Aurora - Conquest', 294), 'mp_sp_004cq': ('Snow Blind - Conquest', 210),
    'mp_sp_006cq': ('Sangre del Toro - Conquest', 170), 'mp_sp_008': ('Las Montanas - Conquest', 213),
    'mp_sp_003gr': ('Beni River - Rush', 159), 'nam_nam_005cq': ('Cao Son Temple - Conquest', 61),
    'mp_napimap_001': ("Napisal's own map - Conquest", 152), 'mp_tankbattle_001': ('Tank Battle - Conquest', 224),
    'mp_zombie_mod_001': ('Zombie Mod - Conquest', 442), 'air_mp_004': ('Isla Inocentes, air support - Rush', 359),
    'air_mp_006': ('Arica Harbor, air support - Rush', 283), 'air_mp_sp_001cq': ('Aurora with WW2 planes - Conquest', 296),
    'air_mp_sp_004cq': ('Snow Blind with planes - Conquest', 414),
}
OWN_BOTS = ('mp_sp_004', 'mp_sp_006', 'mp_sp_008cq', 'mp_tankbattle_002', 'mp_sp_001gr', 'mp_sp_004gr', 'mp_sp_008gr', 'ons_mp_002',
            'ons_mp_004', 'ons_mp_005gr')
SHARED = {'napi_common': 954, 'napi2_common': 833}
_BOTH = ('napi_common', 'napi2_common')
NEEDS = {'mp_sp_004': ('napi_common',), 'mp_sp_006': _BOTH, 'mp_sp_008cq': _BOTH, 'mp_sp_008gr': _BOTH, 'mp_zombie_mod_001': _BOTH,
         'mp_sp_001gr': _BOTH, 'mp_tankbattle_001': _BOTH, 'mp_tankbattle_002': _BOTH, 'mp_sp_004gr': _BOTH}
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


def level_of(rel):
    """The map a file or list entry belongs to."""
    m = re.search(r'(?:^|/)levels/([^/\t]+)', rel.lower())
    return m.group(1) if m else ''


def installed(game):
    """The maps of his that are in the game now."""
    done = record(game)
    return set(level_of(r) for r in done['files']) & set(MAPS) if done else set()


def commons(his_mft, levels):
    """His shared files (napi_common, napi2_common) that these maps need."""
    out = set()
    for k, ls in blocks(his_mft.decode('latin-1')):
        if level_of(k) in levels:
            out |= set(level_of(x.split(':', 1)[-1]) for x in ls[1:] if x.startswith('BundleTarget '))
    return out & set(SHARED)


def size(levels):
    """MB on the disk for these maps with what they share."""
    share = set(n for x in levels for n in NEEDS.get(x, ()))
    return sum(MAPS[x][1] for x in levels) + sum(SHARED[n] for n in share)


def install(game, exe, want=None, progress=None):
    """Adds maps (names from MAPS; None = all) and their list entries to what is there. Returns (level names added, the bytes
    of his startup file for map_list_mod)."""
    data = os.path.join(os.path.dirname(exe), DATA)
    if not os.path.isfile(data) or os.path.getsize(data) != DATA_SIZE:
        raise PackError('"%s" is missing or not complete. It belongs next to the .exe.' % DATA)
    placed = plan(exe)
    mine = dict((r.lower(), p) for r, p in reversed(placed))                       # the installing part comes first
    with open(data, 'rb') as fh:
        his = dict((k, b''.join(chunks(fh, mine[k.lower()]))) for k in (MFT, MANIFEST, STARTUP))
    levels = set(MAPS if want is None else want) - installed(game)
    if not levels <= set(MAPS):
        raise PackError('Unknown map.')
    levels |= commons(his[MFT], levels)
    todo, seen = [], set()
    for rel, pos in placed:
        low = rel.lower()
        if low not in seen and re.match(r'(package/levels|dist/win32/levels|output/win32/ai/levels)/', low) and level_of(low) in levels:
            seen.add(low)
            todo.append((rel, pos))
    room, need = free(game), size(levels & set(MAPS)) * 1.05 + 200
    if room is not None and room < need * 1e6:
        raise PackError('These maps need %.1f GB on the drive of the game, and %.1f GB are free.' % (need / 1000.0, room / 1e9))
    done = record(game) or {'files': [], 'mft': [], 'manifest': [], 'before': {}, 'after': {}}
    new, linked = [], {}

    def note():
        _write(os.path.join(game, RECORD), json.dumps(done).encode('ascii'))
    try:
        with open(data, 'rb') as fh:
            for n, (rel, pos) in enumerate(todo):
                if progress:
                    progress(n, len(todo), rel)
                p = os.path.join(game, *rel.split('/'))
                if os.path.exists(p):                         # the game's own file, or shared and here already
                    continue
                if not os.path.isdir(os.path.dirname(p)):
                    os.makedirs(os.path.dirname(p))
                done['files'].append(rel)
                new.append(rel)
                note()
                try:                                          # the same file twice takes its room once
                    os.link(linked[pos], p)
                    continue
                except (KeyError, OSError, AttributeError, NotImplementedError):
                    pass
                with open(p, 'wb') as out:
                    for b in chunks(fh, pos):
                        out.write(b)
                linked[pos] = p
        for key, rel, add in (('mft', MFT, add_blocks), ('manifest', MANIFEST, add_lines)):
            p = os.path.join(game, *rel.split('/'))
            old = _read(p)
            text, more = add(old, his[rel], levels)
            done['before'].setdefault(key, old.decode('latin-1'))
            done['after'][key] = hashlib.sha1(text).hexdigest()
            done[key] = done[key] + more
            note()
            _write(p, text)
    except Exception:
        remove(game, levels, set(new))
        raise
    return sorted(levels), his[STARTUP]


def remove(game, levels=None, only=None):
    """Takes maps out again (None = all of them): only what install added. Shared files go when no map needs them."""
    done = record(game)
    if not done:
        return 0
    if levels is None or not installed(game) - set(levels):
        gone = lambda x: True
    else:
        stay = installed(game) - set(levels)
        keep = set(n for x in stay for n in NEEDS.get(x, ())) | stay
        gone = lambda x: level_of(x) not in keep
    everything = all(gone(x) for x in done['files']) and only is None
    for key, rel, drop in (('mft', MFT, drop_blocks), ('manifest', MANIFEST, drop_lines)):
        p = os.path.join(game, *rel.split('/'))
        out = [x for x in done.get(key, []) if gone(x)]
        if out or everything and key in done['before']:
            now = _read(p)                                    # untouched since: byte for byte the old file
            same = everything and hashlib.sha1(now).hexdigest() == done['after'].get(key)
            text, first = drop(now, out), done['before'][key].encode('latin-1')
            if same or everything and [x for x in text.split() if x] == [x for x in first.split() if x]:
                text = first
            _write(p, text)
            done[key] = [x for x in done[key] if not gone(x)]
            done['after'][key] = hashlib.sha1(text).hexdigest()
    n = 0
    for rel in list(done['files']):
        if not gone(rel) or (only is not None and rel not in only):
            continue
        done['files'].remove(rel)
        if '..' in rel or not re.match(r'(?i)(package|dist|output)/', rel):
            continue
        n += 1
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
    if done['files']:
        _write(os.path.join(game, RECORD), json.dumps(done).encode('ascii'))
    else:
        os.remove(os.path.join(game, RECORD))
    return n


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
