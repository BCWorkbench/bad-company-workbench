"""Test scripts for Private Match, in the format of DICE's own debug scripts.

DICE tested Bad Company 2 with text files that load a level, wait, restart it and go on (Scripts/Debug in the server's
dist/linux/config.zz). The released programs no longer have the player for them, so Workbench plays them itself:

    server.loadLevel Levels/MP_001     starts a match on that map (server, bots and game)
    sleep 60                           lets it run for 60 seconds; stops the step if the game or the server closes
    server.restartLevel                restarts the map   } through the server's admin port; left out, with a note,
    server.endRound 1                  team 1 wins        } if it does not answer
    client.exitGame                    ends the match
    main.playCommands <this script>    plays the script again, until Stop

Our own lines:

    bots 8                             bots per team from here on (0: none)
    bots.only 1                        from here on only the server and the bots, without the game (0: with it)
    bots.tune AimError 0.5             one setting of the Bot Tuner, for the matches after it
    bots.learn Levels/MP_005           the bots learn the map, without a match ("all": every map in the list)

Single-player commands cannot work: the released game has no way in for them.
"""
import re
import zipfile

from . import phoenix

EXAMPLE = '''# Test my mod: two maps, one minute each. Lines with # are notes.
bots 8
server.loadLevel Levels/MP_001
sleep 60
server.loadLevel Levels/MP_006CQ
sleep 60
client.exitGame
'''
NIGHT = '''# Bots play against each other, 15 minutes a map, round and round until you press Stop. The game does not start.
# They learn where they get stuck and where they win; with "After each match, send its logs" ticked (Advanced), every
# map's log goes to your private archive as soon as it ends.
bots.only 1
bots 12
''' + ''.join('server.loadLevel Levels/%s\nsleep 900\n' % m for m in (
    'MP_001', 'MP_003', 'MP_005', 'MP_006CQ', 'MP_007', 'MP_008CQ', 'MP_009CQ', 'MP_012CQ', 'MP_SP_005CQ', 'BC1_Oasis_CQ',
    'BC1_Harvest_Day_CQ')) + '''main.playCommands
'''
COMPARE = '''# The same map with sloppy and with sharp bots, 5 minutes each. Compare the two reports below.
bots.tune AimError 2
server.loadLevel Levels/MP_001
sleep 300
bots.tune AimError 0.5
server.loadLevel Levels/MP_001
sleep 300
client.exitGame
'''
LEARN_ALL = '''# The bots learn every map they do not know yet. Leave the PC alone; this can take hours.
# Press Stop whenever you like: maps that are done stay done.
bots.learn all
'''
SINGLE = ('client.startsingleplayer', 'client.restartfromlastcheckpoint')
IGNORED = ('vars.set', 'client.joinmultiplayer')
LONGEST = 24 * 3600


class ScriptError(Exception):
    pass


def level_name(text):
    return re.sub(r'(?i)^levels[/\\]', '', text.strip().strip('"'))


def parse(text):
    """([(line number, command, value), ...], [notes about lines that were left out]). Raises ScriptError."""
    steps, notes, single = [], [], 0
    for n, line in enumerate(text.replace('\r', '').split('\n'), 1):
        line = re.sub(r'\s*(#|//).*$', '', line).strip()
        if not line:
            continue
        word = line.split()
        cmd, arg = word[0].lower(), ' '.join(word[1:])
        if cmd in SINGLE or (cmd == 'server.loadlevel' and re.match(r'(?i)sp_', level_name(arg))):
            single += 1
        elif cmd in IGNORED:
            notes.append('Line %d left out: %s does nothing here.' % (n, word[0]))
        elif cmd in ('server.loadlevel', 'bots.learn'):
            if not re.match(r'^\w+$', level_name(arg)):
                raise ScriptError('Line %d: %s needs one map, like Levels/MP_001.' % (n, word[0]))
            steps.append((n, 'load' if cmd == 'server.loadlevel' else 'learn', level_name(arg)))
        elif cmd in ('sleep', 'bots', 'server.endround'):
            if not re.match(r'^\d+$', arg):
                raise ScriptError('Line %d: %s needs a whole number.' % (n, word[0]))
            v = int(arg)
            if cmd == 'sleep' and not 0 < v <= LONGEST:
                raise ScriptError('Line %d: sleep takes 1 to %d seconds.' % (n, LONGEST))
            if cmd == 'bots' and v > 15:
                raise ScriptError('Line %d: at most 15 bots per team.' % n)
            steps.append((n, {'server.endround': 'endround'}.get(cmd, cmd), v))
        elif cmd == 'bots.only':
            if arg not in ('0', '1'):
                raise ScriptError('Line %d: bots.only takes 1 or 0.' % n)
            steps.append((n, 'only', arg == '1'))
        elif cmd == 'bots.tune':
            try:
                steps.append((n, 'tune', phoenix.tuned(*(word[1:] if len(word) == 3 else ['', '']))))
            except phoenix.PhoenixError as ex:
                raise ScriptError('Line %d: %s' % (n, ex if len(word) == 3 else 'bots.tune needs a setting and a value.'))
        elif cmd == 'server.restartlevel':
            steps.append((n, 'restart', None))
        elif cmd == 'client.exitgame':
            steps.append((n, 'exit', None))
        elif cmd == 'main.playcommands':
            steps.append((n, 'again', None))
            break                                             # nothing after it is ever reached
        else:
            raise ScriptError('Line %d: Workbench does not know "%s".' % (n, word[0]))
    if single:
        raise ScriptError('This is a single-player script. The released game has no way in for those commands; only the '
                          'multiplayer ones work.')
    if not any(c in ('load', 'learn') for _n, c, _v in steps):
        raise ScriptError('The script loads no map. Start with a line like: server.loadLevel Levels/MP_001')
    if any(c == 'again' for _n, c, _v in steps) and not any(c in ('sleep', 'learn') for _n, c, _v in steps):
        raise ScriptError('A script that repeats needs a sleep line.')
    return steps, notes


def seconds(steps):
    """How long the sleep lines take together."""
    return sum(v for _n, c, v in steps if c == 'sleep')


def dice_scripts(config_zz):
    """{name: text} of DICE's debug scripts in the server's config.zz that load multiplayer maps."""
    out = {}
    try:
        with zipfile.ZipFile(config_zz) as z:
            for i in z.infolist():
                m = re.search(r'(?i)scripts/debug/([^/]+)$', i.filename.replace('\\', '/'))
                if not m or i.file_size > 1 << 20:
                    continue
                text = z.read(i).decode('latin-1').replace('\r', '')
                try:
                    parse(text)
                except ScriptError:
                    continue
                out[m.group(1)] = text
    except (IOError, OSError, zipfile.BadZipfile, RuntimeError):
        pass
    return out


class Runner(object):
    """Plays a script. It is asked every second (tick) and drives the Private Match window through `do`:
    do.load(level) / do.learn(level) -> None or why not; do.state() -> 'starting', 'learning', 'running', 'stopped' or
    'failed: why'; do.admin(command, words) -> None or why not; do.exit(); do.bots(n); do.only(on): no game; do.tune(key, value); do.notes() -> lines about the bots; do.maps() -> levels to learn."""

    def __init__(self, steps, do, say):
        self.steps, self.do, self.say = [s for s in steps], do, say
        self.i, self.until, self.level, self.wait = 0, None, None, None
        self.results, self.bad = [], False                   # [(level, 'OK' or what went wrong)]
        self.done, self.rounds = False, 1

    def _result(self, what):
        if self.level is not None:
            self.results.append((self.level, what))
            self.say('%s: %s' % (self.level, what))
            for line in self.do.notes():
                self.say('    ' + line)
            self.level = None

    def _fail(self, why):
        self._result(why)
        self.do.exit()
        self.wait, self.until = None, None
        # on to the next map: the lines in between belong to the one that failed
        while self.i < len(self.steps) and self.steps[self.i][1] not in ('load', 'learn', 'again', 'bots', 'only', 'tune'):
            self.i += 1

    def finish(self, why=None):
        if self.done:
            return
        self.done = True
        self._result(why or 'OK')
        self.do.exit()

    def tick(self, now):
        if self.done:
            return
        if self.wait:                                         # a map is loading or being learned
            kind, since = self.wait
            st = self.do.state()
            if st.startswith('failed'):
                self._fail(st[8:])
            elif kind == 'load' and st == 'running':
                self.wait = None
            elif kind == 'learn' and st == 'stopped':
                self._result('learned')
                self.wait = None
            elif now - since > (1500 if st == 'learning' or kind == 'learn' else 240):
                self._fail('gave up waiting (%s)' % st)
            return
        if self.level is not None:
            st = self.do.state()
            if st != 'running':
                self._fail(st[8:] if st.startswith('failed') else 'the match ended by itself')
                return
        if self.until is not None:
            if now < self.until:
                return
            self.until = None
        if self.i >= len(self.steps):
            self.finish()
            return
        _n, cmd, v = self.steps[self.i]
        self.i += 1
        if cmd == 'sleep':
            self.until = now + v
        elif cmd == 'bots':
            self.do.bots(v)
        elif cmd == 'only':
            self.do.only(v)
        elif cmd == 'tune':
            self.do.tune(*v)
            self.say('Bots: %s = %s' % v)
        elif cmd in ('load', 'learn'):
            self._result('OK')
            self.do.exit()
            if cmd == 'learn' and v.lower() == 'all':
                self.steps[self.i:self.i] = [(_n, 'learn', m) for m in self.do.maps()]
                return
            self.level = v
            self.say('%s: %s...' % (v, 'starting' if cmd == 'load' else 'learning'))
            why = self.do.load(v) if cmd == 'load' else self.do.learn(v)
            if why:
                self._fail(why)
            else:
                self.wait = (cmd, now)
        elif cmd in ('restart', 'endround'):
            if self.level is None:
                return
            why = self.do.admin(*(('admin.restartMap',) if cmd == 'restart' else ('admin.endRound', str(v))))
            self.say('%s: %s%s' % (self.level, 'map restarted' if cmd == 'restart' else 'round ended, team %d wins' % v, '')
                     if not why else '%s: %s left out (%s)' % (self.level, 'restart' if cmd == 'restart' else 'end of round', why))
        elif cmd == 'exit':
            self._result('OK')
            self.do.exit()
        elif cmd == 'again':
            self.i, self.rounds = 0, self.rounds + 1
            self.say('Round %d.' % self.rounds)

    def summary(self):
        good = [l for l, r in self.results if r in ('OK', 'learned')]
        out = ['%d of %d fine.' % (len(good), len(self.results))]
        return '\n'.join(out + ['  %-22s %s' % x for x in self.results])
