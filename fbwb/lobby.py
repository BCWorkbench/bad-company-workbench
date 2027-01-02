"""Every map in the game's own server browser, with one server running.

The game gets its server list from the emulator over a plain connection (port 18395). Workbench sits in between: the one
real server is shown once for every map and mode. When the player joins an entry, the join waits a few seconds while the
server changes to that map (through its admin port), then goes on as usual. The server is also told which number the game
knows the match by (serverid.py). Nothing in the emulator or the game changes.

The emulator listens on all addresses of the PC, Workbench only on 127.0.0.1, which is the one the game uses. Windows
gives such a connection to the more exact address; the emulator is reached on 127.0.0.2.
"""
import re
import socket
import struct
import threading
import time

PORT = 18395
FIRST = 1001                                  # our entries' numbers; the emulator counts its servers from 1
MODES = {'CONQUEST': 'Conquest', 'RUSH': 'Rush', 'SQDM': 'Squad Deathmatch', 'SQRUSH': 'Squad Rush'}


def pack(kind, flags, pairs):
    body = ''.join('%s=%s\n' % p for p in pairs).encode('latin-1') + b'\0'
    return kind.encode('latin-1') + struct.pack('>II', flags, 12 + len(body)) + body


def split(buf):
    """([(kind, flags, [(key, value), ...], raw bytes), ...], the rest of the buffer)."""
    out = []
    while len(buf) >= 12:
        flags, size = struct.unpack('>II', buf[4:12])
        if not 12 <= size <= 1 << 20:
            raise ValueError('not a theater packet')
        if len(buf) < size:
            break
        raw, buf = buf[:size], buf[size:]
        text = raw[12:].rstrip(b'\0').decode('latin-1')
        out.append((raw[:4].decode('latin-1'), flags, [tuple(l.split('=', 1)) for l in text.split('\n') if '=' in l], raw))
    return out, buf


def _set(pairs, **new):
    new = dict((k.replace('__', '-'), v) for k, v in new.items())
    return [(k, new.get(k, v)) for k, v in pairs]


SLOTS = {'SQDM': 16, 'SQRUSH': 8}


def proper(level):
    """The level's name as the server writes it."""
    m = re.match(r'(?i)^BC1_(.+?)(_(?:CQ|GR|SR|SDM))?$', level)
    return 'BC1_' + m.group(1).title() + (m.group(2) or '').upper() if m else level.upper()


def shown(level):
    """The name the server list has for a level: without the letters for the mode."""
    name = proper(level)
    return re.sub('R$', '', name) if re.match(r'^NAM_MP_\d+R$', name) else re.sub('_?(CQ|GR|SR|SDM)$', '', name)


class Entry(object):
    def __init__(self, level, mode, name, slots=32, home=None, side=0):
        """home: the server folder (privmatch's description of it) that has this map, when there are several.
        side: the team you are put on when you pick it: 1 attacks in Rush, 2 defends; 0 leaves it to the server."""
        self.level, self.mode, self.name, self.home, self.side = level, mode, name, home, side
        self.slots = min(slots, SLOTS.get(mode, slots))


def lines(m, home=None):
    """The lines a map gets in the game's list: two in Rush, one for each side. (Not where the map's own bots have one of them.)"""
    name = '%s - %s' % (m['name'], MODES[m['mode']])
    if m['mode'] in ('RUSH', 'SQRUSH') and not m.get('bots'):
        return [Entry(m['level'], m['mode'], '%s (%s)' % (name, word), home=home, side=side) for side, word in ((1, 'attack'), (2, 'defend'))]
    return [Entry(m['level'], m['mode'], name, home=home)]


def with_side(entries, side):
    """The side chosen in Workbench goes for every Rush map, so each needs one line; 3 leaves the choice to the game's list."""
    if not entries or side == 3:
        return entries
    return [Entry(e.level, e.mode, e.name[:e.name.rindex(' (')], home=e.home, side=side) if e.side else e for e in entries if e.side != 2]


def short(name):
    """The name without the mode, which has its own column: "Oasis - Rush (attack)" is "Oasis (attack)"."""
    return re.sub(' - (%s)(?= \\(|$)' % '|'.join(re.escape(x) for x in MODES.values()), '', name)


def description(pairs):
    """The server puts each piece of its description in quotes, and the emulator glues them together and cuts them anew every 63 characters. The game
    stops at the first closing quote, so it showed one line and a half. Here every piece gets its own quotes again."""
    text = ''.join(v for k, v in pairs if re.match(r'D-ServerDescription\d+$', k))
    if text.count('"') < 2:
        return pairs
    text, room = text.replace('"', ''), 61
    cells = [text[i:i + room] for i in range(0, len(text), room)]
    out = [(k, v) for k, v in pairs if not k.startswith('D-ServerDescription')]
    at = next(i for i, (k, v) in enumerate(pairs) if k.startswith('D-ServerDescription'))
    return out[:at] + [('D-ServerDescription%d' % i, '"%s"' % c) for i, c in enumerate(cells)] + [('D-ServerDescriptionCount', str(len(cells)))] + out[at:]


def half(level):
    """Which half of the game a level belongs to, by the server's and the game's name for it."""
    return 'VIETNAM' if level.lower().startswith('nam_mp_') else 'BC2'


def games(address, wait=1.0):
    """The match numbers in the emulator's own list."""
    out, buf = [], b''
    c = socket.create_connection(address, wait)
    try:
        c.settimeout(wait)
        c.sendall(pack('CONN', 0x40000000, [('PROT', '2'), ('PROD', 'bfbc2-pc'), ('VERS', '1'), ('PLAT', 'PC'), ('LOCALE', 'en_US'),
                                            ('SDKVERSION', '5.1.2.0.0'), ('TID', '1')]))
        c.sendall(pack('GLST', 0x40000000, [('LID', '257'), ('TYPE', 'G'), ('COUNT', '2000'), ('TID', '2')]))
        want = None
        while want is None or len(out) < want:
            data = c.recv(65536)
            if not data:
                break
            packets, buf = split(buf + data)
            for kind, _f, pairs, _r in packets:
                d = dict(pairs)
                if kind == 'GLST' and 'NUM-GAMES' in d:
                    want = int(d['NUM-GAMES'])
                elif kind == 'GDAT' and 'GID' in d:
                    out.append(d['GID'])
    except (OSError, ValueError):
        pass
    finally:
        c.close()
    return out


class Lobby(object):
    def __init__(self, entries, switch, current, log, port=PORT, upstream=None, number=None, picked=None):
        """entries: [Entry]. switch(entry) changes the server's map and returns None, or why it did not work.
        current(): the level the server is on, lower case.
        number(n): makes the server use this match number for the join (see serverid.py); None, or why it did not work."""
        self.number = number or (lambda n: None)
        self.picked = picked or (lambda e: None)              # told which entry somebody joins, before the map changes
        self.entries, self.switch, self.current, self.log = entries, switch, current, log
        self.bots = 0                                         # how many play in a match, for the list
        self.port, self.upstream = port, upstream or ('127.0.0.2', port)
        self.sock, self.closed = None, False
        self.busy = threading.Lock()                          # one map change at a time
        self.real = None                                      # the emulator's number for the server, once that was started anew
        self.seen = set()
        self.listed = False                                   # the game has asked for its server list

    def start(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(('127.0.0.1', self.port))
        s.listen(5)
        self.sock = s
        t = threading.Thread(target=self._accept)
        t.daemon = True
        t.start()

    def wait_for_server(self, seconds=15.0):
        """After the server was started anew: its number in the emulator, or None."""
        end = time.time() + seconds
        while time.time() < end and not self.closed:
            try:
                got = games(self.upstream)
            except OSError:
                got = []
            if got:
                self.real = got[-1]
                return self.real
            time.sleep(0.2)
        return None

    def stop(self):
        self.closed = True
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass

    def _accept(self):
        while not self.closed:
            try:
                c, _a = self.sock.accept()
            except OSError:
                return
            t = threading.Thread(target=self._serve, args=(c,))
            t.daemon = True
            t.start()

    def _serve(self, game):
        try:
            up = socket.create_connection(self.upstream, 10, ('127.0.0.1', 0))
            up.settimeout(None)
        except OSError as ex:
            self.log('Server browser: the emulator did not answer (%s).' % ex)
            game.close()
            return
        link = Link(self, game, up)
        t = threading.Thread(target=link.answers)
        t.daemon = True
        t.start()
        link.requests()


class Link(object):
    """One connection of the game."""

    def __init__(self, lobby, game, up):
        self.lobby, self.game, self.up = lobby, game, up
        self.real = '1'                                       # the number the emulator gave the real server
        self.shown = None                                     # the entry the game is asking about: (number, Entry)
        self.vietnam = False                                  # the game's Vietnam menu asks: only those maps

    def close(self):
        for s in (self.game, self.up):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            s.close()

    def _pump(self, src, handle, dst):
        buf, plain = b'', False
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                if plain:
                    dst.sendall(data)
                    continue
                buf += data
                try:
                    packets, buf = split(buf)
                except ValueError:                            # something unknown: pass everything on untouched from here
                    plain = True
                    dst.sendall(buf)
                    buf = b''
                    continue
                out = b''
                for kind, flags, pairs, raw in packets:
                    out += handle(kind, flags, pairs, raw)
                if out:
                    dst.sendall(out)
        except OSError:
            pass
        except Exception as ex:
            self.lobby.log('Server browser: %s: %s' % (type(ex).__name__, ex))
        self.close()

    def requests(self):
        self._pump(self.game, self._request, self.up)

    def answers(self):
        self._pump(self.up, self._answer, self.game)

    def _entry(self, gid):
        try:
            i = int(gid) - FIRST
        except (TypeError, ValueError):
            return None
        return self.lobby.entries[i] if 0 <= i < len(self.lobby.entries) else None

    # -------------------------------------------------------------- game -> emulator
    def _request(self, kind, flags, pairs, raw):
        lob, gid = self.lobby, dict(pairs).get('GID')
        if kind == 'GLST':
            f = ' '.join('%s=%s' % p for p in pairs if p[0].startswith(('FILTER', 'FAV', 'COUNT', 'GID')))
            if f not in lob.seen:                             # what the game asks for; helps when a list looks wrong
                lob.seen.add(f)
                lob.log('Server browser: the game asked for the list (%s).' % (f or 'everything'))
            self.vietnam = dict(pairs).get('FILTER-ATTR-U-gameMod', '').strip('"').upper() == 'VIETNAM'
        e = self._entry(gid)
        if gid is not None and kind in ('GDAT', 'EGAM', 'ECNL', 'PENT', 'PLVT'):
            self.shown = (gid, e) if e else None
        if not e:
            return raw
        if kind == 'EGAM':
            t0 = time.time()
            with lob.busy:
                lob.picked(e)
                if lob.current() != e.level.lower():
                    lob.log('Server browser: you picked %s. Changing the map...' % e.name)
                    why = lob.switch(e)
                    lob.log('Server browser: %s' % ('%s is ready after %.1f seconds.' % (e.name, time.time() - t0) if not why
                                                    else 'the map did not change: %s. You join the map that runs.' % why))
                why = lob.number(int(gid))
                lob.log('Server browser: %s' % ('joining %s.' % e.name if not why else
                                                'the server could not be prepared for you: %s. The join will fail.' % why))
                self.real = lob.real or self.real
        return pack(kind, flags, _set(pairs, GID=self.real))

    # -------------------------------------------------------------- emulator -> game
    def _answer(self, kind, flags, pairs, raw):
        if kind == 'GDET':                                    # the text of the loading screen
            fixed = description(pairs)
            if fixed != pairs:
                pairs, raw = fixed, pack(kind, flags, fixed)
        d = dict(pairs)
        if kind == 'GLST' and 'NUM-GAMES' in d:
            self.shown = None
            if d['NUM-GAMES'] == '0':
                return raw
            n = str(len(self._list()) - 1 + int(d['NUM-GAMES']))
            return pack(kind, flags, [(k, n if k in ('NUM-GAMES', 'LOBBY-NUM-GAMES') else v) for k, v in pairs])
        gid = d.get('GID')
        if gid is None:
            return raw
        if kind == 'GDAT' and self.shown is None and 'N' in d and 'F' in d:      # one line of the list (only those have F)
            if self.lobby.entries and (gid == self.real or not hasattr(self, 'listed')):
                self.real, self.listed = gid, True
                return b''.join(pack(kind, flags, self._as(pairs, str(FIRST + i), e)) for i, e in self._list())
            return raw
        if self.shown and gid == self.real:
            num, e = self.shown
            return pack(kind, flags, self._as(pairs, num, e))
        return raw

    def _list(self):
        """[(index, entry)] for this menu of the game, A to Z (MrMagoo's screenshot: the game keeps our order)."""
        self.lobby.listed = True
        every = sorted(enumerate(self.lobby.entries), key=lambda t: t[1].name.lower())
        return [t for t in every if not self.vietnam or half(t[1].level) == 'VIETNAM'] or every

    def _as(self, pairs, num, e):
        """The real server's data, dressed as this entry."""
        here = self.lobby.current() == e.level.lower()
        out = []
        for k, v in pairs:
            if k == 'GID':
                v = num
            elif k == 'N':
                v = ('"%s"' if v.startswith('"') else '%s') % short(e.name)
            elif k == 'B-U-level':
                v = re.sub(r'[^/"]+("?)$', lambda m: shown(e.level) + m.group(1), v) if '/' in v else 'Levels/' + shown(e.level)
            elif k == 'B-U-gameMod':                          # the game loads this half of itself for the join
                v = ('"%s"' if v.startswith('"') else '%s') % half(e.level)
            elif k == 'B-U-gamemode':
                v = ('"%s"' if v.startswith('"') else '%s') % e.mode
            elif k == 'MP' and not here:
                v = str(e.slots)
            elif k in ('AP', 'JP') and not here:              # the players of a match that is not running: its bots
                v = str(min(self.lobby.bots, e.slots - 2)) if k == 'AP' and self.lobby.bots else '0'
            out.append((k, v))
        return out
