# -*- coding: utf-8 -*-
"""Check a Map: does a map load the files of everything that stands on it?

A level only loads the archives its entry in package.mft names. A campaign mission gets levels/sp_common, a multiplayer map
gets levels/mp_common. On top of that a map leaves files of the shared archives out to save memory: its own archives have an
empty entry of the type *deleted* for each. An object without its files has nothing to show, and the game may close while
loading (the server does: a helicopter on Harvest Day, which leaves 65 of its files out, stops it).
This lists the placed objects of a level, looks each one up in the archives the map loads, and says where the missing ones
are. The objects can also be checked against the archives of another map: "Snowblind's things on a multiplayer map".
It only reads. It does not look inside the objects or at the shaders, so "nothing missing" is not a promise."""
import collections
import os
import re
import threading

from . import dbx, fbrb, napimaps

PARTS = ('level-00.fbrb', 'terrain-00.fbrb', 'ingame-00.fbrb', 'loader-00.fbrb')
GUID_END = re.compile(r'/[0-9A-Fa-f]{8}-[0-9A-Fa-f-]{27}$')
PLACES = {'package': 'Package', 'game': 'Dist/win32'}


class CheckError(Exception):
    pass


def _lists(root):
    """{level: [archives it loads, first one wins]} from the game's package.mft."""
    with open(os.path.join(root, *napimaps.MFT.split('/')), 'rb') as fh:
        text = fh.read().decode('latin-1')
    out = {}
    for key, lines in napimaps.blocks(text):
        level = napimaps.level_of(key)
        if not level or key.lower().rsplit('/', 1)[-1] not in PARTS:
            continue
        for x in lines:
            m = re.match(r'BundleTarget (package|game):(\S+)', x.strip(), re.I)
            if m:
                rel = '%s/%s' % (PLACES[m.group(1).lower()], m.group(2))
                if rel not in out.setdefault(level.lower(), []):
                    out[level.lower()].append(rel)
    return out


class Checker(object):
    def __init__(self, index):
        self.index, self.root = index, index.root
        self.lists = _lists(self.root)
        self.real = dict((rel.lower(), rel) for rel in index.archives)
        self._names = {}

    def levels(self):
        """The levels that have a file with objects, by name."""
        out = []
        for level, rels in self.lists.items():
            if any(self._find(rel, 'levels/%s.dbx' % level) for rel in rels if '/%s/' % level in rel.lower()):
                out.append(level)
        return sorted(out)

    def _files(self, rel):
        """({file: its name as written}, files this archive leaves out)"""
        rel = self.real.get(rel.lower())
        if rel is None:
            return {}, ()
        if rel not in self._names:
            have = dict((n.lower(), n) for n, t, _s in self.index.archives[rel] if t != '*deleted*')
            self._names[rel] = have, set(n.lower() for n, t, _s in self.index.archives[rel] if t == '*deleted*') - set(have)
        return self._names[rel]

    def _find(self, rel, name):
        return self._files(rel)[0].get(name)

    def _state(self, loads, name):
        """'found', 'out' (a shared archive has it, the map leaves it out) or 'missing'."""
        out = False
        for rel in loads:                                      # the first one that knows the file wins
            have, left = self._files(rel)
            if name in have:
                return 'out' if out else 'found'
            out = out or name in left
        return 'missing'

    def objects(self, level):
        """({object: times placed}, [numbers used by more than one object])"""
        level = level.lower()
        for rel in self.lists.get(level, ()):
            name = self._find(rel, 'levels/%s.dbx' % level)
            if name:
                arc = fbrb.Archive(os.path.join(self.root, *self.real[rel.lower()].split('/')))
                xml = dbx.to_xml(arc.read(arc.find(name)))
                break
        else:
            raise CheckError('The game has no level file for %s.' % level)
        put, numbers = collections.Counter(), collections.Counter()
        for m in re.finditer(r'<instance guid="[^"]+" type="[^"]*\bReferenceObjectData"[^>]*>(.*?)\n\t</instance>', xml, re.S):
            body = m.group(1)
            r = re.search(r'ref="([^"]+)" name="ReferencedObject"', body)
            if r and r.group(1) != 'null':
                put[GUID_END.sub('', r.group(1)).lower()] += 1
            n = re.search(r'<field name="Enumeration">(\d+)<', body)
            if n and n.group(1) != '0':
                numbers[int(n.group(1))] += 1
        return put, sorted(n for n, c in numbers.items() if c > 1)

    def loads(self, level):
        """The archives a level loads that are there."""
        return [self.real[rel.lower()] for rel in self.lists.get(level.lower(), ()) if rel.lower() in self.real]

    def gone(self, level):
        """Shared folders the level's list names that this game does not have at all, like levels/napi_common."""
        want = set(re.sub(r'^(package|dist/win32)/', '', rel.lower()).rsplit('/', 1)[0] for rel in self.lists.get(level.lower(), ()))
        have = set(re.sub(r'^(package|dist/win32)/', '', rel).rsplit('/', 1)[0] for rel in self.real)
        return sorted(w for w in want - have if w not in ('mods', 'levels/' + level.lower()))

    def check(self, level, on=None):
        """Every kind of object: {'level', 'on', 'loads', 'found': [(object, times)], 'out': [(object, times)] that the map
        leaves out, 'missing': [(object, times, archives that have
        it)], 'twice': [numbers]}. The level's own archives do not count when it is checked against another map."""
        on = on or level
        if on.lower() not in self.lists:
            raise CheckError('The game has no list of archives for %s.' % on)
        put, twice = self.objects(level)
        loads = self.loads(on)
        out = dict(level=level, on=on, loads=loads, found=[], out=[], missing=[], twice=twice, gone=self.gone(on))
        for name, n in sorted(put.items()):
            f = name + '.dbx'
            state = self._state(loads, f)
            if state != 'missing':
                out[state].append((name, n))
            else:
                out['missing'].append((name, n, sorted(rel for rel in self.index.archives if rel.startswith(('Package/', 'Dist/'))
                                                       and self._find(rel, f))))
        return out


def summary(r):
    a, b = sum(x[1] for x in r['found']), sum(x[1] for x in r['missing'] + r['out'])
    if not r['missing'] and not r['out']:
        return 'Every object has its files: %d kinds, placed %d times.' % (len(r['found']), a)
    s = []
    if r['out']:
        s.append('%d are switched off on this map' % len(r['out']))
    if r['missing']:
        s.append('%d have no files here' % len(r['missing']))
    return 'Of %d kinds of objects, %s. Together they are placed %d times.' % (
        len(r['missing']) + len(r['found']) + len(r['out']), ' and '.join(s), b)


def extra(r):
    """What else there is to say, or ''."""
    o = []
    if r['gone']:
        o.append('This map also wants %s, which this game does not have.' % ', '.join(r['gone']))
    if r['twice']:
        o.append('%d object numbers are used more than once.' % len(r['twice']))
    return ' '.join(o)


def short(rels):
    """Where to get an object, in few words: levels/sp_common, levels/mp_005 and 3 more."""
    seen = []
    for rel in rels:
        x = re.sub(r'^(Package|Dist/win32)/', '', rel).rsplit('/', 1)[0]
        if x not in seen:
            seen.append(x)
    seen.sort(key=lambda x: (not x.endswith('_common'), x))
    return 'nowhere in this game' if not seen else ', '.join(seen[:2]) + (' and %d more' % (len(seen) - 2) if len(seen) > 2 else '')


def text(r):
    o = ['Objects of %s%s' % (r['level'], '' if r['on'].lower() == r['level'].lower() else ', on the archives of ' + r['on']), '',
         (summary(r) + ' ' + extra(r)).strip(), '', 'It loads: ' + ', '.join(r['loads']), '']
    if r['out']:
        o += ['SWITCHED OFF HERE (a shared archive has the files, but the map leaves them out: an empty entry of the type *deleted* '
              'in its own archive)'] + ['%6d  %s' % (n, k) for k, n in r['out']] + ['']
    if r['missing']:
        o += ['NO FILES HERE (times placed, object, where the game has it)'] + [
            '%6d  %s   [%s]' % (n, k, short(w)) for k, n, w in r['missing']] + ['']
    if r['twice']:
        o += ['Object numbers (Enumeration) used more than once: ' + ', '.join(map(str, r['twice'][:40])), '']
    o += ['HAS ITS FILES'] + ['%6d  %s' % (n, k) for k, n in r['found']]
    return '\r\n'.join(o) + '\r\n'


class CheckWindow(object):
    def __init__(self, parent, index, save=None):
        try:
            import tkinter as tk
            from tkinter import ttk
        except ImportError:
            import Tkinter as tk
            import ttk
        self.index, self.save, self.result, self.checker, self.busy = index, save, None, None, False
        d = self.d = tk.Toplevel(parent)
        d.title('Check a Map')
        d.geometry('900x560')
        d.transient(parent)
        f = ttk.Frame(d, padding=10)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='A map loads only some of the archives, and leaves out files it does not need. This shows objects that '
                          'stand on a map without their files. To move things from one map to another, pick the other map too. Nothing is changed.',
                  wraplength=860, justify='left').pack(anchor='w')
        row = ttk.Frame(f)
        row.pack(fill='x', pady=8)
        ttk.Label(row, text='Objects of:').pack(side='left')
        self.a, self.b = tk.StringVar(), tk.StringVar()
        self.box_a = ttk.Combobox(row, textvariable=self.a, state='readonly', width=24)
        self.box_a.pack(side='left', padx=(4, 12))
        ttk.Label(row, text='on the archives of:').pack(side='left')
        self.box_b = ttk.Combobox(row, textvariable=self.b, state='readonly', width=24)
        self.box_b.pack(side='left', padx=4)
        self.box_a.bind('<<ComboboxSelected>>', lambda e: self.b.set(self.a.get()))
        self.go = ttk.Button(row, text='Check', command=self.start, state='disabled')
        self.go.pack(side='left', padx=8)
        self.btn_save = ttk.Button(row, text='Save List...', command=self.save_list, state='disabled')
        self.btn_save.pack(side='right')
        self.say = tk.StringVar(value='Reading the list of maps...')
        ttk.Label(f, textvariable=self.say, wraplength=860, justify='left').pack(anchor='w', pady=(0, 6))
        t = ttk.Frame(f)
        t.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(t, columns=('n', 'where'), height=12)
        for c, w, s in (('#0', 'Object', 470), ('n', 'Placed', 60), ('where', 'Files are in', 300)):
            self.tree.heading(c, text=w, anchor='w')
            self.tree.column(c, width=s, anchor='w', stretch=c != 'n')
        sb = ttk.Scrollbar(t, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        self._work(self._begin, self._ready)

    def _work(self, job, done):
        """job() in a thread, done(result, error) in the window."""
        got = []

        def run():
            try:
                got.append((job(), None))
            except Exception as ex:
                got.append((None, ex))

        def look():
            if not self.d.winfo_exists():
                return
            if got:
                done(*got[0])
            else:
                self.d.after(80, look)
        th = threading.Thread(target=run)
        th.daemon = True
        th.start()
        self.d.after(80, look)

    def _begin(self):
        c = Checker(self.index)
        return c, c.levels()

    def _ready(self, got, ex):
        if ex:
            self.say.set('The list of maps could not be read: %s' % ex)
            return
        self.checker, names = got
        self.box_a.configure(values=names)
        self.box_b.configure(values=names)
        self.say.set('Pick a map.' if names else 'No maps found in this game.')
        if names:
            self.a.set(names[0])
            self.b.set(names[0])
            self.go.configure(state='normal')

    def start(self):
        if self.busy or not self.checker:
            return
        self.busy, a, b = True, self.a.get(), self.b.get()
        self.go.configure(state='disabled')
        self.btn_save.configure(state='disabled')
        self.tree.delete(*self.tree.get_children())
        self.say.set('Reading %s. A big map takes a few seconds...' % a)
        self._work(lambda: self.checker.check(a, b), self._show)

    def _show(self, r, ex):
        self.busy, self.result = False, r
        self.go.configure(state='normal')
        if ex:
            self.say.set(str(ex))
            return
        self.say.set((summary(r) + ' ' + extra(r)).strip())
        self.btn_save.configure(state='normal')
        for title, rows in (('Switched off on this map (%d)' % len(r['out']), [(k, n, 'shared, but left out here') for k, n in r['out']]),
                            ('No files here (%d)' % len(r['missing']), [(k, n, short(w)) for k, n, w in r['missing']]),
                            ('Has its files (%d)' % len(r['found']), [(k, n, '') for k, n in r['found']])):
            if rows:
                top = self.tree.insert('', 'end', text=title, open=not title.startswith('Has'))
                for k, n, w in rows:
                    self.tree.insert(top, 'end', text=k, values=(n, w))

    def save_list(self):
        if self.result and self.save:
            on = self.result['on'].lower()
            name = self.result['level'] + ('' if on == self.result['level'].lower() else '_on_' + on)
            self.save('objects_%s.txt' % name, text(self.result), self.d)
