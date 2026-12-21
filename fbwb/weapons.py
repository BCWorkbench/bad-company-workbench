"""Weapon list for a Frostbite 1.x game (Bad Company 1, Bad Company 2, Battlefield 1943).

Reads every handheld weapon file (Objects/Weapons/Handheld/...) and the game's persistence lists (the
unlock lists the game keeps in Persistence/...Weapons) and works out, for every weapon:
  * its in-game name, class and file,
  * its unlock entry (Id, Unlock / Normal / Retail / LimitedEdition, collectible),
  * where it is: which campaign levels, multiplayer levels and weapon bundles hold it.
Lists can be saved as JSON and compared between games (by weapon folder, which DICE kept between games).

Works on Python 2.7 and 3.
"""
import json
import os
import re

from . import dbx, fbrb

CACHE_VERSION = 1
WEAPON_DBX = re.compile(r'^objects/weapons/handheld/([^/]+)/[^/]+\.dbx$')
# Battlefield 1943 (and maybe others) keep soldier weapons elsewhere: used when the usual place is (nearly) empty
WIDE_DBX = re.compile(r'^(?!.*vehicle)(?:.*/)?weapons?/(?:.*/)?([^/]+)/[^/]+\.dbx$')
PERSIST_DBX = re.compile(r'^persistence/[^/]*weapons[^/]*\.dbx$')
INSTANCE = re.compile(r'<instance guid="([^"]+)" type="([^"]+)"(?: id="([^"]*)")?>(.*?)</instance>', re.S)
FIELD = re.compile(r'<field name="([^"]+)">([^<]*)</field>')
REF = re.compile(r'<field ref="([^"]+)" name="([^"]+)" />')
CLASSES = {'wcAssault': 'Assault rifle', 'wcSniper': 'Sniper rifle', 'wcLmg': 'Machine gun', 'wcSmg': 'SMG',
           'wcShotgun': 'Shotgun', 'wcAt': 'Anti-tank', 'wcHandgun': 'Pistol', 'wcPistol': 'Pistol',
           'wcGadget': 'Gadget', 'wcExplosive': 'Explosive', 'wcGrenade': 'Grenade', 'wcMelee': 'Melee',
           'wcRifle': 'Rifle', 'wcCarbine': 'Carbine'}


def _fields(body):
    f = {}
    for name, val in FIELD.findall(body):
        f.setdefault(name, val)                 # the first one (the weapon's own, not a nested one's)
    for ref, name in REF.findall(body):
        f.setdefault(name, ref)
    return f


def where(rel):
    """('campaign' | 'multiplayer' | 'bundle' | 'common', level or bundle name) for an archive path."""
    low = rel.replace('\\', '/').lower()
    m = re.search(r'levels/([^/]+)/', low)
    if m:
        lvl = m.group(1)
        if lvl.startswith('sp_') or lvl in ('sp_common',):
            return 'campaign', lvl
        if lvl.startswith(('mp_', 'nam_')) or 'mp' in lvl.split('_'):
            return 'multiplayer', lvl
        return 'level', lvl
    if '/weapon/' in low or '/weapons/' in low:
        return 'bundle', os.path.basename(low)[:-5] if low.endswith('.fbrb') else os.path.basename(low)
    return 'common', os.path.basename(low)[:-5] if low.endswith('.fbrb') else os.path.basename(low)


def scan(index, progress=None, log=None):
    """{'weapons': [...], 'unlocks': [...]} for an opened game (fbwb.game.GameIndex)."""
    holders = {}          # file key -> [archive rel paths]
    names = {}            # file key -> name as stored
    folders = set()
    for files in index.archives.values():
        for name, typ, size in files:
            m = WEAPON_DBX.match(name.replace('\\', '/').lower())
            if m:
                folders.add(m.group(1))
    wide = len(folders) < 5
    pattern = WIDE_DBX if wide else WEAPON_DBX
    if wide and log:
        log('  few weapons in Objects/Weapons/Handheld: searching every weapons folder')
    for rel, files in index.archives.items():
        for name, typ, size in files:
            k = name.replace('\\', '/').lower()
            if pattern.match(k) or PERSIST_DBX.match(k):
                holders.setdefault(k, []).append(rel)
                names.setdefault(k, name)
    # read each distinct file once, from its smallest archive, one pass per archive
    plan = {}
    for k, rels in holders.items():
        rel = min(rels, key=lambda r: os.path.getsize(index.full_path(r)))
        plan.setdefault(rel, []).append(k)
    docs = {}
    for i, (rel, keys) in enumerate(sorted(plan.items())):
        if progress:
            progress(i, len(plan), rel)
        try:
            arc = fbrb.Archive(index.full_path(rel))
            want = set(keys)
            ents = [e for e in arc.entries if e.name.replace('\\', '/').lower() in want]
            for e, data in arc.read_many(ents).items():
                try:
                    docs[e.name.replace('\\', '/').lower()] = dbx.to_xml(data)
                except Exception:
                    pass
        except Exception as ex:
            if log:
                log('  skipped %s: %s' % (rel, ex))
    # unlock entries, by guid and by "partition/guid"
    unlocks = {}
    for k, x in docs.items():
        part = k[:-4]
        for guid, typ, _id, body in INSTANCE.findall(x):
            if typ.endswith('PersistentWeapon'):
                f = _fields(body)
                u = {'id': f.get('Id', ''), 'type': f.get('WeaponType', '').replace('PersistentWeaponType_', ''),
                     'collectible': f.get('Collectible', ''), 'bundle': f.get('UnlockBundle', ''),
                     'list': f.get('Name', part), 'guid': guid.lower()}
                unlocks.setdefault(u['list'].lower() + '/' + u['guid'], u)
                unlocks.setdefault(guid.lower(), u)
    weapons = []
    for k, x in docs.items():
        m = pattern.match(k)
        if not m or PERSIST_DBX.match(k):
            continue
        for guid, typ, iid, body in INSTANCE.findall(x):
            if not (typ.endswith('SoldierWeaponData') or
                    (wide and typ.endswith('WeaponData') and 'Vehicle' not in typ)):
                continue
            f = _fields(body)
            ref = (f.get('Persistence') or 'null').lower()
            u = None
            if ref != 'null':
                u = unlocks.get(ref) or unlocks.get(ref.rsplit('/', 1)[-1])
            places = {}
            for rel in holders[k]:
                kind, nm = where(rel)
                places.setdefault(kind, set()).add(nm)
            cls = f.get('WeaponClass', '')
            weapons.append({'folder': m.group(1), 'file': names[k], 'archives': sorted(holders[k]),
                            'id': iid or os.path.basename(k)[:-4],
                            'name': f.get('Name', ''), 'class': CLASSES.get(cls, cls.replace('wc', '')),
                            'unlock': u['id'] if u else '', 'unlock_type': u['type'] if u else '',
                            'unlock_list': u['list'] if u else '',
                            'places': dict((kk, sorted(v)) for kk, v in places.items())})
    weapons.sort(key=lambda w: (w['folder'], w['id'].lower()))
    seen, ulist = set(), []
    for u in unlocks.values():
        key = (u['list'].lower(), u['guid'])
        if key not in seen:
            seen.add(key)
            ulist.append(u)
    ulist.sort(key=lambda u: (u['list'].lower(), u['id']))
    return {'version': CACHE_VERSION, 'weapons': weapons, 'unlocks': ulist}


def _avail(w):
    p = w['places']
    out = []
    if p.get('campaign'):
        out.append('campaign')
    if p.get('multiplayer'):
        out.append('multiplayer')
    if p.get('bundle') and not out:
        out.append('bundle')
    if p.get('common') and not out:
        out.append('common')
    if p.get('level') and not out:
        out.append('other level')
    return '+'.join(out) or '?'


def write_report(lst, path, title, others=()):
    """Text report; others: [(game label, list)] to compare against (by weapon folder)."""
    ws = lst['weapons']
    folders = {}
    for w in ws:
        folders.setdefault(w['folder'], []).append(w)
    lines = [title, '=' * len(title), '',
             '%d weapon files in %d weapon folders; %d unlock entries.' % (len(ws), len(folders), len(lst['unlocks'])),
             'Columns: weapon file id, in-game name, class, unlock entry (type), where it is.', '']
    for folder in sorted(folders):
        lines.append('  [%s]' % folder)
        for w in folders[folder]:
            u = ('%s (%s)' % (w['unlock'], w['unlock_type'])) if w['unlock'] else '-'
            lvls = sorted(set(w['places'].get('campaign', []) + w['places'].get('multiplayer', [])))
            lv = ', '.join(lvls[:4]) + (' (+%d more)' % (len(lvls) - 4) if len(lvls) > 4 else '')
            lines.append('    %-34s %-16s %-14s %-26s %-12s %s' % (w['id'], w['name'][:16], w['class'][:14],
                                                                   u[:26], _avail(w), lv))
    used = set(w['unlock'] for w in ws if w['unlock'])
    spare = [u for u in lst['unlocks'] if u['id'] and u['id'] not in used]
    lines += ['', 'UNLOCK ENTRIES NO WEAPON FILE USES (%d)' % len(spare),
              '  In the unlock lists, but no weapon file found here points to them: a weapon kept in another',
              '  file type, a gadget, or one that was cut.', '']
    lines += ['    %-14s %-16s %-22s %s' % (u['id'], u['type'], u['list'], u['bundle']) for u in spare]
    for label, other in others:
        mine = set(folders)
        theirs = set(w['folder'] for w in other['weapons'])
        lines += ['', 'COMPARED WITH %s' % label.upper(), '']
        lines.append('  Only in this game (%d):' % len(mine - theirs))
        lines += ['    %-28s %s' % (f, ', '.join(sorted(set(w['name'] for w in folders[f] if w['name'])))[:60])
                  for f in sorted(mine - theirs)]
        lines.append('')
        names = {}
        for w in other['weapons']:
            if w['name']:
                names.setdefault(w['folder'], set()).add(w['name'])
        lines.append('  Only in %s (%d):' % (label, len(theirs - mine)))
        lines += ['    %-28s %s' % (f, ', '.join(sorted(names.get(f, ())))[:60]) for f in sorted(theirs - mine)]
        lines.append('')
        lines.append('  In both (%d): %s' % (len(mine & theirs), ', '.join(sorted(mine & theirs))))
    with open(path, 'w') as fh:
        fh.write('\n'.join(lines) + '\n')


def save(lst, path):
    with open(path, 'w') as fh:
        json.dump(lst, fh)


def load(path):
    try:
        with open(path) as fh:
            d = json.load(fh)
        return d if d.get('version') == CACHE_VERSION else None
    except Exception:
        return None
