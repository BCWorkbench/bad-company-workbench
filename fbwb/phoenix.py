"""Project Phoenix bots for Private Match: named bots on both teams, on a normal Bad Company 2 server.

Phoenix (by sumemailadress-eng, PolyForm Noncommercial licence) is its own program, downloaded from the author's GitHub
page when the user asks for it, one tested version. The folder arizona holds "Arizona", our changed copy of its PhoenixBC2.dll
(see README.txt there; same licence), which is used instead of the original unless the user prefers that one. The two
program files are compared with known checksums every time before they are started. PhoenixAttach.exe loads the bots
into the running server; no game file is changed.
"""
import base64
import calendar
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import time
import zipfile
import zlib

NAME = 'Project Phoenix'
VERSION = '3.1.1'
COMMIT = '448d09892cda85f621e6edece56b6c8789bb2bf5'
PAGE = 'https://github.com/sumemailadress-eng/Battlefield-Bad-Company-2-bot-mod---Project-Phoenix'
URL = PAGE.replace('https://github.com/', 'https://codeload.github.com/') + '/zip/' + COMMIT
# The programs Workbench starts must be exactly these
ATTACH, DLL = 'PhoenixAttach.exe', 'PhoenixBC2.dll'
ATTACH_SHA256 = 'ac215f8bfcc41ff0ce012d412f5f47b39b87ea300cdad88a33a599f0405a070e'
ORIGINAL_SHA256 = '9b72fe401461ef61329cf608330a7bd7daf73acf3be3757875520b6ab0389e16'
ARIZONA_SHA256 = '8ffd19063244fee0075563342d7c9c9165db9f87de91f11734ba4fbbc35635bc'
ARIZONA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'arizona')
ARIZONA_NUMBER = 52                                             # the Arizona that comes with this Workbench
ARIZONA_NEWS = ('Attackers come in waves and go for the weaker crate',      # for the game's loading screen
                'Snipers take the roofs, medics and assault the houses',
                'Watch for mines on the roads you like to drive',
                'Guard an armed crate: three attackers do it with you now',
                'While one crate ticks, the others go for the second one',
                'A bot flies the UAV: walk up to its station and it is yours',
                'Some recons carry C4: watch your parked tank',
                'Carry the tracer dart: Claude fires rockets at what you tag',
                'Claude repairs your tank when you stop',
                'Stand 20 seconds in a good sniper spot and the bots remember it')
# Newer Arizonas between two Workbench versions: public.json (for everybody) and test.json, each {number, sha256 of the dll,
# zip, needs (Workbench version), what}. They come from Workbench's own page, like its updates
BOTS_URL = 'https://raw.githubusercontent.com/BCWorkbench/bad-company-workbench/main/packs/bots/'
# What the bots know about all 61 maps (see arizona_maps.txt in it; same license as Phoenix)
MAPS_URL = 'https://raw.githubusercontent.com/BCWorkbench/bad-company-workbench/main/packs/arizona_maps_2.zip'
MAPS_SHA256 = '34af60a1fd0bff263d2557c040d2a353aa8fbef4a5d5b43ff5fbe6a8f6d4f286'
MAPS_MARK = 'arizona_maps.txt'
MAPS_PACK = 'Pack 2.'
# The one server program Phoenix works with (R34); it checks this itself too
SERVER_SHA256 = 'ca8169fa03a29e02af1bf8db8770ab0e68f13a95b010c52eca23733068298347'
LEARNED = re.compile(r'nav: vehicle scan (done|loaded)')
DIFFICULTY = ('Easy', 'Normal', 'Hard')
# What the Bot Tuner changes in phoenix.ini: (key, group, text, usual value, lowest, highest, step). With a tuple instead
# of the range: the choices, (value, text). The ranges are Phoenix's own or narrower.
TUNE = (
    ('AimError', 'Fighting', 'Aim: how far they miss (lower = sharper)', 1.0, 0.3, 3.0, 0.1),
    ('BotDamage', 'Fighting', 'Damage they do to you (1 = like a player)', 1.2, 0.5, 3.0, 0.1),
    ('Grenades', 'Fighting', 'Throw grenades', 1, 0, 1, 1),
    ('Equipment', 'Fighting', 'Use gadgets (rockets, medkits, mines)', 1, 0, 1, 1),
    ('UnlockAll', 'Fighting', 'Have every weapon', 1, 0, 1, 1),
    ('StationaryWeapons', 'Fighting', 'Use mounted guns', 1, 0, 1, 1),
    ('OpeningRush', 'Teamwork', 'Opening rush: % that run to the nearest flag (Arizona only)', 90, 0, 100, 10),
    ('SquadClaude', 'Teamwork', 'A medic called Claude in your squad (Arizona only)', 1, 0, 1, 1),
    ('Magoo', 'Teamwork', 'A bot that plays like you, in your squad (Arizona only)', 0, 0, 1, 1),
    ('BestBot', 'Teamwork', 'Best bot, Mikael Hedberg: % of matches (Arizona only)', 33, 0, 100, 1),
    ('SquadSpawn', 'Teamwork', 'Squad spawns: % that deploy beside a squadmate (Arizona only)', 45, 0, 100, 5),
    ('DefenderSight', 'Teamwork', 'Rush: how far defenders see, in % (Arizona only)', 80, 30, 150, 5),
    ('GuardEvery', 'Teamwork', 'Guards on flags they hold', 0, ((-1, 'None'), (0, 'As needed'), (4, '1 in 4 bots'), (2, 'Half the team'))),
    ('Revive', 'Teamwork', 'Medics revive you', 1, 0, 1, 1),
    ('RespawnDelay', 'Teamwork', 'Seconds until they come back', 10, 1, 30, 1),
    ('CrateSplash', 'Teamwork', 'Rush: blasts hurt M-COMs, in % (Arizona only)', 35, 0, 100, 5),
    ('AttackerTickets', 'Teamwork', 'Rush: extra tickets for the attackers at every base (Arizona only)', 25, 0, 200, 5),
    ('FrozenRespawn', 'Teamwork', 'Seconds until a stuck bot is sent back', 30, 10, 120, 5),
    ('BotChat', 'Teamwork', 'Chat', 1, ((0, 'Off'), (1, 'Callouts and thanks'), (2, 'Banter too'))),
    ('Vehicles', 'Vehicles', 'Tanks and cars', 2, ((0, 'Never'), (1, 'Passengers only'), (2, 'Drive too'))),
    ('TankBattle', 'Vehicles', 'Tank battle: everybody who can takes a vehicle (Arizona only)', 0, 0, 1, 1),
    ('Helicopters', 'Vehicles', 'Fly helicopters', 1, 0, 1, 1),
    ('Boats', 'Vehicles', 'Drive boats', 1, 0, 1, 1),
)
PRESETS = (('Usual', {}),
           ('Easygoing', {'AimError': 2.0, 'BotDamage': 0.8, 'RespawnDelay': 14}),
           ('Tough', {'AimError': 0.6, 'BotDamage': 1.5, 'RespawnDelay': 6}),
           ('Tank battle', {'TankBattle': 1, 'RespawnDelay': 3, 'OpeningRush': 0}),
           ('On foot', {'Vehicles': 0, 'Helicopters': 0, 'Boats': 0}),
           ('Last stand', {'GuardEvery': 2, 'RespawnDelay': 3, 'OpeningRush': 0}))
EXIT = {4: 'the server program was not found', 5: 'the server runs as administrator, so Workbench must too',
        6: 'it could not be loaded into the server', 7: 'the bots could not be removed',
        8: 'it refused to start', 31: 'the server closed', 32: 'its start-up check failed'}


class PhoenixError(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def folder(tools_dir):
    return os.path.join(tools_dir, 'phoenix-' + VERSION)


def problem(path):
    """None if Phoenix in this folder is complete and unchanged, else what is wrong."""
    for n, known in ((ATTACH, (ATTACH_SHA256,)), (DLL, (ORIGINAL_SHA256, ARIZONA_SHA256, arizona(path)['sha256']))):
        p = os.path.join(path, 'bin', n)
        if not os.path.isfile(p):
            return '%s is missing (an antivirus may have removed it).' % n
        if sha256(p) not in known:
            return '%s is not the file Workbench knows, so it was not started.' % n
    return None


def installed(tools_dir):
    return os.path.isfile(os.path.join(folder(tools_dir), 'bin', ATTACH))


def has_maps(path):
    """Whether the newest ready-made map data is there."""
    try:
        with open(os.path.join(path, 'navcache', MAPS_MARK), 'rb') as fh:
            return MAPS_PACK in fh.read(4096).decode('utf-8', 'replace')
    except (IOError, OSError):
        return False


def has_arizona():
    """The Workbench download on Nexus comes without Arizona; it plays with the author's own bots."""
    return os.path.isfile(os.path.join(ARIZONA, 'PhoenixBC2.zip'))


def _bots(data):
    """A bots .json as a dict, or None if something in it is not what it should be."""
    try:
        d = json.loads(data.decode('utf-8'))
        good = (isinstance(d['number'], int) and re.match(r'^[0-9a-f]{64}$', d['sha256']) and re.match(r'^arizona[0-9]{1,4}\.zip$', d['zip'])
                and re.match(r'^[0-9.]{1,12}$', d['needs']))
        return {'number': d['number'], 'sha256': d['sha256'], 'zip': d['zip'], 'needs': d['needs'],
                'what': [str(x)[:300] for x in d.get('what', [])][:12], 'test': bool(d.get('test')), 'pick': bool(d.get('pick'))} if good else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def arizona(path):
    """The Arizona to play with: {number, sha256, file}. The one that came with Workbench, or a newer one from get_bots."""
    best = {'number': ARIZONA_NUMBER, 'sha256': ARIZONA_SHA256, 'file': os.path.join(ARIZONA, 'PhoenixBC2.zip'),
            'what': ARIZONA_NEWS}
    try:
        with open(os.path.join(path, 'arizona', 'bots.json'), 'rb') as fh:
            d = _bots(fh.read(65536))
    except (IOError, OSError):
        return best
    got = os.path.join(path, 'arizona', d['zip']) if d else ''
    return {'number': d['number'], 'sha256': d['sha256'], 'file': got, 'what': d['what'], 'pick': d['pick']} \
        if d and (d['number'] > ARIZONA_NUMBER or d['pick']) and os.path.isfile(got) else best


def list_bots(path, download, test=False):
    """The Arizonas on Workbench's page to choose from (versions.json), newest first. test: the test ones too."""
    tmp = os.path.join(path, 'arizona', 'list.tmp')
    if not os.path.isdir(os.path.dirname(tmp)):
        os.makedirs(os.path.dirname(tmp))
    try:
        download(BOTS_URL + 'versions.json', tmp)
        with open(tmp, 'rb') as fh:
            raw = json.loads(fh.read(262144).decode('utf-8'))
    except ValueError:
        return []
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)
    found = [_bots(json.dumps(x).encode('utf-8')) for x in raw[:40]] if isinstance(raw, list) else []
    return sorted((x for x in found if x and (test or not x['test'])), key=lambda x: -x['number'])


def find_bots(path, download, test=False, picked=False):
    """The newest Arizona on Workbench's page if it is newer than the one here, else None. test: look at the test ones too.
    Who picked a version stays with it: None then, unless picked."""
    if arizona(path).get('pick') and not picked:
        return None
    tmp, best = os.path.join(path, 'arizona', 'look.tmp'), None
    if not os.path.isdir(os.path.dirname(tmp)):
        os.makedirs(os.path.dirname(tmp))
    for name in ('public.json', 'test.json')[:2 if test else 1]:
        try:
            download(BOTS_URL + name, tmp)
            with open(tmp, 'rb') as fh:
                d = _bots(fh.read(65536))
        finally:
            if os.path.isfile(tmp):
                os.remove(tmp)
        if d and (d['number'] > (best or arizona(path))['number'] or (picked and not best and arizona(path).get('pick') and d['number'] != arizona(path)['number'])):
            best = d
    return best


def unpick(path):
    """Newer bots again for somebody who had stayed with one version."""
    p = os.path.join(path, 'arizona', 'bots.json')
    try:
        with open(p, 'rb') as fh:
            d = _bots(fh.read(65536))
        if d and d['pick']:
            with open(p, 'wb') as fh:
                fh.write(json.dumps(dict(d, pick=False)).encode('utf-8'))
    except (IOError, OSError):
        pass


def get_bots(path, d, download, progress=None, pick=False):
    """Downloads an Arizona found by find_bots or list_bots, checks it and keeps it for the next match. pick: stay with this one."""
    d = dict(d, pick=pick)
    home = os.path.join(path, 'arizona')
    tmp = os.path.join(home, 'new.tmp')
    try:
        download(BOTS_URL + d['zip'], tmp, progress)
        try:
            with zipfile.ZipFile(tmp) as z:
                data = z.read(DLL)
        except (KeyError, zipfile.BadZipfile) as ex:
            raise PhoenixError('The new bots did not arrive whole: %s' % ex)
        if hashlib.sha256(data).hexdigest() != d['sha256']:
            raise PhoenixError('The new bots are not the ones Workbench\'s page describes, so they are not used. Try again in some minutes.')
        old = [n for n in os.listdir(home) if n.endswith('.zip')]
        shutil.move(tmp, os.path.join(home, d['zip']))
        with open(os.path.join(home, 'bots.json'), 'wb') as fh:
            fh.write(json.dumps(d).encode('utf-8'))
        for n in old:
            if n != d['zip']:
                os.remove(os.path.join(home, n))
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)


def choose(path, original=False):
    """Puts Arizona's or the author's PhoenixBC2.dll in place. The original is kept in bin\\original."""
    dll, kept = os.path.join(path, 'bin', DLL), os.path.join(path, 'bin', 'original', DLL)
    now = sha256(dll) if os.path.isfile(dll) else None
    if now == ORIGINAL_SHA256 and not os.path.isfile(kept):
        if not os.path.isdir(os.path.dirname(kept)):
            os.makedirs(os.path.dirname(kept))
        shutil.copyfile(dll, kept)
    az = arizona(path)
    if az['number'] != ARIZONA_NUMBER and not original:         # downloaded bots that got damaged: back to the ones Workbench brought
        try:
            with zipfile.ZipFile(az['file']) as z:
                if hashlib.sha256(z.read(DLL)).hexdigest() != az['sha256']:
                    raise KeyError(DLL)
        except (IOError, OSError, KeyError, zipfile.BadZipfile):
            os.remove(az['file'])
            az = arizona(path)
    want = ORIGINAL_SHA256 if original else az['sha256']
    if now == want:
        return
    try:
        if original:
            with open(kept, 'rb') as fh:
                data = fh.read()
        else:
            with zipfile.ZipFile(az['file']) as z:
                data = z.read(DLL)
    except (IOError, OSError, KeyError, zipfile.BadZipfile) as ex:
        raise PhoenixError('The bots\' program file could not be read: %s' % ex)
    if hashlib.sha256(data).hexdigest() != want:
        raise PhoenixError('The bots\' program file is not the one Workbench knows.')
    try:
        with open(dll, 'wb') as fh:
            fh.write(data)
    except (IOError, OSError) as ex:
        raise PhoenixError('The bots could not be put in place. Is a server from before still running? (%s)' % ex)


def give_paths(server_dir):
    """The paths people drew for everybody (arizona/paths), for maps nobody drew on here. Returns how many files."""
    src, dst, n = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'arizona', 'paths'), os.path.join(server_dir, 'PhoenixNavcache'), 0
    zones, to = os.path.join(ARIZONA, 'areas.txt'), os.path.join(dst, 'areas.txt')      # how far out the bots may go
    if os.path.isfile(zones) and not (os.path.isfile(to) and os.path.getsize(to) == os.path.getsize(zones)):
        if not os.path.isdir(dst):
            os.makedirs(dst)
        shutil.copyfile(zones, to)
    if os.path.isdir(src):
        for name in os.listdir(src):
            to = os.path.join(dst, name)
            if name.endswith('.hand') and not os.path.exists(to):
                if not os.path.isdir(dst):
                    os.makedirs(dst)
                shutil.copyfile(os.path.join(src, name), to)
                n += 1
    return n


def add_maps(path, download, progress=None):
    """Gets the maps the bots know already. Files that are there stay. Returns how many files came."""
    zp, n = path + '.maps', 0
    try:
        download(MAPS_URL, zp, progress)
        if sha256(zp) != MAPS_SHA256:
            raise PhoenixError('The map data is not the file Workbench knows.')
        dest = os.path.join(path, 'navcache')
        if not os.path.isdir(dest):
            os.makedirs(dest)
        with zipfile.ZipFile(zp) as z:
            for i in z.infolist():
                m = re.match(r'^navcache/(bc2v2_[a-z0-9_]+\.[a-z]+|%s|LICENSE\.txt)$' % re.escape(MAPS_MARK), i.filename)
                if m and (not m.group(1).startswith('bc2v2') or not os.path.exists(os.path.join(dest, m.group(1)))):
                    with open(os.path.join(dest, m.group(1)), 'wb') as fh:
                        fh.write(z.read(i))
                    n += 1
    finally:
        if os.path.isfile(zp):
            os.remove(zp)
    return n


def unpack(zip_path, dest):
    """Unpacks a zip whose files sit in one top folder; nothing can land outside dest."""
    with zipfile.ZipFile(zip_path) as z:
        for i in z.infolist():
            parts = i.filename.replace('\\', '/').split('/')[1:]
            if not parts or not parts[-1]:
                continue
            if any(p in ('', '.', '..') or ':' in p for p in parts):
                raise PhoenixError('The download has an unsafe file name: %s' % i.filename)
            out = os.path.join(dest, *parts)
            if not os.path.isdir(os.path.dirname(out)):
                os.makedirs(os.path.dirname(out))
            with z.open(i) as src, open(out, 'wb') as dst:
                shutil.copyfileobj(src, dst)


def install(tools_dir, download, progress=None, log=None):
    """download(url, dest, progress) fetches the zips. Returns the folder."""
    if not os.path.isdir(tools_dir):
        os.makedirs(tools_dir)
    dest = folder(tools_dir)
    zp, tmp = dest + '.zip', dest + '.new'
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        download(URL, zp, progress)
        unpack(zp, tmp)
        bad = problem(tmp)
        if bad:
            raise PhoenixError(bad)
        try:
            add_maps(tmp, download, progress)
        except Exception as ex:                 # the bots can still learn every map themselves
            if log:
                log('Private Match: the ready-made map data did not come (%s). The bots learn the maps themselves.' % ex)
        shutil.rmtree(dest, ignore_errors=True)
        os.rename(tmp, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.isfile(zp):
            os.remove(zp)
    return dest


def set_options(path, **values):
    """Changes keys in phoenix.ini; comments and the other settings stay."""
    p = os.path.join(path, 'phoenix.ini')
    with open(p, 'rb') as fh:
        text = fh.read().decode('utf-8', 'replace')
    for k, v in values.items():
        text, n = re.subn(r'(?m)^%s=[^\r\n]*' % re.escape(k), '%s=%s' % (k, v), text)
        if not n and k in ('OpeningRush', 'Versus', 'BestBot', 'SquadClaude', 'DiceTeam', 'Santa', 'TankBattle', 'HeadHunters', 'BodyArmor',
                           'SquadSpawn', 'DefenderSight', 'ClanTag', 'EnemyAmmoLimit', 'Magoo', 'CrateSplash', 'VehiclesOnly', 'AttackerTickets', 'RushHelp'):   # ours, so the author's file does not have them
            text = re.sub(r'(?m)^(\[Behaviour\][^\n]*\n)', lambda m: m.group(1) + '%s=%s%s' % (
                k, v, '\r\n' if m.group(1).endswith('\r\n') else '\n'), text, count=1)
        elif not n:
            raise PhoenixError('phoenix.ini has no %s setting.' % k)
    with open(p, 'wb') as fh:
        fh.write(text.encode('utf-8'))


def tuned(key, value):
    """The value as phoenix.ini wants it, or PhoenixError."""
    for t in TUNE:
        if t[0].lower() == key.lower():
            try:
                v = float(value)
            except (TypeError, ValueError):
                raise PhoenixError('%s needs a number.' % t[0])
            if isinstance(t[4], tuple):
                if v not in [c[0] for c in t[4]]:
                    raise PhoenixError('%s can be %s.' % (t[0], ', '.join(str(c[0]) for c in t[4])))
            elif not t[4] <= v <= t[5]:
                raise PhoenixError('%s goes from %s to %s.' % (t[0], t[4], t[5]))
            return t[0], (round(v, 2) if isinstance(t[3], float) else int(round(v)))
    raise PhoenixError('The bots have no setting called %s.' % key)


def tuning(chosen):
    """Every tuner setting with its value: the usual one unless chosen has a valid other one."""
    out = dict((t[0], t[3]) for t in TUNE)
    for k, v in (chosen or {}).items():
        try:
            k, v = tuned(k, v)
        except PhoenixError:
            continue
        out[k] = v
    return out


def fit(per_team, slots):
    """Bots per team that leave a place for the player."""
    return max(1, min(per_team, (slots - 1) // 2))


def group_size(per_team):
    """Bots go for flags in groups. The usual four a group leaves flags alone when the teams are small."""
    return 2 if per_team <= 8 else 3 if per_team <= 12 else 4


def attach(path, pid):
    bad = problem(path)
    if bad:
        raise PhoenixError(bad)
    flags = 0x00000010 if os.name == 'nt' else 0          # its own window, which shows what the bots do
    return subprocess.Popen([os.path.join(path, 'bin', 'PhoenixAttach.exe'), '--start', '--pid', str(pid)],
                            cwd=os.path.join(path, 'bin'), creationflags=flags)


def runs(path):
    """Names of the report folders, oldest first (each start of Phoenix makes one)."""
    reports = os.path.join(path, 'reports')
    try:
        return sorted(n for n in os.listdir(reports) if os.path.isdir(os.path.join(reports, n)))
    except OSError:
        return []


def _run_text(path, run):
    try:
        with open(os.path.join(path, 'reports', run, 'runtime.log'), 'rb') as fh:
            return fh.read(8 << 20).decode('utf-8', 'replace')
    except (IOError, OSError):
        return ''


def progress(path, run):
    """How far the bots are with learning the map in this run: ('start' | 'grid' | 'check' | 'done', percent or None)."""
    text = _run_text(path, run)
    if LEARNED.search(text):
        return 'done', None
    if re.search(r'nav: (grid \S+ complete|loaded cached grid)', text):
        return 'check', None
    pct = re.findall(r'nav building (\d+)%', text)
    return ('grid', int(pct[-1])) if pct else ('start', None)


def score(text):
    """AZ vs PHX: the newest score in the bots' log, as short lines. PHX is Arizona with everything we changed switched
    off, not the author's own program."""
    m = re.findall(r'versus: Arizona \(team (\d)\) flags (\d+) held (\d+)% kills (\d+) deaths (\d+) lost (\d+)% \| '
                   r'Phoenix \(team \d\) flags (\d+) held (\d+)% kills (\d+) deaths (\d+) lost (\d+)%', text)
    if not m:
        return []
    v = m[-1]
    return ['AZ (team %s) %s : %s PHX flags taken' % (v[0], v[1], v[6]), 'flags held: AZ %s%%, PHX %s%%' % (v[2], v[7]),
            'kills: AZ %s, PHX %s' % (v[3], v[8]), 'walking that led nowhere: AZ %s%%, PHX %s%%' % (v[5], v[10])]


TAGS = 'dogtags.txt'


def dog_tags(path):
    """The knife kills with a human in them, oldest first: (date, time, map, who knifed, who got it, side of the human:
    'killer', 'victim' or 'both'). Arizona writes one line for each into its own folder."""
    try:
        with open(os.path.join(path, TAGS), 'rb') as fh:
            text = fh.read(4 << 20).decode('mbcs' if os.name == 'nt' else 'utf-8', 'replace')
    except (IOError, OSError):
        return []
    rows = [tuple(x.strip() for x in line.split('\t')) for line in text.splitlines()]
    return [r[:7] for r in rows if len(r) in (6, 7) and r[5] in ('killer', 'victim', 'both')]


def _rank(row):
    """The victim's rank: written down since Arizona 11, before that worked out like the bots' code does."""
    if len(row) > 6 and row[6].isdigit():
        return min(50, int(row[6]))
    h = 2166136261
    for c in bytearray(row[4].encode('utf-8')):
        h = (h ^ c) * 16777619 & 0xffffffff
    return 1 + h % 50


def game_tags(rows):
    """The tags you took, the way the game keeps them (one line per name in the emulator's .dog file): name (16 bytes), days
    since 2008 (float), how many in gold (their rank 41 and up), silver (21 and up) and bronze, rank, new. {number: line}"""
    out = {}
    for r in rows:
        if r[5] == 'victim':
            continue
        name = r[4].encode('ascii', 'replace')[:15]
        t = out.setdefault(name, [0.0, 0, 0, 0, 0])
        rank = _rank(r)
        try:
            t[0] = (calendar.timegm(time.strptime('%s %s' % r[:2], '%Y-%m-%d %H:%M')) - 1199145600) / 86400.0
        except ValueError:
            pass
        t[1 if rank >= 41 else 2 if rank >= 21 else 3] += 1
        t[4] = rank
    lines = {}
    for name, t in out.items():
        key = str(zlib.crc32(name) & 0x7fffffff)
        data = struct.pack('<16sfHHHBB', name, t[0], t[1], t[2], t[3], t[4], 0)
        lines[key] = '%s=%s' % (key, base64.b64encode(data).decode('ascii').replace('=', '%3d'))
    return lines


def write_game_tags(rows, dog):
    """Puts your collection into the emulator's file for this player; other lines in it stay. True if it changed."""
    lines = game_tags(rows)
    try:
        with open(dog) as fh:
            old = [x for x in fh.read().split('\n') if x.strip()]
    except (IOError, OSError):
        old = []
    new = [lines.pop(x.split('=')[0], x) for x in old] + [lines[k] for k in sorted(lines)]
    if new == old or not os.path.isdir(os.path.dirname(dog)):
        return False
    with open(dog + '.new', 'w') as fh:
        fh.write(''.join(x + '\n' for x in new))
    if os.path.isfile(dog):
        os.remove(dog)
    os.rename(dog + '.new', dog)
    return True


def tag_table(rows):
    """Your collection: [(name, tags you took, tags they took, when it was last)], most of yours first."""
    out = {}
    for day, at, _map, killer, victim, side in (r[:6] for r in rows):
        other = killer if side == 'victim' else victim
        n = out.setdefault(other, [0, 0, ''])
        n[1 if side == 'victim' else 0] += 1
        n[2] = '%s %s' % (day, at)
    return sorted(((k, v[0], v[1], v[2]) for k, v in out.items()), key=lambda r: (-r[1], -r[2], r[0].lower()))


def report(path, run):
    """What the bots did in this run, for a test script's report: a list of short lines."""
    text = _run_text(path, run)
    maps = [m for m in re.finditer(r'level: Levels/\S+ - ([^\r\n]+)', text)]
    out = []
    if len(maps) > 1:                                         # the map was changed in the game: the last one counts
        out.append('maps: %s; this is about the last one' % ', '.join(m.group(1) for m in maps))
        text = text[maps[-1].start():]
    head = len(out)
    for team in ('1', '2'):
        m = re.search(r'director: team %s (.*:(?:attack|defend|guard|patrol) .*)' % team, text)
        if m:
            split = [(n.strip(), c) for n, c in re.findall(r'(.+?):(?:attack|defend|guard|patrol) (\d+)\+?', m.group(1))]
            out.append('team %s ran for: %s' % (team, ', '.join('%s %s' % x for x in split)))
    if len(out) == head:
        return out
    out += score(text)
    ups = re.findall(r"flags: .* is now team (\d)'s", text)
    out.append('flags taken: team 1 %d, team 2 %d; bots stuck and sent back: %d' % (
        ups.count('1'), ups.count('2'), text.count('redeploying it')))
    lost = re.findall(r'meter: \d+ of (\d+) stretches went nowhere \(([\d.]+)%\)', text)
    if lost and int(lost[-1][0]):
        out.append('of the time without an enemy near, bots went nowhere: %s%% (whole run)' % lost[-1][1])
    if re.search(r'status: .*humans [1-9]', text):
        out.append('you were in the match')
    elif 'status: ' in text:
        out.append('you were not in the match (yet)')
    return out


# Napisal's versions of maps with the same ground: the bots' data for one is the data for the other
TWINS = (('nam_mp_005cq', 'nam_nam_005cq'), ('mp_sp_004cq', 'air_mp_sp_004cq'), ('bc1_cross_roads_cq', 'bc1_cross_helis_cq'))


def learned(path, server_dir):
    """Maps (level names, lower case) the bots know: learned next to the server, or in the data that comes with Phoenix
    (which it copies there itself). A map is known when its finished vehicle check (.dscan) is there; the .objectives
    file of the same name says which map it is."""
    out = set()
    for d in (os.path.join(server_dir, 'PhoenixNavcache'), os.path.join(path, 'navcache')):
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            if not n.endswith('.dscan') or n[:-6] + '.nav' not in names:
                continue
            try:
                with open(os.path.join(d, n[:-6] + '.objectives'), 'rb') as fh:
                    level = re.search(r'(?m)^level Levels/(\S+)', fh.read(4096).decode('utf-8', 'replace'))
            except (IOError, OSError):
                continue
            if level:
                out.add(level.group(1).lower())
    for a, b in TWINS:
        if a in out or b in out:
            out.update((a, b))
    return out


def newest_log(path):
    """The last run's runtime.log (or injector.log), or None."""
    reports = os.path.join(path, 'reports')
    try:
        runs = sorted(n for n in os.listdir(reports) if os.path.isdir(os.path.join(reports, n)))
    except OSError:
        return None
    for n in ('runtime.log', 'injector.log'):
        p = os.path.join(reports, runs[-1], n) if runs else ''
        if os.path.isfile(p):
            return p
    return None
