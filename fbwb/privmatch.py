"""Private Match: an offline Bad Company 2 match on this PC, with bots on maps that have them.

It runs three programs the user already has:
  - the master server emulator (MASE, mase_bc2.exe, by Zapeth), so the game logs in locally instead of EA/Rome,
  - a dedicated server folder (Frost.Game.Main_Win32_Final.exe, R34; or another server program such as R25),
  - the game itself (BFBC2Game.exe).
The emulator's hook (dinput8.dll + bfbc2.ini) goes next to BFBC2Game.exe and next to the server program while
the match runs. Whatever was there before (Project Rome's dinput8.dll) is renamed to *.privatematch-backup and
put back when the match ends (or later, from the window, if Workbench was closed during a match).

Bots, two kinds. Project Phoenix (see phoenix.py) adds bots to both teams on a normal server. Bot maps
(Napisal's, Diesel's...) have them in the map itself, on one team; a player who joins that team crashes the server.
A small admin connection (the server's RCON, the same one PRoCon uses) moves players off the bot team.

Credits: MASE and its hook by Zapeth; bot maps by Napisal (and Diesel); DICE's admin protocol.
"""
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import threading
import time

from . import autologin
from . import lobby
from . import phoenix as px
from . import serverid

SERVER_EXE = 'Frost.Game.Main_Win32_Final.exe'
GAME_EXE = 'BFBC2Game.exe'
MASE_EXE = 'mase_bc2.exe'
BACKUP = '.privatematch-backup'
ADDED = '.privatematch-added'          # marks a hook file that had nothing in its place before the match
SERVER_NAME = 'Workbench Private Match'
HOOK_FILES = ('dinput8.dll', 'bfbc2.ini')
ZAPETH_HOOK_SIZES = (37888,)            # MASE v0.8/v0.9 dinput8.dll
ROME_HOOK_MIN = 400000                  # Project Rome / Emulator Nexus hooks are ~1 MB

DEFAULT_ARGS = ('-Login bfbc2_1 -Password password -Ranking -Country US -port 19567 -serverInstancePath "instance/" '
                '-heartBeatInterval 20000 -plasmaServerLog 0 -displayAsserts 0 -crashDumpErrors 1 '
                '-mapPack2Enabled 1 -region EU')

HOOK_INI = """[info]
host=127.0.0.1
connect_to_retail=0
executable_type=auto
show_console=0

[client]
reroute_http=0

[server]
ranking_min_players=1
deserting_allowed=0
instant_spawn=%(instant)d
unlimited_ammo=%(ammo)d
health_mode=%(health)d
"""

# names from the game, Napisal's ProCon map list ("[Ai]" = bots) and Diesel's bot server
NAMES = {
    'mp_001': 'Panama Canal', 'mp_002': 'Valparaiso', 'mp_003': 'Laguna Alta', 'mp_004': 'Isla Inocentes',
    'mp_005': 'Atacama Desert', 'mp_006': 'Arica Harbor', 'mp_007': 'White Pass', 'mp_008': 'Nelson Bay',
    'mp_009': 'Laguna Presa', 'mp_012': 'Port Valdez', 'bc1_harvest_day': 'Harvest Day', 'bc1_oasis': 'Oasis',
    'mp_sp_002': 'Cold War', 'mp_sp_005': 'Heavy Metal', 'nam_mp_002': 'Vantage Point', 'nam_mp_003': 'Hill 137',
    'nam_mp_005': 'Cao Son Temple', 'nam_mp_006': 'Phu Bai Valley', 'nam_mp_007': 'Operation Hastings',
    'mp_sp_003gr': 'Beni River (Napisal)', 'mp_sp_001gr': 'Aurora (Napisal)', 'mp_sp_004gr': 'Snow Blind CO-OP (Napisal)',
    'mp_sp_008gr': 'Las Montanas (Napisal)', 'ons_mp_002': 'Onslaught Valparaiso CO-OP (Napisal)',
    'ons_mp_004': 'Onslaught Isla Inocentes CO-OP (Napisal)', 'ons_mp_005gr': 'Onslaught Atacama CO-OP (Napisal)',
    'air_mp_004': 'Isla Inocentes Air Support (Napisal)', 'air_mp_006': 'Arica Harbor Air Support (Napisal)',
    'mp_sp_004': 'Snow Blind CO-OP (Napisal)', 'mp_sp_004cq': 'Snow Blind (Napisal)',
    'mp_sp_006': 'Sangre Del Toro CO-OP (Napisal)', 'mp_sp_006cq': 'Sangre Del Toro (Napisal)',
    'mp_sp_008cq': 'Las Montanas CO-OP (Napisal)', 'mp_sp_008': 'Las Montanas (Napisal)',
    'nam_nam_005cq': 'Cao Son Temple (Napisal)', 'mp_sp_001cq': 'Aurora (Napisal)',
    'mp_zombie_mod_001': 'Zombie Mod (Napisal)', 'air_mp_sp_001cq': 'Aurora WW2 Planes (Napisal)',
    'air_mp_sp_004cq': 'Snow Blind Flight (Napisal)', 'mp_napimap_001': 'Original Map by Napisal',
    'mp_tankbattle_001': 'Tank Battle (Napisal)', 'mp_tankbattle_002': 'Tank Battle vs bots (Napisal)',
}
# Napisal's own list: which of his maps have bots, and their game mode
NAPISAL_BOTS = {'mp_sp_001gr', 'mp_sp_004gr', 'mp_sp_008gr', 'ons_mp_002', 'ons_mp_004', 'ons_mp_005gr',
                'mp_sp_004', 'mp_sp_006', 'mp_sp_008cq', 'mp_tankbattle_002'}
# Which team the bots spawn on (counted from the bot spawn points in the level files); team 2 unless listed.
# ons_mp_002 is Napisal's, mp_008 is Diesel's.
BOT_TEAM = {'ons_mp_002': 1, 'mp_008': 1}
NAPISAL_RUSH = {'mp_sp_003gr', 'mp_sp_001gr', 'mp_sp_004gr', 'mp_sp_008gr', 'ons_mp_002', 'ons_mp_004',
                'ons_mp_005gr', 'air_mp_004', 'air_mp_006'}
NAPISAL_MAPS = {k for k, v in NAMES.items() if 'Napisal' in v}
PLAIN_CONQUEST = {'mp_001', 'mp_003', 'mp_005', 'mp_007'}
MODES = ('CONQUEST', 'RUSH', 'SQRUSH', 'SQDM')

# The full server with the normal maps, as its author publishes it; checked against this checksum after the download
FULL_SERVER = {'name': 'Bc2emu V09', 'folder': 'Bc2emu', 'size': 437406478,
               'sha256': 'd1b25860f23af15cbab6549d41840836056ab38a49357eb3064a7d00f6d9f04b',
               'url': 'https://sourceforge.net/projects/battlefieldbadcompany2mase/files/Bc2emu_V09.rar/download',
               'page': 'https://sourceforge.net/projects/battlefieldbadcompany2mase/files/', 'archive_id': 'Bc2emu_V09.rar'}

# File Library: where the parts come from (the authors' own pages; nothing is included in Workbench)
LINKS = [
    {'name': 'Emulator and full server (MASE, Bc2emu V09)', 'url': 'https://sourceforge.net/projects/battlefieldbadcompany2mase/files/',
     'summary': 'Get Bc2emu_V09.rar: the local login server by Zapeth and a server with all the normal maps, which '
                'is what Project Phoenix needs.'},
    {'name': 'Napisal\'s bot maps (server and client)',
     'url': 'https://www.mediafire.com/folder/v25xupejm4cvq/BFBC2+Modpack+Server+&+Client',
     'summary': 'Co-op and Onslaught maps with bots, by Napisal. The client part is about 7.8 GB.'},
    {'name': 'Project Phoenix (bots on both teams)', 'url': px.PAGE,
     'summary': 'By sumemailadress-eng. Private Match downloads it for you; this is its page.'},
    {'name': 'BFBC2 Mixed Mode', 'url': 'https://github.com/sX-To22ek95PL/BFBC2-MixedMode-32-Players',
     'summary': 'Bad Company 2 and Vietnam maps in one rotation for 32 players, by sX-To22ek95PL.'},
]


class MatchError(Exception):
    pass


# ------------------------------------------------------------------ finding things
def _walk_find(root, name, depth=3):
    root = os.path.abspath(root)
    base = root.count(os.sep)
    for dp, dn, fns in os.walk(root):
        if any(f.lower() == name.lower() for f in fns):
            return os.path.join(dp, [f for f in fns if f.lower() == name.lower()][0])
        if dp.count(os.sep) - base >= depth:
            dn[:] = []
    return None


def _child(folder, name):
    """A child of folder by name, case ignored (server folders mix Instance/instance)."""
    try:
        for n in os.listdir(folder):
            if n.lower() == name.lower():
                return os.path.join(folder, n)
    except OSError:
        pass
    return None


def server_programs(folder):
    """Server programs in the folder (Frost*.exe), main one first."""
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for n in names:
        if n.lower().startswith('frost') and n.lower().endswith('.exe'):
            out.append(n)
    out.sort(key=lambda n: n.lower() != SERVER_EXE.lower())
    return out


def server_version(path):
    """'R25', 'R34'... from the program's build branch and date, or '?'."""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(4096)
            pe = struct.unpack_from('<I', head, 0x3c)[0]
            stamp = struct.unpack_from('<I', head, pe + 8)[0]
    except Exception:
        return '?'
    y = time.gmtime(stamp)
    if (y.tm_year, y.tm_mon) <= (2010, 11):
        return 'R25'
    if (y.tm_year, y.tm_mon) <= (2011, 1):
        return 'R30'
    if (y.tm_year, y.tm_mon) <= (2011, 4):
        return 'R32'
    return 'R34'


def find_server(folder):
    """{'dir', 'instance', 'levels': [...], 'programs': [...], 'args': str, 'rcon': (port, password)}."""
    exe = _walk_find(folder, SERVER_EXE, 2) or None
    if not exe:
        progs = server_programs(folder)
        if not progs:
            raise MatchError('No server program (%s) in %s.' % (SERVER_EXE, folder))
        d = folder
    else:
        d = os.path.dirname(exe)
    inst = _child(d, 'instance')
    if not inst or not os.path.isdir(inst):
        raise MatchError('The server folder has no "instance" folder (with ServerOptions.ini): %s' % d)
    levels_dir = None
    for sub in (('dist', 'linux', 'levels'), ('dist', 'win32', 'levels')):
        p = d
        for s in sub:
            p = _child(p, s) if p else None
        if p and os.path.isdir(p):
            levels_dir = p
            break
    levels = []
    if levels_dir:
        for n in sorted(os.listdir(levels_dir)):
            if 'common' in n.lower() or not os.path.isdir(os.path.join(levels_dir, n)):
                continue
            levels.append(n)
    ai = set()
    for plat in ('linux', 'win32'):
        p = d
        for s in ('output', plat, 'ai', 'levels'):
            p = _child(p, s) if p else None
        if p and os.path.isdir(p):
            ai.update(n.lower() for n in os.listdir(p))
    return {'dir': d, 'instance': inst, 'levels': levels, 'ai': ai, 'programs': server_programs(d),
            'args': start_args(d), 'rcon': rcon_settings(inst)}


def _places():
    """Where people keep server folders: the desktop, downloads, documents and the top of every drive."""
    home = os.path.expanduser('~')
    out = [os.path.join(home, *n) for n in (('Desktop',), ('OneDrive', 'Desktop'), ('Downloads',), ('Documents',))]
    if os.name == 'nt':
        out += ['%s:\\' % c for c in 'CDEFGHIJKLMNOPQRSTUVWXYZ']
    return out


def discover(places=None, known=()):
    """Server folders on this PC: the known ones that are still there, then what the usual places hold (their folders,
    and one level deeper in folders whose name sounds like a server)."""
    found, seen = [], set()

    def check(d):
        key = os.path.normcase(os.path.abspath(d))
        if key in seen:
            return False
        seen.add(key)
        if os.path.isfile(os.path.join(d, SERVER_EXE)) and _child(d, 'instance'):
            found.append(d)
            return True
        return False

    def subs(d):
        try:
            return [os.path.join(d, n) for n in sorted(os.listdir(d)) if os.path.isdir(os.path.join(d, n))]
        except OSError:
            return []
    for d in known:
        check(d)
    for root in (_places() if places is None else places):
        if not os.path.isdir(root):
            continue
        for d in subs(root):
            if not check(d) and re.search(r'(?i)bf?bc2|bbc2|bad.?company|server|bot', os.path.basename(d)):
                for e in subs(d):
                    check(e)
    return found


def server_title(server):
    """What a server folder's maps are, for the map list."""
    have = {l.lower() for l in server['levels']}
    if have & {'ons_mp_002', 'mp_napimap_001', 'mp_tankbattle_002'}:
        return "Napisal's maps"
    if {'mp_001', 'mp_012cq'} <= have:
        return 'Normal maps'
    if have and have <= {'mp_002', 'mp_005', 'mp_005gr', 'mp_008', 'mp_sp_005cq'}:
        return "Diesel's bot maps"
    return os.path.basename(server['dir'].rstrip('/\\'))


def client_has(game_root, level):
    """True if the game itself has this map (Napisal's maps need his client pack)."""
    for sub in (('Package', 'levels'), ('Dist', 'win32', 'levels')):
        p = game_root
        for n in sub:
            p = _child(p, n) if p else None
        if p and _child(p, level):
            return True
    return False


def start_args(server_dir):
    """The command-line options from the folder's start .bat, or Workbench's defaults."""
    try:
        bats = [n for n in os.listdir(server_dir) if n.lower().endswith('.bat')]
    except OSError:
        bats = []
    for n in sorted(bats):
        try:
            with open(os.path.join(server_dir, n)) as fh:
                for line in fh:
                    m = re.search(r'(?i)frost\.game\.main_win32_final\.exe"?\s+(.*)$', line.strip())
                    if m and '-serverInstancePath' in m.group(1):
                        found = m.group(1).strip()
                        if found.count('"') % 2:          # the closing mark of the whole command: it would swallow what follows
                            i = found.rindex('"')
                            found = (found[:i] + found[i + 1:]).strip()
                        return quiet(found)
        except (IOError, OSError):
            pass
    return DEFAULT_ARGS


def quiet(args):
    """Without this the server stops at an error box for harmless things, and the match hangs."""
    return args if '-displayasserts' in args.lower() else args + ' -displayAsserts 0'


def rcon_settings(instance):
    port, pw = 48888, ''
    p = os.path.join(instance, 'ServerOptions.ini')
    try:
        with open(p) as fh:
            for line in fh:
                k, _s, v = line.partition('=')
                k, v = k.strip().lower(), v.strip()
                m = re.search(r'(\d+)$', v)                    # 48888, or an address and a port
                if k == 'remoteadminport' and m:
                    port = int(m.group(1))
                elif k == 'remoteadminpassword':
                    pw = v
    except (IOError, OSError):
        pass
    return port, pw


def client_slots(instance):
    """Player slots from ServerOptions.ini (32 if it does not say)."""
    try:
        with open(os.path.join(instance, 'ServerOptions.ini')) as fh:
            m = re.search(r'(?im)^\s*NumGameClientSlots\s*=\s*(\d+)', fh.read())
            return int(m.group(1)) if m else 32
    except (IOError, OSError):
        return 32


def unpackers():
    """Programs on this PC that can unpack a .rar: [(program, arguments before the archive, how the target is given)]."""
    out = []
    for base in (os.environ.get('ProgramFiles'), os.environ.get('ProgramW6432'), os.environ.get('ProgramFiles(x86)')):
        if base:
            out.append((os.path.join(base, 'WinRAR', 'UnRAR.exe'), ['x', '-y', '-idq', '-p-'], '%s' + os.sep))
            out.append((os.path.join(base, '7-Zip', '7z.exe'), ['x', '-y', '-bd', '-bso0'], '-o%s'))
    out.append((os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tar.exe'), ['-xf'], '-C%s'))
    return [t for t in out if os.path.isfile(t[0])]


def unpack_server(rar, base, folder):
    """Unpacks the server download into base/folder. Works in a temporary folder, so nothing half-done stays behind."""
    dest = os.path.join(base, folder)
    if os.path.exists(dest):
        raise MatchError('%s is already there. Nothing was changed.' % dest)
    tmp = dest + '.new'
    flags = 0x08000000 if os.name == 'nt' else 0          # no console window
    try:
        for prog, args, target in unpackers():
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(tmp)
            try:
                code = subprocess.call([prog] + args + [rar, target % tmp], creationflags=flags) if os.name == 'nt' else \
                    subprocess.call([prog] + args + [rar, target % tmp])
            except OSError:
                continue
            got = os.path.join(tmp, folder)
            if code == 0 and os.path.isfile(os.path.join(got, SERVER_EXE)):
                os.rename(got, dest)
                return dest
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    raise MatchError('Nothing on this PC could unpack the .rar file. Install 7-Zip (free, https://www.7-zip.org) and '
                     'try again; the download was kept: %s' % rar)


def find_mase(*folders):
    for f in folders:
        if f and os.path.isdir(f):
            p = _walk_find(f, MASE_EXE, 3)
            if p:
                return p
    return None


def find_zapeth_hook(*folders):
    """The emulator's dinput8.dll (small, ~37 KB) in these folders."""
    for f in folders:
        if not f or not os.path.isdir(f):
            continue
        base = os.path.abspath(f).count(os.sep)
        for dp, dn, fns in os.walk(f):
            for n in fns:
                if n.lower() == 'dinput8.dll':
                    p = os.path.join(dp, n)
                    if os.path.getsize(p) < ROME_HOOK_MIN:
                        return p
            if dp.count(os.sep) - base >= 2:
                dn[:] = []
    return None


def hook_kind(path):
    if not os.path.isfile(path):
        return None
    s = os.path.getsize(path)
    if s in ZAPETH_HOOK_SIZES or s < ROME_HOOK_MIN:
        return 'emulator'
    return 'rome'


# ------------------------------------------------------------------ maps
def map_info(level, ai, names=None):
    """names: maps that were added with a name of their own (extramaps.names)."""
    key = level.lower()
    base = re.sub(r'(cq|gr|sr|sdm|r)$', '', key) if key.startswith(('mp_0', 'bc1_', 'nam_mp_', 'mp_sp_00')) else key
    base = base.rstrip('_')
    if key in (names or {}):
        name = names[key]
    elif key in NAMES:
        name = NAMES[key]
    else:
        name = NAMES.get(base, level)
    if key in NAPISAL_RUSH:
        mode = 'RUSH'
    elif key.endswith('sdm'):
        mode = 'SQDM'
    elif key.endswith('sr'):
        mode = 'SQRUSH'
    elif key.endswith('cq'):
        mode = 'CONQUEST'
    elif key.endswith(('gr', 'r')) and not key.endswith('_mod_001'):
        mode = 'RUSH'
    elif key in PLAIN_CONQUEST or key.startswith(('mp_sp_', 'mp_napimap', 'mp_zombie', 'mp_tankbattle', 'nam_nam')):
        mode = 'CONQUEST'
    else:
        mode = 'RUSH'
    bots = (key in NAPISAL_BOTS) if key in NAPISAL_MAPS else (key in ai)
    return {'level': level, 'name': name, 'mode': mode, 'bots': bots, 'bot_team': BOT_TEAM.get(key, 2)}


def write_maplist(instance, level, mode, rounds=1):
    p = os.path.join(instance, 'maplist.txt')
    if os.path.isfile(p) and not os.path.isfile(p + BACKUP):
        shutil.copy2(p, p + BACKUP)
    with open(p, 'w') as fh:
        fh.write('%s\nLevels/%s %d\n' % (mode, level.upper(), rounds))


def set_server_options(instance, **want):
    """Settings in ServerOptions.ini, for this match only. A setting that is not there yet is added."""
    p = os.path.join(instance, 'ServerOptions.ini')
    try:
        with open(p) as fh:
            text = fh.read()
    except (IOError, OSError):
        return
    new = text
    for k, v in want.items():
        new, n = re.subn(r'(?im)^%s[ \t]*=.*$' % re.escape(k), lambda m: '%s=%s' % (k, v), new, count=1)
        if not n:
            new, n = re.subn(r'(?im)^(\[Options\][ \t]*)$', lambda m: '%s\n%s=%s' % (m.group(1), k, v), new, count=1)
            if not n:
                new = '%s=%s\n' % (k, v) + new
    if new == text:
        return
    if not os.path.isfile(p + BACKUP):
        shutil.copy2(p, p + BACKUP)
    with open(p, 'w') as fh:
        fh.write(new)


def prepare_server(instance, name, level):
    """The name, an admin port that answers, and the right half of the game. Returns (admin port, password).

    With only a number (or "localhost") for the admin port, the server opens it on the address that belongs to the PC's
    name in the network, not on 127.0.0.1, so nothing on the PC itself finds it there (SocketStreamManagerTcp::listen).
    With the address written out it does what it says. It is then also closed to the rest of the network."""
    port, password = rcon_settings(instance)
    want = {'Name': name, 'RemoteAdminPort': '127.0.0.1:%d' % port}
    if not password:                                      # without a password the port stays shut
        password = want['RemoteAdminPassword'] = 'workbench'
    want['GameModID'] = lobby.half(level)                  # it only starts on a map of this half
    set_server_options(instance, **want)
    return port, password


# The server's own rules: (name in "vars.", text, usual value). DICE's names, the same ones Project Rome's servers use.
RULES = (
    ('friendlyFire', 'Friendly fire: you and your team can hurt each other', False),
    ('hardCore', 'Hardcore: less health, and most of the screen display is gone', False),
    ('crossHair', 'Crosshair', True),
    ('miniMap', 'Minimap', True),
    ('miniMapSpotting', 'Spotted enemies show on the minimap', True),
    ('3dSpotting', 'Spotted enemies get a marker over their head', True),
    ('killCam', 'Kill cam', True),
    ('thirdPersonVehicleCameras', 'Outside view in vehicles', True),
)
RULE_SETS = (
    ('Usual', {}),
    ('Clean screen', {'crossHair': False, 'miniMap': False, 'miniMapSpotting': False, '3dSpotting': False, 'killCam': False}),
    ('Hardcore', {'friendlyFire': True, 'hardCore': True, 'crossHair': False, 'miniMap': False, 'miniMapSpotting': False,
                  '3dSpotting': False, 'killCam': False, 'thirdPersonVehicleCameras': False}),
)


def rules(changed):
    """Every rule with its value: the usual ones, and what the player changed."""
    return dict((k, bool((changed or {}).get(k, usual))) for k, _t, usual in RULES)


def rule_lines(changed):
    return ['vars.%s %s' % (k, 'true' if rules(changed)[k] else 'false') for k, _t, _u in RULES]


# What a match starts with (measured on the server): the server's own 'tickets' level variable goes by percent of it
TICKETS = (('CONQUEST', 200), ('RUSH', 100))


def ticket_count(text):
    """What the player picked or typed in the Tickets box: a number from 10 to 5000, or None for the usual ones"""
    m = re.search(r'\d+', str(text or ''))
    return max(10, min(5000, int(m.group(0)))) if m else None


def ticket_lines(count):
    return ['levelVars.set gamemode %s tickets %d' % (mode, max(1, int(round(count * 100.0 / usual)))) for mode, usual in TICKETS] if count else []


# The game shows the server's own description in its loading screen; without one that box is empty
TIPS = ('A house falls when enough of its wall pieces are gone. The crate inside goes with it.',
        'Rockets, grenades and mortars hurt a crate too, more the closer they land.',
        'Stay 20 seconds in a good spot, in attack or defense, and your bots remember it.',
        'Park a tank for 20 seconds where it hits a crate, and your bots park theirs there later.',
        'Steal the enemy tank beside the crate. The defenders come for you, and your team can arm.',
        'Bots learn the ways you take to a crate. Show them the stairs.')


def tip_line(bots=None):
    """vars.serverDescription for this match: "Bots by Workbench", what is new about them (phoenix.arizona()) and a tip (MrMagoo's
    ideas). The game starts a new line at each |, and takes 400 characters."""
    news = [x for x in (re.sub(r'[^ -~]|["|]', '', x)[:100].strip().rstrip('.') for x in (bots or {}).get('what', [])) if x]
    lines = ['Bots by Workbench: Arizona %d' % bots['number'] if bots else 'Offline match with bots.']
    lines += ['- %s' % x for x in random.sample(news, min(3, len(news)))]
    tip = 'Tip: ' + random.choice(TIPS)
    if len('|'.join(lines + [tip])) <= 390:
        lines.append(tip)
    return 'vars.serverDescription "%s"' % '|'.join(lines)[:390]


def ensure_startup(instance, lines):
    """Adds settings to AdminScripts/Startup.txt (bot maps need vars.profanityFilter false)."""
    d = _child(instance, 'AdminScripts') or os.path.join(instance, 'AdminScripts')
    if not os.path.isdir(d):
        os.makedirs(d)
    p = os.path.join(d, 'Startup.txt')
    text = ''
    if os.path.isfile(p):
        with open(p) as fh:
            text = fh.read()
        if not os.path.isfile(p + BACKUP) and not os.path.isfile(p + ADDED):
            shutil.copy2(p, p + BACKUP)
    else:
        open(p + ADDED, 'w').close()
    out = text.rstrip('\n') + '\n' if text else ''
    for line in lines:
        key = line.split()[0].lower()
        kept = [l for l in out.splitlines() if l.strip().lower().split()[:1] != [key]]
        out = '\n'.join(kept) + ('\n' if kept else '') + line + '\n'
    with open(p, 'w') as fh:
        fh.write(out)


def set_mase_options(mase_exe, unlock_all, local=False):
    """emulator_ip = 127.0.0.1 (if not set), and the unlock switches from its readme."""
    p = os.path.join(os.path.dirname(mase_exe), 'config.ini')
    if not os.path.isfile(p):
        return
    with open(p) as fh:
        lines = fh.read().splitlines()
    if not os.path.isfile(p + BACKUP):
        shutil.copy2(p, p + BACKUP)
    want = {}
    if unlock_all:
        want = {'all_stats_unlocked': 'true', 'all_are_veteran': 'true', 'vietnam_for_all': 'true',
                'specact_for_all': 'true'}
    out = []
    for line in lines:
        k, sep, v = line.partition('=')
        key = k.strip().lower()
        if sep and key == 'emulator_ip' and (local or 'replace_me' in v.lower()):
            line = 'emulator_ip = 127.0.0.1'
        elif sep and key in want:
            comment = v[v.index(';'):] if ';' in v else ''
            line = '%s = %s%s' % (k.strip(), want[key], ('\t\t' + comment) if comment else '')
        out.append(line)
    with open(p, 'w') as fh:
        fh.write('\n'.join(out) + '\n')


# ------------------------------------------------------------------ hook swap (with backup)
def put_hook(folder, hook_dll, ini_text):
    """dinput8.dll + bfbc2.ini of the emulator into folder; what was there is renamed *.privatematch-backup.
    hook_dll: the DLL's bytes (read first: it may be the very file that gets renamed)."""
    for n in HOOK_FILES:
        p = os.path.join(folder, n)
        if os.path.isfile(p + ADDED) or os.path.isfile(p + BACKUP):
            if os.path.isfile(p):
                os.remove(p)
        elif os.path.isfile(p):
            os.rename(p, p + BACKUP)
        else:
            open(p + ADDED, 'w').close()
    with open(os.path.join(folder, 'dinput8.dll'), 'wb') as fh:
        fh.write(hook_dll)
    with open(os.path.join(folder, 'bfbc2.ini'), 'w') as fh:
        fh.write(ini_text)


def restore_hook(folder):
    """Puts back what put_hook replaced and removes what it added. Returns True if anything changed."""
    done = False
    for n in HOOK_FILES:
        p = os.path.join(folder, n)
        if os.path.isfile(p + BACKUP):
            if os.path.isfile(p):
                os.remove(p)
            os.rename(p + BACKUP, p)
            if os.path.isfile(p + ADDED):
                os.remove(p + ADDED)
            done = True
        elif os.path.isfile(p + ADDED):
            if os.path.isfile(p):
                os.remove(p)
            os.remove(p + ADDED)
            done = True
    return done


def restore_files(instance, mase_exe=None):
    paths = [os.path.join(instance, 'maplist.txt'), os.path.join(instance, 'ServerOptions.ini'),
             os.path.join(instance, 'AdminScripts', 'Startup.txt')]
    if mase_exe:
        paths.append(os.path.join(os.path.dirname(mase_exe), 'config.ini'))
    for p in paths:
        if os.path.isfile(p + BACKUP):
            if os.path.isfile(p):
                os.remove(p)
            os.rename(p + BACKUP, p)
        elif os.path.isfile(p + ADDED):
            if os.path.isfile(p):
                os.remove(p)
            os.remove(p + ADDED)


def _read_list(path):
    """The emulator's .lst file: (its header of free numbers, [[column, ...]]). Columns are separated by form feeds."""
    try:
        with open(path) as fh:
            text = fh.read()
    except (IOError, OSError):
        return '', []
    head, sep, rest = text.partition('\n\n')
    if not sep:
        head, rest = '', text
    return head, [l.split('\f') for l in rest.split('\n') if l.strip()]


def _write_list(path, head, rows):
    with open(path + '.new', 'w') as fh:
        fh.write((head + '\n\n' if head else '') + ''.join('\f'.join(r) + '\n' for r in rows))
    if os.path.isfile(path):
        os.remove(path)
    os.rename(path + '.new', path)


def players(mase_exe):
    """Player names in the emulator's list, those named like their account first."""
    rows = _read_list(os.path.join(os.path.dirname(mase_exe), 'database', 'personas.lst'))[1]
    return [r[1] for r in sorted((r for r in rows if len(r) > 3), key=lambda r: r[1] != r[3])]


def valid_player(name):
    return bool(re.match(r'^[A-Za-z0-9_-]{3,16}$', name))


def set_account(mase_exe, name, password):
    """Makes sure the emulator knows this account and player, with this password. It exists only on this PC. Other
    accounts, and the player's stats if there are any, stay as they are. The emulator must not be running."""
    if not valid_player(name):
        raise MatchError('The player name needs 3 to 16 letters or numbers, without spaces.')
    root = os.path.dirname(mase_exe)
    d = os.path.join(root, 'database')
    if not os.path.isdir(os.path.join(d, name)):
        os.makedirs(os.path.join(d, name))
    users, people = os.path.join(d, 'users.lst'), os.path.join(d, 'personas.lst')

    def next_id(head, rows):              # 1 to 3 are the emulator's own; head: numbers it will hand out itself
        return str(max([3] + [int(n) for n in head.split('|') + [r[0] for r in rows] if n.strip().isdigit()]) + 1)
    head, rows = _read_list(users)
    mine = [r for r in rows if len(r) > 2 and r[1] == name]
    if mine:
        mine[0][2] = password
    else:
        mine = [[next_id(head, rows), name, password, 'US', '1980-1-1', '0']]
        rows += mine
    _write_list(users, head, rows)
    head, rows = _read_list(people)
    if not any(len(r) > 1 and r[1] == name for r in rows):
        rows.append([next_id(head, rows), name, mine[0][0], name, '0', '0'])
        _write_list(people, head, rows)
        stats = os.path.join(d, name, name + '.cfg')
        for n in ('stats_unlocked', 'stats'):
            src = os.path.join(root, 'templates', n)
            if os.path.isfile(src) and not os.path.isfile(stats):
                shutil.copyfile(src, stats)
        if not os.path.isfile(os.path.join(d, name, name + '.dog')):
            open(os.path.join(d, name, name + '.dog'), 'w').close()


def leftover(game_dir):
    """True if a match left the emulator's hook in the game folder (Workbench closed during a match)."""
    return any(os.path.isfile(os.path.join(game_dir, n + x)) for n in HOOK_FILES for x in (BACKUP, ADDED)) \
        or _unmarked_hook(game_dir)


def _unmarked_hook(game_dir):
    """0.27.0/0.27.1 left their files behind, without a note, when the game folder had none of its own."""
    ini = os.path.join(game_dir, 'bfbc2.ini')
    if hook_kind(os.path.join(game_dir, 'dinput8.dll')) != 'emulator' or not os.path.isfile(ini):
        return False
    with open(ini) as fh:
        text = fh.read()
    return any(text == HOOK_INI % {'instant': i, 'ammo': a, 'health': 0} for i in (0, 1) for a in (0, 1))


# ------------------------------------------------------------------ the server's admin connection (RCON)
class Rcon(object):
    """BFBC2 remote admin protocol: packets of words (u32 seq, u32 size, u32 count, words: u32 len + text + NUL)."""

    def __init__(self, host, port, timeout=5.0):
        self.sock = socket.create_connection((host, port), timeout)
        self.seq = 0

    @staticmethod
    def encode(seq, words, response=False):
        body = b''
        for w in words:
            b = w.encode('utf-8') if not isinstance(w, bytes) else w
            body += struct.pack('<I', len(b)) + b + b'\x00'
        head = seq & 0x3fffffff
        if response:
            head |= 0x40000000
        return struct.pack('<III', head, 12 + len(body), len(words)) + body

    @staticmethod
    def decode(data):
        head, size, count = struct.unpack_from('<III', data, 0)
        words, pos = [], 12
        for _i in range(count):
            n = struct.unpack_from('<I', data, pos)[0]
            words.append(data[pos + 4:pos + 4 + n].decode('utf-8', 'replace'))
            pos += 5 + n
        return head, words, size

    def _recv(self):
        buf = b''
        while len(buf) < 12:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise MatchError('The server closed the admin connection.')
            buf += chunk
        size = struct.unpack_from('<I', buf, 4)[0]
        while len(buf) < size:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise MatchError('The server closed the admin connection.')
            buf += chunk
        return self.decode(buf[:size])

    def cmd(self, *words):
        self.seq += 1
        self.sock.sendall(self.encode(self.seq, words))
        while True:
            head, resp, _s = self._recv()
            if head & 0x40000000:                # a response (events from the server are skipped)
                return resp

    def login(self, password):
        r = self.cmd('login.plainText', password)
        if not r or r[0] != 'OK':
            raise MatchError('The server refused the admin password (%s).' % (r[0] if r else 'no answer'))

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def parse_players(words):
    """admin.listPlayers answer -> [{'name':..., 'teamId':..., 'squadId':...}]."""
    if not words or words[0] != 'OK':
        return []
    try:
        nf = int(words[1])
        fields = words[2:2 + nf]
        n = int(words[2 + nf])
        vals = words[3 + nf:]
    except (ValueError, IndexError):
        return []
    out = []
    for i in range(n):
        row = vals[i * nf:(i + 1) * nf]
        if len(row) == nf:
            out.append(dict(zip(fields, row)))
    return out


class TeamGuard(threading.Thread):
    """Moves players off the bot team (Napisal's ProconRulz rule, without PRoCon)."""

    def __init__(self, port, password, bot_team, log):
        threading.Thread.__init__(self)
        self.daemon = True
        self.port, self.password, self.bot_team, self.log = port, password, str(bot_team), log
        self.stop_event = threading.Event()
        self.moved = 0

    def run(self):
        conn = None
        while not self.stop_event.is_set():
            try:
                if conn is None:
                    conn = Rcon('127.0.0.1', self.port)
                    conn.login(self.password)
                    self.log('Private Match: connected to the server; it keeps you off the bots\' team.')
                other = '1' if self.bot_team == '2' else '2'
                for p in parse_players(conn.cmd('admin.listPlayers', 'all')):
                    if p.get('teamId') == self.bot_team and p.get('name'):
                        conn.cmd('admin.movePlayer', p['name'], other, '0', 'true')
                        self.moved += 1
                        self.log('Private Match: moved %s off the bot team.' % p['name'])
            except Exception:
                if conn:
                    conn.close()
                conn = None                     # the server is still starting, or restarted: try again
            self.stop_event.wait(2.0)
        if conn:
            conn.close()

    def stop(self):
        self.stop_event.set()


class SidePicker(threading.Thread):
    """Puts you on the side you picked when you come in, and again when a new round starts. In between it leaves you alone, so you can
    still change sides in the game."""

    def __init__(self, match):
        threading.Thread.__init__(self)
        self.daemon = True
        self.match, self.stop_event = match, threading.Event()
        self.done, self.tries = None, 0

    def run(self):
        conn = at = None
        while not self.stop_event.is_set():
            try:
                side, port = self.match.side, self.match.server['rcon']
                if conn and at != port:                       # another server folder since
                    conn.close()
                    conn = None
                if side or not self.match.arrived:
                    if conn is None:
                        conn, at = Rcon('127.0.0.1', port[0]), port
                        conn.login(port[1])
                    self.look(conn, side)
            except Exception:
                if conn:
                    conn.close()
                conn = None                                   # the server is still starting, or changes its map
            self.stop_event.wait(1.0)
        if conn:
            conn.close()

    def look(self, conn, side):
        me = self.match.account[0].lower()
        mine = [p for p in parse_players(conn.cmd('admin.listPlayers', 'all')) if (p.get('name') or '').lower() == me]
        if not mine:
            self.done, self.tries = None, 0
            return
        self.match.arrived = True
        if not side:
            return
        info = conn.cmd('serverInfo')
        now = tuple(info[5:7]) + (side,)                      # the level and its round
        team = mine[0].get('teamId')
        if now == self.done or team not in ('1', '2'):
            return
        word = 'attack' if side == 1 else 'defend'
        if team == str(side):
            self.done, self.tries = now, 0
            self.match.log('Private Match: you %s, as you picked.' % word)
            return
        for squad in ('1', '0'):                              # the bots leave the first squad to you
            if conn.cmd('admin.movePlayer', mine[0]['name'], str(side), squad, 'true')[0] == 'OK':
                break
        self.tries += 1
        if self.tries >= 6:
            self.done, self.tries = now, 0
            self.match.log('Private Match: the server did not let you %s. Is that side full?' % word)

    def stop(self):
        self.stop_event.set()


# ------------------------------------------------------------------ running a match
def _answers(port):
    for host in ('127.0.0.1', 'localhost'):
        try:
            socket.create_connection((host, port), 1.0).close()
            return True
        except OSError:
            pass
    return False


def _programs():
    """Names of the running programs, lower case (Windows)."""
    if os.name != 'nt':
        return ''
    try:
        p = subprocess.Popen(['tasklist', '/FO', 'CSV', '/NH'], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=0x08000000)
        return p.communicate()[0].decode('ascii', 'replace').lower()
    except OSError:
        return ''


def already_running(rcon_port):
    """What is still running from an earlier match: 'emulator', 'server'."""
    names = _programs()
    out = []
    if MASE_EXE in names or _answers(19021):
        out.append('emulator')
    if 'frost.game.main_win32' in names or _answers(rcon_port):
        out.append('server')
    return out


def _server_log(instance, since):
    try:
        logs = [os.path.join(instance, n) for n in os.listdir(instance) if n.lower().startswith('runtimelog')]
        logs = [p for p in logs if os.path.getmtime(p) >= since - 5]
        if not logs:
            return b''
        with open(max(logs, key=os.path.getmtime), 'rb') as fh:
            return fh.read(16 << 20)
    except (IOError, OSError):
        return b''


def server_ready(instance, since):
    """True once the server's own log says that the map is running."""
    return b"' started ----" in _server_log(instance, since)


class Match(object):
    def __init__(self, game_exe, server, program, mase_exe, hook_dll, level, mode, bots, bot_team=2,
                 unlock_all=True, instant_spawn=False, unlimited_ammo=False, log=None,
                 phoenix=None, account=None, health=0, join=False, entries=None, rules=None, side=0, tickets=None):
        """rules: {name: bool} that differ from RULES. health: 0 normal, 1 or 2: DICE's two test modes, passed on by MASE's hook. join: the game goes straight into the
        match (the game's own -requestState option; the emulator gives its first server the number 1).
        side: your team in Rush, 1 attacks and 2 defends, 0 is up to the server (an entry of the list has its own).
        entries: [lobby.Entry]: the game's server list shows all of these; the server changes to the one that is picked.
        account: (player name, password) to have ready in the emulator. phoenix: None, or {'dir': its folder, 'bots': per team, 'difficulty': 1-3, 'learn': True to only learn the map}."""
        self.game_exe, self.server, self.program = game_exe, server, program
        self.mase_exe, self.hook_dll = mase_exe, hook_dll
        self.level, self.mode, self.bots, self.bot_team = level, mode, bots, bot_team
        self.unlock_all, self.instant, self.ammo = unlock_all, instant_spawn, unlimited_ammo
        self.log = log or (lambda m: None)
        self.procs = []
        self.guard = self.picker = None
        self.arrived = False                                  # the player has been seen on the server
        self.side = side if mode in ('RUSH', 'SQRUSH') and not entries and not bots else 0
        self.running = False
        self.phoenix = phoenix
        self.signs_in = False              # the game skips its sign-in screen
        self.account = account
        self.tags = None                                      # what the game's Dog Tags page has already
        self.health, self.join = health, join
        self.rules = dict(rules or {})
        self.tickets = tickets                                # what a match starts with, None: as usual
        self.entries, self.lobby = entries, None
        self.mixed = bool(entries) and len(set(e.home['dir'] for e in entries if e.home)) > 1      # maps of several server folders
        self.used = [server]                                  # every server folder that has something to put back
        self.places = []                                      # see serverid.py
        self.started = 0
        self.phoenix_proc = None
        self.phoenix_before = None
        self.phoenix_state = ''

    def _start(self, args, cwd, console=True, first=False):
        flags = 0x00000010 if (console and os.name == 'nt') else 0      # CREATE_NEW_CONSOLE
        if first:
            flags |= 0x00008000                 # above normal priority: the game must not slow the server down
        how = {'creationflags': flags}
        if console and os.name == 'nt':                 # the server's and emulator's black windows start in the taskbar
            how['startupinfo'] = si = subprocess.STARTUPINFO()
            si.dwFlags |= 1                             # STARTF_USESHOWWINDOW
            si.wShowWindow = 7                          # minimized, and the window you work in stays in front
        p = subprocess.Popen(args, cwd=cwd, **how) if os.name == 'nt' else subprocess.Popen(args, cwd=cwd)
        self.procs.append(p)
        return p

    def start(self, start_game=True):
        sd, inst = self.server['dir'], self.server['instance']
        busy = already_running(self.server['rcon'][0])
        if busy:
            raise MatchError('An %s from before is still running. Close its window first, then press Play again.'
                             % ' and a '.join(busy) if busy[0] == 'emulator' else
                             'A server from before is still running. Close its window first, then press Play again.')
        if self.phoenix:
            self._check_phoenix()
        ini = HOOK_INI % {'instant': int(self.instant), 'ammo': int(self.ammo), 'health': self.health}
        game_dir = os.path.dirname(self.game_exe)
        with open(self.hook_dll, 'rb') as fh:
            hook = fh.read()
        self.running = True                         # from here on stop() has something to put back
        self.started = time.time()
        # 1. files
        put_hook(game_dir, hook, ini)
        self.hook = hook, ini
        self._prepare()
        if self.rules:
            self.log('Private Match: rules changed: %s.' % ', '.join(
                '%s %s' % (k, 'on' if v else 'off') for k, v in sorted(self.rules.items())))
        set_mase_options(self.mase_exe, self.unlock_all, local=bool(self.entries))
        if self.account:
            set_account(self.mase_exe, *self.account)
            self.sync_tags()
            if start_game:
                try:
                    autologin.prepare(*self.account)
                    self.signs_in = True
                except (autologin.LoginError, IOError, OSError, ValueError) as ex:
                    self.log('Private Match: the game will ask you to sign in (%s).' % ex)
        # 2. programs
        self.places = serverid.spots(os.path.join(sd, self.program)) if self.entries else []
        if self.entries and not self.places:
            self.log('Private Match: this server program is not one Workbench knows, so the game lists one map.')
        elif self.entries:
            self.lobby = lobby.Lobby(self.entries, lambda e: self.switch(e.level, e.mode, home=e.home), lambda: self.level.lower(),
                                     self.log, number=lambda n: serverid.set_number(self.server_pid, self.places, n), picked=self._picked)
            self.lobby.bots = 2 * int(self.phoenix['bots']) if self.phoenix else 0
            try:
                self.lobby.start()
                self.log('Private Match: the game will list %d maps.' % len(set(e.level for e in self.entries)))
            except OSError as ex:
                self.lobby = None
                self.log('Private Match: the server browser could not start (%s). The game lists one map.' % ex)
        self._start([self.mase_exe], os.path.dirname(self.mase_exe))
        self.log('Private Match: started the emulator (%s).' % self.mase_exe)
        time.sleep(2.0)
        self._run_server()
        if self.account:
            self.picker = SidePicker(self)
            self.picker.start()
        if start_game:
            time.sleep(3.0)
            go = ['-requestState', 'State_ConnectToGameId', '-requestStateParams', "<data gameid='1'/>"]
            self._start([self.game_exe] + (go if self.join and self.signs_in else []), game_dir, console=False)
            self.log('Private Match: started the game.')

    def _picked(self, e):
        self.side = e.side

    def _prepare(self):
        """The server folder's files, for the map it starts on."""
        sd, inst = self.server['dir'], self.server['instance']
        if os.path.normcase(os.path.abspath(sd)) != os.path.normcase(os.path.abspath(os.path.dirname(self.game_exe))):
            put_hook(sd, *self.hook)
        write_maplist(inst, self.level, self.mode)
        self.server['rcon'] = prepare_server(inst, SERVER_NAME, self.level)
        # (a day without a move: nobody is thrown out for watching from the spawn screen)
        ensure_startup(inst, (['vars.profanityFilter false'] if self.bots or self.mixed else []) + ['vars.idleTimeout 86400'] + ([tip_line(px.arizona(self.phoenix['dir']))] if self.phoenix and not self.phoenix.get('original') else []) + rule_lines(self.rules) + ticket_lines(self.tickets))

    def _run_server(self):
        """Starts the server program, and whoever brings the bots."""
        sd, args = self.server['dir'], self.server['args']
        cmd = '"%s" %s' % (os.path.join(sd, self.program), args) if os.name == 'nt' else \
            [os.path.join(sd, self.program)] + args.split()
        server = self._start(cmd, sd, first=True)
        self.server_pid = server.pid
        self.crossed = False                                  # was on maps of both halves: its list of maps is not its own any more
        self.log('Private Match: started the server %s on %s (%s).' % (self.program, self.level, self.mode))
        if self.bots:
            port, pw = self.server['rcon']
            self.guard = TeamGuard(port, pw, self.bot_team, self.log)
            self.guard.start()
        self.with_phoenix = bool(self.phoenix) and not self.bots
        if self.with_phoenix:
            t = threading.Thread(target=self._add_phoenix, args=(server,))
            t.daemon = True
            t.start()
        return server

    def _move(self, home, level, mode, own):
        """Another server program for the picked map: its folder is another one, or other bots play there. None, or why not."""
        program = self.program if os.path.isfile(os.path.join(home['dir'], self.program)) else SERVER_EXE
        exe = os.path.join(home['dir'], program)
        places = serverid.spots(exe)
        if not places:
            return 'the server program in %s is not one Workbench knows' % home['dir']
        if self.phoenix and not own and px.sha256(exe) != px.SERVER_SHA256:
            return 'the bots do not work with the server program in %s' % home['dir']
        if self.guard:
            self.guard.stop()
            self.guard = None
        old, bots = self.procs[1], self.phoenix_proc
        self.phoenix_proc = self.phoenix_before = None
        self.phoenix_state = ''
        for p in (bots, old):
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:
                    return 'the server before did not close'
        self.server, self.program, self.places = home, program, places
        self.level, self.mode, self.bots = level, mode, own
        if home not in self.used:
            self.used.append(home)
        if own:
            self.bot_team = map_info(level, ())['bot_team']
        self.started = since = time.time() + 5.0              # _server_log looks 5 seconds back: not at the last server's log
        self._prepare()
        server = self._run_server()
        self.procs[1] = self.procs.pop()                      # emulator, server, game: the order stays
        end = time.time() + 60
        while self.running and time.time() < end and server.poll() is None:
            if server_ready(home['instance'], since):
                if self.lobby and not self.lobby.wait_for_server():
                    return 'the emulator does not list it'
                return None
            time.sleep(0.2)
        return 'the server closed' if server.poll() is not None else 'it did not load in time'

    def set_rules(self, changed):
        """New rules for the running server. Returns the ones it did not take."""
        port, pw = self.server['rcon']
        bad, c = [], Rcon('127.0.0.1', port, 6.0)
        try:
            c.login(pw)
            for k, v in rules(changed).items():
                if v != rules(self.rules)[k] and c.cmd('vars.' + k, 'true' if v else 'false')[0] != 'OK':
                    bad.append(k)
        finally:
            c.close()
        self.rules = dict(changed)
        return bad

    def _check_phoenix(self):
        """Everything that can go wrong with Phoenix is found before any file is changed."""
        if self.bots:
            raise MatchError('This map has its own bots. Turn Project Phoenix off for it.')
        if px.sha256(os.path.join(self.server['dir'], self.program)) != px.SERVER_SHA256:
            raise MatchError('Project Phoenix only works with one server program (R34), and this folder has another '
                             'one. Choose %s in Bc2emu V09.' % SERVER_EXE)
        try:
            px.choose(self.phoenix['dir'], self.phoenix.get('original', False))
            bad = px.problem(self.phoenix['dir'])
        except px.PhoenixError as ex:
            bad = str(ex)
        if bad:
            raise MatchError('Project Phoenix: ' + bad)
        self.log('Private Match: bots by %s.' % (
            'Project Phoenix' if self.phoenix.get('original') else 'Arizona (our version of Project Phoenix)'))
        if self.phoenix.get('versus'):
            self.log('Private Match: AZ vs PHX. Team %d plays as Arizona, team %d with our changes switched off.' % (
                self.phoenix['versus'], 3 - self.phoenix['versus']))
        slots = client_slots(self.server['instance'])
        n = px.fit(self.phoenix['bots'], slots)
        if n < self.phoenix['bots']:
            self.log('Private Match: the server has %d places, so %d bots a team.' % (slots, n))
        if not self.phoenix.get('original'):                  # his own file has no such setting
            px.set_options(self.phoenix['dir'], Versus=self.phoenix.get('versus') or 0,
                           Santa=int(self.phoenix.get('santa') or 0),
                           BodyArmor=int(self.phoenix.get('armor') or 0),
                           ClanTag=re.sub(r'[^!-Z^-~]', '', self.phoenix.get('clan') or '')[:8], EnemyAmmoLimit=int(bool(self.ammo)))
            for d in self._dirs():
                try:
                    px.give_paths(d)
                except (IOError, OSError) as ex:
                    self.log('Private Match: the drawn paths could not be copied: %s' % ex)
        px.set_options(self.phoenix['dir'], BotsPerTeam=n, FillTeamsTo=0, Difficulty=self.phoenix['difficulty'],
                       GroupSize=px.group_size(n),
                       NavBuildMsPerTick=20 if self.phoenix.get('learn') else 5,
                       # while they learn, everything is on: without vehicles they would not check the roads
                       **px.tuning({} if self.phoenix.get('learn') else self.phoenix.get('tune')))      # nobody plays: learn faster

    def _add_phoenix(self, server):
        """Waits until the server answers, then lets Phoenix add its bots."""
        self.phoenix_state = 'waiting for the server'
        t0 = time.time()
        # Its log tells when the map runs. Without that: the admin port, or simply enough time (Phoenix itself waits
        # for a level, so being early or late does no harm).
        while self.running and server.poll() is None and time.time() - t0 < 45:
            if server_ready(self.server['instance'], self.started) or (
                    time.time() - t0 > 10 and _answers(self.server['rcon'][0])):
                break
            time.sleep(1.0)
        if not self.running or server.poll() is not None:
            self.phoenix_state = 'no bots: the server closed'
            return
        try:
            before = set(px.runs(self.phoenix['dir']))
            self.phoenix_proc = p = px.attach(self.phoenix['dir'], server.pid)
        except Exception as ex:
            self.phoenix_state = 'no bots: %s' % ex
            self.log('Private Match: Project Phoenix did not start: %s' % ex)
            return
        self.phoenix_before = before
        self.phoenix_state = 'adding bots'
        self.log('Private Match: %s is adding bots (the first round on a map is slow while they survey it).' % (
            'Project Phoenix' if self.phoenix.get('original') else 'Arizona'))
        code = p.wait()                           # it shows the first 40 seconds, then leaves the bots running
        if not self.running or self.phoenix_proc is not p:      # (another server since)
            return
        if code == 0:
            self.phoenix_state = 'Phoenix bots are running'
        else:
            self.phoenix_state = 'no bots: ' + px.EXIT.get(code, 'Phoenix ended with code %s' % code)
        self.log('Private Match: %s. Its log: %s' % (self.phoenix_state, px.newest_log(self.phoenix['dir'])))

    def admin(self, *words):
        """One command for the server's admin port: (None or why it did not work, the answer)."""
        port, password = self.server['rcon']
        try:
            c = Rcon('127.0.0.1', port, 6.0)
            try:
                c.login(password)
                out = c.cmd(*words)
            finally:
                c.close()
        except (IOError, OSError, MatchError):
            return "the server's admin port did not answer", []
        return (None if out and out[0] == 'OK' else 'the server said %s' % (out[0] if out else 'nothing')), out[1:]

    def switch(self, level, mode, wait=45.0, home=None):
        """Changes the running server to another map (about 4 seconds), or starts the one that has it. None, or why it did not work."""
        if home:
            own = bool(map_info(level, ())['bots'])
            if home['dir'] != self.server['dir'] or own != self.bots:
                return self._move(home, level, mode, own)
        if self.crossed or lobby.half(level) != lobby.half(self.level):       # from the normal maps to Vietnam or back
            why = serverid.set_half(self.server_pid, lobby.half(level), level)
            if why:
                self.log('Private Match: the running server could not take that map (%s), so it is started again.' % why)
                return self._move(self.server, level, mode, bool(map_info(level, ())['bots']))
            self.crossed = True
        size = len(_server_log(self.server['instance'], self.started))
        for words in (('admin.setPlaylist', mode), ('mapList.clear',), ('mapList.append', 'Levels/' + level.upper(), '1'),
                      ('mapList.nextLevelIndex', '0'), ('admin.runNextLevel',)):
            why, _out = self.admin(*words)
            if why:
                if words[0] == 'mapList.append':              # never leave the server without a next map
                    self.admin('admin.setPlaylist', self.mode)
                    self.admin('mapList.append', 'Levels/' + self.level.upper(), '1')
                return '%s (%s)' % (why, words[0])
        done = ("level 'levels/%s' started ----" % level.lower()).encode('ascii')
        end = time.time() + wait
        while time.time() < end and self.running:
            if done in _server_log(self.server['instance'], self.started)[size:].lower():
                self.level, self.mode = level, mode
                if self.guard:                                # which side the map's own bots are on, if it has any
                    m = map_info(level, ())
                    self.guard.bot_team = str(m['bot_team']) if m['bots'] else '0'
                return None
            time.sleep(0.25)
        return 'it did not load in time'

    def game_closed(self):
        """True when the game was started and is gone (it may start itself again, so its name counts too)."""
        if len(self.procs) < 3 or time.time() - self.started < 25 or self.procs[2].poll() is None:
            return False
        return GAME_EXE.lower() not in _programs()

    def _dirs(self):
        """The server folders of this match (Every map has more than one)."""
        out = [self.server['dir']]
        for e in self.entries or ():
            home = getattr(e, 'home', None)
            if home and home['dir'] not in out:
                out.append(home['dir'])
        return out

    def player_runs(self):
        """How the player got to crates and flags in this match: Arizona writes it to <map>.runs."""
        out = []
        for d in self._dirs():
            d = os.path.join(d, 'PhoenixNavcache')
            for name in sorted(os.listdir(d)) if os.path.isdir(d) else ():
                p = os.path.join(d, name)
                if name.endswith('.runs') and os.path.getmtime(p) >= self.started:
                    with open(p, 'rb') as fh:
                        out.append('map %s\n%s' % (name[:-5], fh.read()[-40000:].decode('utf-8', 'replace')))
        return '\n'.join(out)

    def logs(self):
        """The server's and the bots' logs of this match, for a report."""
        out = [('This PC', '%s processor cores, %s' % (os.cpu_count() if hasattr(os, 'cpu_count') else '?',
                                                       os.environ.get('PROCESSOR_IDENTIFIER', '?'))),
               ('Server log (end)', _server_log(self.server['instance'], self.started)[-60000:].decode('utf-8', 'replace'))]
        if self.phoenix and self.phoenix_before is not None:
            new = [r for r in px.runs(self.phoenix['dir']) if r not in self.phoenix_before]
            if new:
                out.insert(0, ('What the bots did', '\n'.join(px.report(self.phoenix['dir'], new[-1]))))
                text = px._run_text(self.phoenix['dir'], new[-1])
                key = re.search(r'nav: (?:building grid|loaded cached grid) (\S+)', text)
                learn = os.path.join(self.server['dir'], 'PhoenixNavcache', (key.group(1) if key else '-') + '.learn')
                if os.path.isfile(learn) and os.path.getsize(learn) < 1 << 20:
                    with open(learn, 'rb') as fh:
                        out.append(('What they learned: %s.learn' % key.group(1), fh.read().decode('utf-8', 'replace')))
                runs = self.player_runs()
                if runs:
                    out.append(('How the player got there', runs))
                out.append(('Bot log (start)', text[:15000]))
                out.append(('Bot log (end)', text[15000:][-45000:]))
        return out

    def learning(self):
        """phoenix.progress of this match's own run."""
        if self.phoenix_before is None:
            return 'start', None
        new = [r for r in px.runs(self.phoenix['dir']) if r not in self.phoenix_before]
        return px.progress(self.phoenix['dir'], new[-1]) if new else ('start', None)

    def bot_report(self):
        """phoenix.report of this match's own run."""
        if self.phoenix_before is None:
            return []
        new = [r for r in px.runs(self.phoenix['dir']) if r not in self.phoenix_before]
        return px.report(self.phoenix['dir'], new[-1]) if new else []

    def score(self):
        """AZ vs PHX in one line, or ''."""
        new = [r for r in px.runs(self.phoenix['dir']) if r not in self.phoenix_before] if self.phoenix_before is not None else []
        s = px.score(px._run_text(self.phoenix['dir'], new[-1])) if new else []
        return '%s, %s' % (s[0].replace(' flags taken', ' flags'), s[2]) if s else ''

    def sync_tags(self):
        """Your dog tags into the game's own Dog Tags page: the emulator hands the game what its file for the player holds."""
        if not self.account or not self.phoenix:
            return
        try:
            rows = px.dog_tags(self.phoenix['dir'])
            if rows and rows != self.tags:
                px.write_game_tags(rows, os.path.join(os.path.dirname(self.mase_exe), 'database', self.account[0],
                                                      self.account[0] + '.dog'))
                self.tags = rows
        except (IOError, OSError, ValueError) as ex:
            self.log('Private Match: the dog tags did not reach the game: %s' % ex)
            self.tags = rows

    def alive(self):
        return [p for p in self.procs if p.poll() is None]

    def stop(self):
        self.running = False
        if self.lobby:
            self.lobby.stop()
        if self.guard:
            self.guard.stop()
        if self.picker:
            self.picker.stop()
        for p in self.procs + ([self.phoenix_proc] if self.phoenix_proc else []):
            if p.poll() is None:
                try:
                    p.terminate()
                except Exception:
                    pass
        for p in self.procs:
            try:
                p.wait(10)
            except Exception:
                pass
        for s in self.used:
            restore_all(os.path.dirname(self.game_exe), s['dir'], s['instance'], self.mase_exe)
        self.running = False
        self.log('Private Match: stopped; the game folder has its own files back (Project Rome).')


def restore_all(game_dir, server_dir=None, instance=None, mase_exe=None):
    if _unmarked_hook(game_dir):
        for n in HOOK_FILES:
            if not os.path.isfile(os.path.join(game_dir, n + BACKUP)):
                open(os.path.join(game_dir, n + ADDED), 'w').close()
    out = restore_hook(game_dir)
    try:
        autologin.restore()
    except (autologin.LoginError, IOError, OSError, ValueError):
        pass                                                 # it stays in the note, for the next time
    if server_dir:
        restore_hook(server_dir)
    if instance:
        restore_files(instance, mase_exe)
    return out
