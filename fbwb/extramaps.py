# -*- coding: utf-8 -*-
"""Maps with a name of their own, next to the maps the game has. How the game finds a map was worked out from its files and
from Napisal's videos "Make standalone level".

A map package is a .zip with map.json ({"format": 1, "level", "based", "title", "text", "id", "mode"}) and the map's archives
in game/ and server/ (level-00.fbrb, terrain-00.fbrb...); paths/ can hold ways for the bots (bc2v2_....hand) and their survey of the
ground (.nav, .dscan, .objectives), pictures/ the map's pictures as the game stores them (loading.res 1280 x 720, list.res). A .zip with maps.json
holds several of them (bundle). "based" is the map of the game it was made from: its entries in the
game's lists are repeated for the new one. What a map needs:
- its folder in Package/levels
- the lists of archives: Dist/win32/package.mft and bundleManifest
- the list of levels, a description and a place in the playlists: Package/async/startup-00.fbrb. In the game this goes in as
  a mod, so it can be stacked with others and deleted like one; deleting it takes the whole map out (tidy).
The server folders get the same when Private Match finds them (server_sync).
"""
import copy
import hashlib
import json
import os
import re
import shutil
import tempfile
import zipfile

from . import dbx, dbxedit, fbrb, gametexts, mods, napimaps

INFO = 'map.json'
BUNDLE = 'maps.json'                                           # several map packages in one .zip
MARK = 'workbench_maps.json'                                   # in a server folder: which maps it has from here
KEPT = '.workbench-maps'                                       # the server's own startup-00.fbrb and lists
STARTUP = napimaps.STARTUP
PICTURES = 'Package/async/ondemand_awards-00.fbrb'
NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_]{2,40}$')


class MapError(Exception):
    pass


def info(path):
    """The map.json of a package, or None when it is an ordinary mod."""
    if not os.path.isfile(path) or not zipfile.is_zipfile(path):
        return None
    z = zipfile.ZipFile(path)
    try:
        if INFO not in z.namelist():
            return None
        try:
            i = json.loads(z.read(INFO).decode('utf-8'))
            ok = NAME.match(i['level']) and NAME.match(i['based']) and re.match(r'^[0-9a-f]{12}$', i['id']) and i['title'].strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            ok = False
        if not ok:
            raise MapError('The map.json of this package cannot be read.')
        if i.get('format') != 1:
            raise MapError('This map needs a newer Workbench.')
        if i['level'].lower() == i['based'].lower():
            raise MapError('The map has the name of a map of the game.')
        return i
    finally:
        z.close()


def bundle(path):
    """Several maps in one package, installed in one go: the maps.json {"format": 1, "title", "maps": [names of map packages
    inside], "instead": [ordinary mods whose names start like this go out first]}, or None."""
    if not os.path.isfile(path) or not zipfile.is_zipfile(path):
        return None
    z = zipfile.ZipFile(path)
    try:
        names = z.namelist()
        if BUNDLE not in names:
            return None
        try:
            b = json.loads(z.read(BUNDLE).decode('utf-8'))
            ok = b['title'].strip() and b['maps'] and all(n in names for n in b['maps']) and \
                all(isinstance(n, type(u'')) and n.strip() for n in b.get('instead', []))
        except (ValueError, KeyError, TypeError, AttributeError):
            ok = False
        if not ok:
            raise MapError('The maps.json of this package cannot be read.')
        if b.get('format') != 1:
            raise MapError('These maps need a newer Workbench.')
        b['infos'] = []
        for n in b['maps']:
            i = _inside(z, n, info)
            if not i:
                raise MapError('%s is not a map package.' % n)
            b['infos'].append(i)
        return b
    finally:
        z.close()


def _inside(z, name, job):
    """job(path) with a package out of a bundle."""
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, 'map.zip')
        with open(p, 'wb') as out:
            shutil.copyfileobj(z.open(name), out)
        return job(p)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def replaced(manager, b):
    """The ordinary mods a bundle takes the place of: their numbers in the list."""
    return [k for k, m in enumerate(manager.installed) if not m['name'].endswith(' (map)')
            and any(m['name'].lower().startswith(x.lower()) for x in b.get('instead', []))]


def install_bundle(manager, path, progress=None):
    """Adds every map of a bundle. Returns (their infos, names of the mods that went out)."""
    b = bundle(path)
    if not b:
        raise MapError('This is not a package with maps.')
    gone, out = replaced(manager, b), []
    if gone:
        gone, rels = manager.uninstall_many(gone, progress)
        manager.index.refresh(rels)
    z = zipfile.ZipFile(path)
    try:
        for n in b['maps']:
            out.append(_inside(z, n, lambda p: install(manager, p, progress)))
    finally:
        z.close()
    return out, gone


def _store(manager):
    return os.path.join(manager.state_dir, 'maps')


def installed(manager):
    """{level, lower case: (info, package)} of the maps that are in the game."""
    out, d = {}, _store(manager)
    if os.path.isdir(d):
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            try:
                i = info(p) if n.endswith('.zip') else None
            except (MapError, IOError, OSError, zipfile.BadZipfile):
                i = None
            if i:
                out[i['level'].lower()] = (i, p)
    return out


def names(manager):
    """{level, lower case: what the map is called} for the lists of maps."""
    return dict((k, i['title']) for k, (i, _p) in installed(manager).items())


def versions(manager):
    """{level, lower case: '0.9.2'} of the same maps."""
    return dict((k, i['version']) for k, (i, _p) in installed(manager).items() if i.get('version'))


def newer(manager, path):
    """What a map package in Downloads has that the game does not have yet, as a text for the bar above the list; None: nothing new."""
    new = []
    with zipfile.ZipFile(path) as z:                           # only the map.json of each: the packages are big, and this runs at every start
        names = z.namelist()
        if INFO in names:
            new.append(json.loads(z.read(INFO).decode('utf-8')))
        elif BUNDLE in names:
            for n in json.loads(z.read(BUNDLE).decode('utf-8'))['maps']:
                with zipfile.ZipFile(z.open(n)) as one:
                    new.append(json.loads(one.read(INFO).decode('utf-8')))
    have, out = versions(manager), []
    for i in new:
        old = have.get(i['level'].lower())
        if i['level'].lower() not in have or _number(i.get('version')) > _number(old):
            out.append('%s %s%s' % (i['title'], i.get('version') or '', ' (you have %s)' % old if old else ''))
    return ', '.join(out) or None


def _number(text):
    return [int(x) for x in re.findall(r'\d+', text or '')]


def mod_name(i):
    return '%s (map)' % i['title']


def _swap(text, i):
    """based -> level, in the three ways the game writes a level's name."""
    a, b = i['based'], i['level']
    for x, y in ((a, b), (a.lower(), b.lower()), (a.upper(), b.upper())):
        text = re.sub(r'(?<![A-Za-z0-9_])%s(?![A-Za-z0-9])' % re.escape(x), y, text)
    return text


# ------------------------------------------------------------------ the lists of archives
def _list_blocks(mft, i):
    """The blocks of package.mft for the map, made from those of the map it is based on."""
    out = []
    for k, ls in napimaps.blocks(mft.decode('latin-1')):
        if napimaps.level_of(k) == i['based'].lower():
            out.append('\r\n'.join(_swap(x, i) for x in ls))
    return ('\r\n\r\n'.join(out) + '\r\n').encode('latin-1')


def _list_lines(manifest, i):
    return '\n'.join(_swap(x, i) for x in manifest.decode('latin-1').replace('\r', '').split('\n')
                     if napimaps.level_of(x) == i['based'].lower()).encode('latin-1')


def with_lists(mft, manifest, i):
    """Both files with the map's entries."""
    want = {i['level'].lower()}
    a, more = napimaps.add_blocks(mft, _list_blocks(mft, i), want)
    if not more and want.isdisjoint(napimaps.level_of(k) for k, _ in napimaps.blocks(mft.decode('latin-1'))):
        raise MapError('The game has no list entry for %s, which this map is made from.' % i['based'])
    return a, napimaps.add_lines(manifest, _list_lines(manifest, i), want)[0]


def without_lists(mft, manifest, level):
    level = level.lower()
    gone = [k for k, _ in napimaps.blocks(mft.decode('latin-1')) if napimaps.level_of(k) == level]
    lines = [x for x in manifest.decode('latin-1').replace('\r', '').split('\n') if napimaps.level_of(x) == level]
    return (napimaps.drop_blocks(mft, gone).rstrip(b'\r\n') if gone else mft), (napimaps.drop_lines(manifest, lines) if lines else manifest)


# ------------------------------------------------------------------ startup-00.fbrb
def _text(data):
    t = dbx.to_xml(data)
    return t if not isinstance(t, bytes) else t.decode('utf-8', 'replace')


def _new_id(guid, i):
    return guid[:24] + (i['id'].upper() if guid.upper() == guid else i['id'])


def _level_list(data, i):
    d = dbxedit.Doc(data)
    out = []
    for l in d.xml().split('\n'):
        out.append(l)
        m = re.search(r'<item>([^<]*)</item>', l)
        if m and m.group(1).lower() in (i['based'].lower() + '.dbx', i['based'].lower() + '_description.dbx'):
            out.append(_swap(l, i).replace(i['based'].lower(), i['level'].lower()))
    d.apply_xml('\n'.join(out))
    return d.to_bytes()


def _playlists(data, i):
    """The map in the list of all maps and in every playlist that has the map it is based on."""
    d = dbxedit.Doc(data)
    body = dbxedit._body_lines(d.xml())
    at = [k for k, l in enumerate(body) if '>levels/%s<' % i['based'].lower() in l.lower()]
    if not at:
        return None
    a = b = at[0]
    while '<instance ' not in body[a]:
        a -= 1
    while '</instance>' not in body[b]:
        b += 1
    old = re.search(r'guid="([^"]+)"', body[a]).group(1)
    d.nodes[b + 1:b + 1] = [copy.deepcopy(n) for n in d.nodes[a:b + 1]]
    text = d.xml().split('\n')
    head = len(text) - len(dbxedit._body_lines(d.xml()))
    starts = [k for k, l in enumerate(text) if '<instance guid="%s"' % old in l]
    first = starts[-1]
    text[first] = text[first].replace(old, _new_id(old, i))
    k = first
    while '</instance>' not in text[k]:
        text[k] = _swap(text[k], i)
        k += 1
    d.apply_xml('\n'.join(text))
    refs = [k for k, l in enumerate(dbxedit._body_lines(d.xml())) if 'ref="%s"' % old.lower() in l]
    new = d.sidx(_new_id(old.lower(), i))
    for k in reversed(refs):
        body = dbxedit._body_lines(d.xml())
        lo = hi = k
        if '<item' not in body[k]:                             # <complex> with Current and Next
            while body[lo].strip() != '<complex>':
                lo -= 1
            while body[hi].strip() != '</complex>':
                hi += 1
        block = [copy.deepcopy(n) for n in d.nodes[lo:hi + 1]]
        n = block[k - lo]
        n.attrs = [(x, new if d.strings[x] == 'ref' else y) for x, y in n.attrs]
        d.nodes[hi + 1:hi + 1] = block
    return d.to_bytes()


def _description(data, i, key=None):
    old = re.search(r'<partition guid="([^"]+)"', _text(data)).group(1)
    d = dbxedit.Doc(data)
    text = d.xml()
    new = _new_id(old, i)
    text = _swap(text.replace(old, new).replace(old.lower(), new.lower()), i)
    m = re.search(r'<complex name="Description">\s*<field name="Name">([^<]*)</field>\s*<field name="Description">([^<]*)</field>', text)
    if m:                                                      # a text the game does not know is shown as it is
        block = m.group(0).replace('>%s<' % m.group(1), '>%s<' % (key or dbx_text(i['title'])), 1).replace(
            '>%s<' % m.group(2), '>%s<' % dbx_text(i.get('text') or i['title']), 1)
        text = text.replace(m.group(0), block, 1)
    d.apply_xml(text)
    return d.to_bytes()


def dbx_text(s):
    return s.replace('&', 'and').replace('<', '').replace('>', '').strip()


def startup_files(path, i, key=None):
    """What the map changes in a startup-00.fbrb: {stored name: (type, bytes, is new)}. key: of its name in the game's texts."""
    arc = fbrb.Archive(path)
    have = dict((e.name.lower(), e) for e in arc.entries if not e.is_deleted)

    def get(n):
        if n not in have:
            raise MapError('%s is not in %s.' % (n, os.path.basename(path)))
        return have[n]
    out, low = {}, i['level'].lower()
    e = get('levellistquery.dbx')
    data = arc.read(e)
    if low + '.dbx' not in _text(data).lower():
        out[e.name] = (e.type, _level_list(data, i), False)
    e = have.get('awards/matchmakerparams.dbx')
    if e:
        data = arc.read(e)
        if '>levels/%s<' % low not in _text(data).lower():
            data = _playlists(data, i)
            if data:
                out[e.name] = (e.type, data, False)
    e = get('levels/%s_description.dbx' % i['based'].lower())
    name = 'Levels/%s_description.dbx' % i['level']
    out[name] = (e.type, _description(arc.read(e), i, key), name.lower() not in have)
    return out


# ------------------------------------------------------------------ the game
def _path(root, rel):
    return os.path.join(root, *rel.split('/'))


def _find_dir(root, name):
    """A folder by its name in any case (Linux tests), or the name as it is."""
    try:
        for n in os.listdir(root):
            if n.lower() == name.lower():
                return os.path.join(root, n)
    except OSError:
        pass
    return os.path.join(root, name)


def _unpack(z, part, folder, based_folder):
    """The map's archives into its folder; small ones the package leaves out come from the map it is based on."""
    if not os.path.isdir(folder):
        os.makedirs(folder)
    got = set()
    for n in z.namelist():
        m = re.match(r'^%s/([a-z0-9_-]+\.fbrb)$' % part, n)
        if m:
            tmp = os.path.join(folder, m.group(1) + '.new')
            with open(tmp, 'wb') as out:
                shutil.copyfileobj(z.open(n), out)
            p = os.path.join(folder, m.group(1))
            if os.path.exists(p):
                os.remove(p)
            os.rename(tmp, p)
            got.add(m.group(1))
    if 'level-00.fbrb' not in got:
        raise MapError('The package has no level-00.fbrb for the %s.' % part)
    if os.path.isdir(based_folder):
        for n in sorted(os.listdir(based_folder)):
            if n.lower().endswith('.fbrb') and n.lower() not in got:
                shutil.copyfile(os.path.join(based_folder, n), os.path.join(folder, n))


def install(manager, path, progress=None):
    """Adds the map to the game. Returns its info."""
    i = info(path)
    if not i:
        raise MapError('This is not a map package.')
    root = manager.index.root
    levels = _find_dir(_find_dir(root, 'Package'), 'levels')
    folder, based = os.path.join(levels, i['level'].lower()), _find_dir(levels, i['based'])
    mine = installed(manager)
    if os.path.isdir(folder) and i['level'].lower() not in mine:
        raise MapError('The game has a map called %s already.' % i['level'])
    if not os.path.isdir(based):
        raise MapError('The game does not have %s, which this map is made from.' % i['based'])
    if i['level'].lower() in mine:
        remove(manager, i['level'])
    mft, man = _path(root, napimaps.MFT), _path(root, napimaps.MANIFEST)
    old = napimaps._read(mft), napimaps._read(man)
    new = with_lists(old[0], old[1], i)                        # says no before anything is written
    if not os.path.isdir(_store(manager)):
        os.makedirs(_store(manager))
    keep = os.path.join(_store(manager), i['level'].lower() + '.zip')
    z = zipfile.ZipFile(path)
    try:
        _unpack(z, 'game', folder, based)
        shutil.copyfile(path, keep)
        napimaps._write(mft, new[0])
        napimaps._write(man, new[1])
        manager.install(_list_mod(manager, i, z), progress)
    except Exception:
        remove(manager, i['level'])
        raise
    finally:
        z.close()
    return i


def _pictures(manager, i, z):
    """The map's own pictures (loading and end of match, server list), as far as this game can show them: ({entry in the mod: bytes}, key).
    The loading screen takes the name in the map's description up to "_NAME" for its picture, so the map gets a real entry in the
    game's texts, as DICE's maps have: BC1_CROSS_ROADS_CQ_NAME = CROSSING OVER."""
    names, out = z.namelist(), {}
    awards, texts = (_path(manager.index.root, x) for x in (PICTURES, gametexts.ARCHIVE))
    if 'pictures/loading.res' not in names or not os.path.isfile(awards) or not os.path.isfile(texts):
        return {}, None
    key = i['level'].upper() + '_NAME'
    arc = fbrb.Archive(texts)
    for lang in gametexts.LANGUAGES:
        e = arc.find(gametexts.FILES % lang)
        if e:
            out[gametexts.ARCHIVE[:-5] + ' FbRB/' + e.name] = gametexts.add(arc.read(e), {key: dbx_text(i['title']).upper().encode('latin-1', 'replace')})
    if not out:
        return {}, None
    for n, place in (('loading', 'loadingscreens'), ('list', 'levels')):
        if 'pictures/%s.res' % n in names:
            out['%s FbRB/awards/images/%s/%s.itexture' % (PICTURES[:-5], place, i['level'].lower())] = z.read('pictures/%s.res' % n)
    return out, key


def _list_mod(manager, i, package):
    """The changes to the game's startup-00.fbrb, texts and pictures as a mod package."""
    try:
        more, key = _pictures(manager, i, package)
    except (gametexts.TextError, fbrb.FbrbError, EnvironmentError):  # a map without pictures is better than none
        more, key = {}, None
    files = startup_files(manager.index.full_path(STARTUP), i, key)
    p = os.path.join(manager.state_dir, re.sub(r'[^A-Za-z0-9]+', '_', i['title']) + '_map.zip')
    z = zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED)
    try:
        z.writestr('ModInfo.ini', mods.modinfo_text(mod_name(i), i.get('author', ''), i.get('version', '1.0'),
                                                    'The map %s. Deleting this takes the map out of the game.' % i['title']))
        for n, (_t, data, _new) in files.items():
            z.writestr(STARTUP[:-5] + ' FbRB/' + n, data)
        for n in sorted(more):
            z.writestr(n, more[n])
    finally:
        z.close()
    return p


def remove(manager, level):
    """Takes the map out: folder, lists and its mod."""
    level, root = level.lower(), manager.index.root
    mine = installed(manager).get(level)
    if mine:
        out = [k for k, m in enumerate(manager.installed) if m['name'] == mod_name(mine[0])]
        if out:
            manager.uninstall_many(out)
    mft, man = _path(root, napimaps.MFT), _path(root, napimaps.MANIFEST)
    old = napimaps._read(mft), napimaps._read(man)
    new = without_lists(old[0], old[1], level)
    for p, a, b in ((mft, old[0], new[0]), (man, old[1], new[1])):
        if a != b:
            napimaps._write(p, b)
    if mine:                                                   # only a folder that came from here
        shutil.rmtree(os.path.join(_find_dir(_find_dir(root, 'Package'), 'levels'), level), ignore_errors=True)
        os.remove(mine[1])


def tidy(manager):
    """Maps whose mod was deleted from the Mods list go out as a whole. Returns their titles."""
    have, out = set(m['name'] for m in manager.installed), []
    for level, (i, _p) in installed(manager).items():
        if mod_name(i) not in have:
            remove(manager, level)
            out.append(i['title'])
    return out


# ------------------------------------------------------------------ the servers
def _sha(path):
    h = hashlib.sha1()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _paths(server_dir, level, z=None):
    """The ways for the bots that come with a map: those from here go, the package's come. What somebody drew on this PC stays.
    A package can bring the survey of the ground, too (.nav, .dscan, .objectives): it belongs to exactly this version of the map, so it takes the
    place of an older one, and what the bots cut out of that (.cuts) goes. What they learned while playing stays."""
    d, first = os.path.join(server_dir, 'PhoenixNavcache'), '# map %s' % level
    if os.path.isdir(d):
        for n in os.listdir(d):
            if n.endswith('.hand'):
                p = os.path.join(d, n)
                with open(p, 'rb') as fh:
                    ours = fh.readline().decode('utf-8', 'replace').strip() == first
                if ours:
                    os.remove(p)
    for n in z.namelist() if z else ():
        m = re.match(r'^paths/((bc2v2_[a-z0-9_]+)\.(hand|nav|dscan|objectives))$', n)
        if not m:
            continue
        if not os.path.isdir(d):
            os.makedirs(d)
        p = os.path.join(d, m.group(1))
        if m.group(3) == 'hand':
            if not os.path.exists(p):
                with open(p, 'wb') as fh:
                    fh.write((first + '\n').encode('utf-8') + z.read(n))
            continue
        with open(p, 'wb') as fh:
            fh.write(z.read(n))
        if os.path.isfile(os.path.join(d, m.group(2) + '.cuts')):
            os.remove(os.path.join(d, m.group(2) + '.cuts'))


def _old_test(folder):
    """The first golf course tests stood in Harvest Day's place, put there by a .bat that kept the originals beside them. Back they go."""
    kept = [os.path.join(folder, n + '.harvest-original') for n in ('level-00.fbrb', 'terrain-00.fbrb')]
    if not all(os.path.isfile(p) for p in kept):
        return False
    ours = os.path.join(folder, 'level-00.fbrb.workbench-original')
    for p in kept:
        shutil.copyfile(p, p[:-len('.harvest-original')])
    for p in kept + ([ours] if os.path.isfile(ours) else []):
        os.remove(p)
    return True


def server_sync(server_dir, manager):
    """The server has exactly the maps the game has from here. Returns True when something changed."""
    base = os.path.join(server_dir, 'dist', 'linux')
    levels, mark = os.path.join(base, 'levels'), os.path.join(server_dir, MARK)
    lists = [os.path.join(base, n) for n in ('package.mft', 'bundleManifest')] + [os.path.join(base, 'async', 'startup-00.fbrb')]
    try:
        with open(mark) as fh:
            now = json.load(fh)
    except (IOError, OSError, ValueError):
        now = {}
    want = {}
    if manager and os.path.isdir(levels) and installed(manager):
        _old_test(_find_dir(levels, 'bc1_harvest_day_cq'))
    if manager and os.path.isdir(levels) and all(os.path.isfile(p) for p in lists):
        for level, (i, p) in installed(manager).items():
            if os.path.isdir(_find_dir(levels, i['based'])):
                want[level] = (i, p, _sha(p))
    if dict((k, v[2]) for k, v in want.items()) == now:
        return False
    for p in lists:                                            # always from the server's own files
        if os.path.isfile(p + KEPT):
            shutil.copyfile(p + KEPT, p)
        elif want:
            shutil.copyfile(p, p + KEPT)
    for level in now:
        if re.match(r'^[a-z0-9_]+$', level) and (level not in want or want[level][2] != now[level]):
            shutil.rmtree(os.path.join(levels, level), ignore_errors=True)
            _paths(server_dir, level)
    done = {}
    for level, (i, p, sha) in sorted(want.items()):
        folder = os.path.join(levels, level)
        if now.get(level) != sha:
            if os.path.isdir(folder) and level not in now:
                raise MapError('The server has a map called %s already.' % i['level'])
            z = zipfile.ZipFile(p)
            try:
                _unpack(z, 'server', folder, _find_dir(levels, i['based']))
                _paths(server_dir, level, z)
            finally:
                z.close()
        a, b = with_lists(napimaps._read(lists[0]), napimaps._read(lists[1]), i)
        napimaps._write(lists[0], a)
        napimaps._write(lists[1], b)
        files = startup_files(lists[2], i)
        tmp = lists[2] + '.new'
        fbrb.modify_archive(lists[2], tmp, replace=dict((n, d) for n, (t, d, new) in files.items() if not new),
                            add=[(n, t, d) for n, (t, d, new) in files.items() if new])
        os.remove(lists[2])
        os.rename(tmp, lists[2])
        done[level] = sha
        with open(mark, 'w') as fh:
            json.dump(done, fh)
    if not want:
        for p in lists:
            if os.path.isfile(p + KEPT):
                os.remove(p + KEPT)
        if os.path.isfile(mark):
            os.remove(mark)
    return True
