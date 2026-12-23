"""The Weapons, Vehicles, Assets, Campaign, Multiplayer and Unused tabs of the main window.

Each tab is filled from the open game's index (fast) or a background scan, and clicking a file in any of
them shows it on the right, the same as in Game Files. Works on Python 2.7 and 3.
"""
import json
import os
import re

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:
    import Tkinter as tk
    import ttk
    import tkFileDialog as filedialog
    import tkMessageBox as messagebox

from . import unused, weapons

VEHICLE = re.compile(r'^objects/vehicles/(land|air|sea)/([^/]+)/')
LEVEL = re.compile(r'levels/([^/]+)/')
ASSET_GROUPS = (
    ('Models', ('Mesh', 'MeshSet', 'SkinnedMesh', 'RigidMesh', 'CompositeMesh', 'GrannyModel', 'SootMesh',
                'OccluderMesh', 'WaterMesh')),
    ('Textures', ('Texture', 'ITexture')),
    ('Animations', ('Animation', 'AnimTree', 'AimAnimation', 'DeltaAnimation', 'GrannyAnimation')),
    ('Sounds', ('Wave', 'Sound', 'Sns', 'Music')),
    ('Shaders', ('Shader',)),
    ('Terrain and water', ('Terrain', 'Heightfield', 'Water', 'Irradiance')),
    ('Menus and fonts', ('SwfMovie', 'Font')),
    ('AI and physics', ('PathData', 'Havok', 'Physics')),
)
ASSET_TEXT = ('Open this tab to sort every file of the game by kind: models, textures, animations, sounds... '
              'Assets this game shares with your other game tabs are listed too. Save Report writes the comparison.')
SHARED_GROUPS = ('Models', 'Textures', 'Animations', 'Sounds')


def _group_of(typ, name):
    if typ in ('<non-resource>', '*deleted*'):
        return 'Data files (dbx and others)' if typ == '<non-resource>' else None
    for label, keys in ASSET_GROUPS:
        if any(k.lower() in typ.lower() for k in keys):
            return label
    return 'Other resources'


def level_kind(lvl):
    lvl = lvl.lower()
    if lvl.startswith('sp_'):
        return 'campaign'
    if lvl.startswith(('mp_', 'nam_')) or '_mp' in lvl or 'mp' in lvl.split('_'):
        return 'multiplayer'
    return 'other'


class ExtraTabs(object):
    def __init__(self, app, notebook, labels):
        self.app = app
        self.nb = notebook
        self.labels = labels          # (detect_game, game_label, settings_dir, human_size)
        self.rows = {}                # tree -> {iid: action}
        self.lazy = {}                # iid -> callable that fills it
        self.weapon_list = None
        self.asset_list = None
        self.unused_rep = None
        self.unused_out = None
        self._build()
        self.nb.bind('<<NotebookTabChanged>>', lambda e: self._auto_list(), add='+')

    def _show(self, tree):
        """Brings the tab holding tree to the front (inside the Weapons & Vehicles tab too)."""
        w = tree
        while w is not None:
            parent = w.master
            if isinstance(parent, ttk.Notebook):
                try:
                    parent.select(w)
                except Exception:
                    pass
            w = parent

    def _auto_list(self):
        """Opening the Weapons, Vehicles, Assets, Campaign or Multiplayer tab lists it (once per game)."""
        try:
            cur = self.nb.select()
            for inner in (getattr(self, 'gnb', None), getattr(self, 'onb', None)):
                if inner is not None and cur and str(inner).startswith(cur + '.'):
                    cur = inner.select()         # inside a tab with small tabs: the one showing
        except Exception:
            return
        if not cur or not self.app.index:
            return
        jobs = ((self.wtree, self.list_weapons), (self.vtree, self.list_vehicles), (self.atree, self.list_assets),
                (self.ctree, lambda: self.list_levels('campaign')), (self.mtree, lambda: self.list_levels('multiplayer')),
                (self.avtree, self.list_media), (self.otree, self.list_other))
        for tree, job in jobs:
            if str(tree.winfo_toplevel()) and str(tree).startswith(cur + '.') and not tree.get_children():
                if getattr(self, '_auto_' + str(id(tree)), None) == id(self.app.index):
                    return            # already tried for this game (nothing found)
                setattr(self, '_auto_' + str(id(tree)), id(self.app.index))
                job()
                return

    # ------------------------------------------------------------ helpers
    def _tab(self, text, columns, widths, buttons, hint, nb=None):
        nb = nb or self.nb
        f = ttk.Frame(nb)
        nb.add(f, text=text)
        bar = ttk.Frame(f)
        bar.pack(fill='x', pady=(4, 4))
        for label, cmd in buttons:
            ttk.Button(bar, text=label, command=cmd).pack(side='left', padx=(0, 4))
        ev = getattr(self.app, 'easy_var', None)
        if ev is not None:
            ttk.Checkbutton(bar, text='Easy names', variable=ev,
                            command=self.app._easy_changed).pack(side='right')
        info = tk.StringVar(value=hint)
        lab = ttk.Label(f, textvariable=info, style='Hint.TLabel', wraplength=500, justify='left')
        lab.pack(side='bottom', fill='x', pady=(4, 0))
        lab.bind('<Configure>', lambda e, l=lab: l.configure(wraplength=max(200, e.width - 8)))
        box = self.app._scrolled_box(f)
        tree = ttk.Treeview(box, columns=[c for c, _w in columns], selectmode='browse')
        tree.heading('#0', text=widths[0])
        tree.column('#0', width=widths[1], minwidth=150)
        for c, w in columns:
            tree.heading(c, text=c.capitalize())
            tree.column(c, width=w, stretch=False)
        self.app._add_scrollbars(box, tree)
        box.pack(fill='both', expand=True)
        tree.bind('<<TreeviewSelect>>', lambda e, t=tree: self._on_select(t))
        tree.bind('<<TreeviewOpen>>', lambda e, t=tree: self._on_open(t))
        self.rows[tree] = {}
        return tree, info

    def refresh_easy(self):
        """Easy names was switched: redraw every list that is showing, keeping the current tab."""
        cur = self.nb.select()
        gcur = self.gnb.select()
        try:
            if getattr(self, 'weapon_list', None) and self.wtree.get_children():
                self._fill_weapons(self.weapon_list)
            if getattr(self, 'unused_rep', None) and self.utree.get_children():
                self._fill_unused(self.unused_rep)
            if self.app.index:
                if self.vtree.get_children():
                    self.list_vehicles()
                if self.atree.get_children():
                    self.list_assets()
                if self.ctree.get_children():
                    self.list_levels('campaign')
                if self.mtree.get_children():
                    self.list_levels('multiplayer')
        finally:
            self.nb.select(cur)
            self.gnb.select(gcur)

    def _clear(self, tree):
        tree.delete(*tree.get_children())
        self.rows[tree] = {}

    @staticmethod
    def _ez(text, keep=True):
        """Easy names (the Game Files checkbox): a plain-English label, with the real name beside it."""
        from . import app as A
        if not A.EASY[0] or not text:
            return text
        nice = ' / '.join(A.easy_name(x) for x in text.split('/'))
        if nice.lower() == text.lower():
            return nice if not keep or nice != text.lower() else text
        return '%s   [%s]' % (nice, text) if keep else nice

    @staticmethod
    def _ez_file(leaf):
        """Easy names for a file: readable name first, the real file name beside it."""
        from . import app as A
        if not A.EASY[0]:
            return leaf
        stem = leaf.rsplit('.', 1)[0] if '.' in leaf else leaf
        nice = A.easy_name(stem)
        return leaf if nice.lower() == stem.lower() else '%s   [%s]' % (nice, leaf)

    @staticmethod
    def _ez_class(c):
        from . import app as A
        if not A.EASY[0] or not c:
            return c
        return {'Ugl': 'Grenade launcher', 'Hg': 'Pistol', 'Smg': 'SMG', 'Lmg': 'Machine gun',
                'Rif': 'Rifle', 'Shg': 'Shotgun', 'Sni': 'Sniper rifle', 'At': 'Anti-tank', 'None': 'Gadget',
                'Hgr': 'Hand grenade', 'C4': 'Explosive', 'Knife': 'Melee', 'PowerTool': 'Repair tool',
                'Powertool': 'Repair tool', 'Hmg': 'Machine gun'}.get(c, c)

    @staticmethod
    def _ez_type(typ):
        from . import app as A
        return A.TYPE_NAMES.get(typ, typ) if A.EASY[0] else typ

    def _add(self, tree, parent, text, values=(), action=None, lazy=None, open_=False):
        iid = tree.insert(parent, 'end', text=text, values=values, open=open_)
        if action:
            self.rows[tree][iid] = action
        if lazy:
            tree.insert(iid, 'end', text='...')
            self.lazy[iid] = lazy
        return iid

    def _on_open(self, tree):
        iid = tree.focus()
        fill = self.lazy.pop(iid, None)
        if fill:
            tree.delete(*tree.get_children(iid))
            fill(iid)

    def _on_select(self, tree):
        sel = tree.selection()
        act = self.rows[tree].get(sel[0]) if sel else None
        if not act:
            return
        kind, arc, name = act
        if tree is getattr(self, 'avtree', None) and self.app.preview_mode.get() != 'media':
            self.app.preview_mode.set('media')           # sounds and videos play in the preview
            self.app._set_setting('preview_mode', 'media')
        if kind == 'loose':
            self.app.select_loose(arc)
        elif kind == 'file':
            self.show_file(arc, name)
        elif kind == 'archive':
            self.show_archive(arc)

    def show_file(self, arc, name):
        idx = self.app.index
        if not idx or arc not in idx.archives:
            return
        low = name.lower()
        for n, t, s in idx.archives[arc]:
            if n.lower() == low:
                self.app.select_file(arc, n, t, s)
                return

    def show_archive(self, arc):
        app = self.app
        human = self.labels[3]
        app.current = None
        app._set_details(os.path.basename(arc), arc, 'archive', human(os.path.getsize(app._abs_archive(arc))))
        app._set_buttons(file=False, archive=arc)
        app._set_preview('%d files in this archive. Find it in Game Files to browse it, or use "Extract Archive".'
                         % len(app.index.archives.get(arc, ())))

    def _need_game(self):
        if not self.app.index:
            messagebox.showinfo('Bad Company Workbench', 'Open a game folder first.')
            return False
        return True

    def _first(self, rels):
        """The smallest archive of several (quickest to read a file from)."""
        idx = self.app.index
        return min(rels, key=lambda r: os.path.getsize(idx.full_path(r))) if rels else None

    # ------------------------------------------------------------ build
    def _build(self):
        # Weapons, Vehicles and Assets share one tab (with its own small tabs inside), so the main row of
        # tabs stays short
        g = ttk.Frame(self.nb)
        self.nb.add(g, text='Weapons & Vehicles')
        self.gnb = ttk.Notebook(g)
        self.gnb.pack(fill='both', expand=True)
        self.gnb.bind('<<NotebookTabChanged>>', lambda e: self._auto_list(), add='+')
        self.wtree, self.winfo = self._tab(
            'Weapons', (('name', 120), ('class', 110), ('unlock', 150), ('where', 200)), ('Weapon', 230),
            (('Reload List', self.list_weapons), ('Save Report...', self.save_weapons)),
            'Open this tab to read every weapon of the game: in-game name, class, unlock entry and '
            'where it is. Save Report also compares this game with weapon lists made on other game tabs.',
            nb=self.gnb)
        self.vtree, self.vinfo = self._tab(
            'Vehicles', (('kind', 70), ('campaign', 230), ('multiplayer', 230)), ('Vehicle', 230),
            (('Reload List', self.list_vehicles),),
            'Open this tab to see every vehicle and which campaign and multiplayer levels have it.', nb=self.gnb)
        # Other Assets: characters, plants, buildings, props, effects... (everything but weapons and vehicles),
        # the files by type, and the unused-content finder
        o = ttk.Frame(self.nb)
        self.nb.add(o, text='Other Assets')
        self.onb = ttk.Notebook(o)
        self.onb.pack(fill='both', expand=True)
        self.onb.bind('<<NotebookTabChanged>>', lambda e: self._auto_list(), add='+')
        self.otree, self.oinfo = self._tab(
            'By Kind', (('files', 80), ('size', 90)), ('Kind', 330), (('Reload List', self.list_other),),
            'Open this tab to see the game\'s other assets by what they are: characters, plants and trees, '
            'buildings, props, effects, terrain and sky, menus. Weapons and vehicles have their own tab.', nb=self.onb)
        self.atree, self.ainfo = self._tab(
            'By File Type', (('files', 80), ('size', 90)), ('Kind', 330),
            (('Reload List', self.list_assets), ('Save Report...', self.save_assets)), ASSET_TEXT, nb=self.onb)
        self.ctree, self.cinfo = self._tab(
            'Campaign', (('archives', 70), ('files', 80), ('size', 90)), ('Level', 330),
            (('Reload List', lambda: self.list_levels('campaign')),),
            'Open this tab to list the campaign levels with their archives, weapons and vehicles.')
        self.mtree, self.minfo = self._tab(
            'Multiplayer', (('archives', 70), ('files', 80), ('size', 90)), ('Level', 330),
            (('Reload List', lambda: self.list_levels('multiplayer')),
             ('Private Match...', lambda: self.app.bc2_private_match_window())),
            'Open this tab to list the multiplayer maps with their archives, weapons and vehicles. '
            'Private Match plays an offline match on this PC, with bots on maps that have them.')
        self.utree, self.uinfo = self._tab(
            'Unused', (('kind', 130), ('info', 330)), ('File', 330),
            (('Find Unused Content', self.find_unused), ('Save Report...', self.save_unused)),
            'Click "Find Unused Content" to look for files nothing refers to (possible cut content) and '
            'references to files that are not in the game. These are leads, not proof.', nb=self.onb)
        self.avtree, self.avinfo = self._tab(
            'Sounds & Videos', (('kind', 90), ('size', 90)), ('File', 380),
            (('Reload List', self.list_media),),
            'Open this tab to list every sound and video of the game. Click one to play it in the preview '
            '(the first time, Workbench offers to download the free player it needs).')

    def reset(self):
        """A different game was opened: empty every tab."""
        for tree in (self.wtree, self.vtree, self.atree, self.ctree, self.mtree, self.utree, self.avtree, self.otree):
            self._clear(tree)
        self.lazy.clear()
        self.weapon_list = None
        self.asset_list = None
        self.unused_rep = None
        self.winfo.set('The weapons of this game are listed when you open this tab.')
        self.vinfo.set('The vehicles of this game are listed when you open this tab.')
        self.ainfo.set(ASSET_TEXT)
        self.cinfo.set('The campaign levels are listed when you open this tab.')
        self.minfo.set('The multiplayer maps are listed when you open this tab.')
        self.nb.after(300, self._auto_list)
        self.uinfo.set('Click "Find Unused Content" to scan this game.')

    # ------------------------------------------------------------ weapons
    def _game(self):
        detect_game, game_label = self.labels[0], self.labels[1]
        idx = self.app.index
        kind = detect_game(idx.root, list(idx.archives))
        return game_label(idx.root, kind)

    def _store(self):
        return os.path.join(self.labels[2](), 'weaponlists')

    def list_weapons(self):
        if not self._need_game():
            return
        app = self.app
        idx = app.index
        label = self._game()
        tag = app._game_tag()

        def work():
            lst = weapons.scan(idx, progress=lambda i, n, r: app._progress(i, n, r), log=lambda m: app.q.put(('log', m)))
            lst['label'] = label
            lst['folder'] = idx.root
            try:
                if not os.path.isdir(self._store()):
                    os.makedirs(self._store())
                weapons.save(lst, os.path.join(self._store(), tag + '.json'))
            except (IOError, OSError):
                pass
            return lst

        def done(lst):
            app.status_var.set('Ready')
            self.weapon_list = lst
            self._fill_weapons(lst)
            app.log('Weapon list: %d weapon files, %d unlock entries.' % (len(lst['weapons']), len(lst['unlocks'])))
        self._show(self.wtree)
        app._run('Listing weapons...', work, done)

    def _fill_weapons(self, lst):
        t = self.wtree
        self._clear(t)
        folders = {}
        for w in lst['weapons']:
            folders.setdefault(w['folder'], []).append(w)
        from . import app as A
        groups = {}
        for folder in sorted(folders, key=lambda f: self._ez(f, False).lower()):
            ws = folders[folder]
            parent = ''
            if A.EASY[0]:
                # Easy names: group by class (Rifles, Shotguns, ...), A to Z inside each
                main = sorted(ws, key=lambda w: (w['class'] in ('Ugl', 'None', ''), not w['name']))[0]
                cls = self._ez_class(main['class']) or 'Other'
                if cls not in groups:
                    groups[cls] = None
                parent = cls
            # the gun itself first: its file is named like the folder; launchers and gadgets after
            def main_first(w, folder=folder):
                fid = (w.get('id') or '').lower().replace('sp_', '').replace('ai_', '')
                return (w['class'] in ('Ugl', 'None', ''), fid != folder.lower(), not w['name'])
            ws = sorted(ws, key=main_first)
            names = []
            for w in ws:
                if w['name'] and w['name'] not in names:
                    names.append(w['name'])
            if parent:
                if groups[parent] is None:
                    groups[parent] = []
                groups[parent].append((folder, ws, names))
                continue
            node = self._add(t, '', self._ez(folder), (', '.join(names)[:40], self._ez_class(ws[0]['class']), '', ''))
            self._weapon_rows(t, node, ws)
        if A.EASY[0]:
            # Easy names: one plain row per weapon, no drop-downs - sorted by kind, then A to Z
            for cls in sorted(groups):
                for folder, ws, names in groups[cls]:
                    w = ws[0]
                    lv = sorted(set(w['places'].get('campaign', []) + w['places'].get('multiplayer', [])))
                    where = ', '.join(A.easy_name(x) for x in lv[:3]) + (' +%d more' % (len(lv) - 3) if len(lv) > 3 else '')
                    self._add(t, '', self._ez(folder, False), (', '.join(names)[:40], cls, 'Yes' if w['unlock'] else '-', where),
                              action=('file', self._first(w.get('archives', [])), w['file']))
            self.winfo.set('%d weapons. Click one to see it. Untick Easy names for every file of each weapon.'
                           % sum(len(v) for v in groups.values()))
            return
        self._weapon_spare(t, lst)

    def _weapon_rows(self, t, node, ws):
        if True:
            for w in ws:
                lv = sorted(set(w['places'].get('campaign', []) + w['places'].get('multiplayer', [])))
                where = ', '.join(lv[:3]) + (' +%d' % (len(lv) - 3) if len(lv) > 3 else '') or \
                    ', '.join(w['places'].get('bundle', []) + w['places'].get('common', []))[:60]
                unlock = ('%s (%s)' % (w['unlock'], w['unlock_type'])) if w['unlock'] else '-'
                self._add(t, node, self._ez(w['id']), (w['name'], self._ez_class(w['class']), unlock, where),
                          action=('file', self._first(w.get('archives', [])), w['file']))

    def _weapon_spare(self, t, lst):
        used = set(w['unlock'] for w in lst['weapons'] if w['unlock'])
        spare = [u for u in lst['unlocks'] if u['id'] and u['id'] not in used]
        if spare:
            node = self._add(t, '', 'Unlock entries no weapon file uses (%d)' % len(spare))
            for u in spare:
                self._add(t, node, u['id'], ('', '', u['type'], u['list']))
        self.winfo.set('%d weapon files in %d folders. Click a weapon to see its file on the right. Save Report '
                       'writes the list and compares it with lists made on other game tabs.'
                       % (len(lst['weapons']), len(set(w['folder'] for w in lst['weapons']))))

    def save_weapons(self):
        if not self.weapon_list:
            messagebox.showinfo('Bad Company Workbench', 'Open the Weapons tab first, so the list is made.')
            return
        app = self.app
        label = self.weapon_list.get('label', 'game')
        safe = re.sub(r'[^A-Za-z0-9 ._-]+', '', label).strip() or 'game'
        out = filedialog.asksaveasfilename(title='Save the weapon list as', defaultextension='.txt',
                                           initialfile='%s - Weapon List.txt' % safe,
                                           initialdir=app.settings.get('export_dir') or None,
                                           filetypes=[('Text report', '*.txt')])
        if not out:
            return
        app.settings['export_dir'] = os.path.dirname(out)
        others = []
        store = self._store()
        tag = app._game_tag()
        if os.path.isdir(store):
            for fn in sorted(os.listdir(store)):
                if fn.endswith('.json') and fn != tag + '.json':
                    o = weapons.load(os.path.join(store, fn))
                    if o and o.get('weapons') and os.path.normcase(o.get('folder', '')) != \
                            os.path.normcase(self.weapon_list.get('folder', '')):
                        others.append((o.get('label') or fn[:-5], o))
        weapons.write_report(self.weapon_list, out, '%s - weapon list' % label, others)
        app.log('Saved the weapon list to %s%s' % (out, (' (compared with %s)' % ', '.join(l for l, _o in others))
                                                   if others else ''))
        if messagebox.askyesno('Bad Company Workbench', 'Saved the weapon list.%s\n\nOpen it now?' % (
                ('\n\nCompared with: %s.' % ', '.join(l for l, _o in others)) if others else
                '\n\nList weapons on another game tab too, and the report will compare the games.')):
            app._open_path(out)

    # ------------------------------------------------------------ vehicles
    def list_vehicles(self):
        if not self._need_game():
            return
        idx = self.app.index
        found = {}       # (kind, name) -> {'files': {key: [rels]}, 'campaign': set, 'multiplayer': set}
        for rel, files in idx.archives.items():
            m = LEVEL.search(rel.replace('\\', '/').lower())
            lk = level_kind(m.group(1)) if m else None
            for name, typ, size in files:
                k = name.replace('\\', '/').lower()
                v = VEHICLE.match(k)
                if not v:
                    continue
                d = found.setdefault((v.group(1), v.group(2)), {'files': {}, 'campaign': set(), 'multiplayer': set()})
                d['files'].setdefault(k, (name, []))[1].append(rel)
                if lk in ('campaign', 'multiplayer'):
                    d[lk].add(m.group(1))
        t = self.vtree
        self._clear(t)
        kinds = {'land': 'Land', 'air': 'Air', 'sea': 'Sea'}
        for kind in ('land', 'air', 'sea'):
            names = sorted((n for k, n in found if k == kind), key=lambda n: self._ez(n, False).lower())
            if not names:
                continue
            from . import app as A
            top = None if A.EASY[0] else self._add(t, '', '%s (%d)' % (kinds[kind], len(names)), open_=True)
            for n in names:
                d = found[(kind, n)]
                main = '/'.join(('objects/vehicles', kind, n, n + '.dbx'))
                act = None
                if main in d['files']:
                    act = ('file', self._first(d['files'][main][1]), d['files'][main][0])
                if A.EASY[0]:          # plain rows, no drop-downs
                    self._add(t, '', self._ez(n, False), (kinds[kind],
                              ', '.join(A.easy_name(x) for x in sorted(d['campaign']))[:60],
                              ', '.join(A.easy_name(x) for x in sorted(d['multiplayer']))[:60]), action=act)
                    continue
                node = self._add(t, top, self._ez(n), (kinds[kind], ', '.join(sorted(d['campaign']))[:60],
                                             ', '.join(sorted(d['multiplayer']))[:60]), action=act)
                self._fill_files_later(t, node, d['files'])
        self.vinfo.set('%d vehicles. Click one to see its main file; open it to see all its files.' % len(found))

    def _fill_files_later(self, tree, node, files):
        def fill(iid):
            for k in sorted(files):
                name, rels = files[k]
                self._add(tree, iid, self._ez_file(name.split('/')[-1]), (), action=('file', self._first(rels), name))
        tree.insert(node, 'end', text='...')
        self.lazy[node] = fill

    # ------------------------------------------------------------ assets
    def list_assets(self):
        if not self._need_game():
            return
        idx = self.app.index
        human = self.labels[3]
        groups = {}      # group -> type -> {key: (name, rel, size)}
        for rel, files in idx.archives.items():
            for name, typ, size in files:
                g = _group_of(typ, name)
                if not g:
                    continue
                k = name.replace('\\', '/').lower()
                bucket = groups.setdefault(g, {}).setdefault(typ, {})
                if k not in bucket:
                    bucket[k] = (name, rel, size)
        t = self.atree
        self._clear(t)
        order = [g for g, _k in ASSET_GROUPS] + ['Other resources', 'Data files (dbx and others)']
        total = 0
        for g in order:
            types = groups.get(g)
            if not types:
                continue
            n = sum(len(v) for v in types.values())
            total += n
            top = self._add(t, '', g, (n, human(sum(x[2] for v in types.values() for x in v.values()))))
            for typ in sorted(types, key=lambda x: -len(types[x])):
                files = types[typ]
                node = self._add(t, top, self._ez_type(typ), (len(files), human(sum(x[2] for x in files.values()))))
                self._folders_later(t, node, files)
        # remember this game's asset names, and compare with the lists saved from other game tabs
        mine = {}
        for g in SHARED_GROUPS:
            for typ, files in groups.get(g, {}).items():
                for k, (name, rel, size) in files.items():
                    mine.setdefault(g, {})[k.rsplit('.', 1)[0]] = (name, rel, size)
        self.asset_list = {'label': self._game(), 'folder': idx.root,
                           'assets': dict((g, sorted(v)) for g, v in mine.items())}
        try:
            store = os.path.join(self.labels[2](), 'assetlists')
            if not os.path.isdir(store):
                os.makedirs(store)
            with open(os.path.join(store, self.app._game_tag() + '.json'), 'w') as fh:
                json.dump(self.asset_list, fh)
        except (IOError, OSError):
            pass
        self._mine = mine
        shared_total = 0
        for label, other in self._other_asset_lists():
            both = {}
            for g in SHARED_GROUPS:
                theirs = set(other.get('assets', {}).get(g, []))
                hit = dict((k, v) for k, v in mine.get(g, {}).items() if k in theirs)
                if hit:
                    both[g] = hit
            n = sum(len(v) for v in both.values())
            if not n:
                continue
            shared_total += n
            top = self._add(t, '', 'Shared with %s' % label,
                            (n, human(sum(x[2] for v in both.values() for x in v.values()))))
            for g in SHARED_GROUPS:
                if g in both:
                    node = self._add(t, top, g, (len(both[g]), human(sum(x[2] for x in both[g].values()))))
                    self._folders_later(t, node, both[g])
        self.ainfo.set('%d different files, sorted by kind and type (each file once, however many copies). '
                       'Open a type to browse it by folder; click a file to see it on the right.%s' % (
                           total, (' %d assets are shared with your other games (at the bottom).' % shared_total)
                           if shared_total else ' Show Assets on your other game tabs to see what they share.'))

    def _other_asset_lists(self):
        store = os.path.join(self.labels[2](), 'assetlists')
        out = []
        if not os.path.isdir(store):
            return out
        for fn in sorted(os.listdir(store)):
            if not fn.endswith('.json') or fn == self.app._game_tag() + '.json':
                continue
            try:
                with open(os.path.join(store, fn)) as fh:
                    o = json.load(fh)
            except (IOError, OSError, ValueError):
                continue
            if o.get('assets') and os.path.normcase(o.get('folder', '')) != os.path.normcase(self.app.index.root):
                out.append((o.get('label') or fn[:-5], o))
        return out

    def save_assets(self):
        if not self.asset_list:
            messagebox.showinfo('Bad Company Workbench', 'Open the Assets tab first, so the list is made.')
            return
        app = self.app
        label = self.asset_list['label']
        safe = re.sub(r'[^A-Za-z0-9 ._-]+', '', label).strip() or 'game'
        out = filedialog.asksaveasfilename(title='Save the asset report as', defaultextension='.txt',
                                           initialfile='%s - Shared Assets.txt' % safe,
                                           initialdir=app.settings.get('export_dir') or None,
                                           filetypes=[('Text report', '*.txt')])
        if not out:
            return
        app.settings['export_dir'] = os.path.dirname(out)
        others = self._other_asset_lists()
        mine = dict((g, set(v)) for g, v in self.asset_list['assets'].items())

        def shown(g, k):
            v = self._mine.get(g, {}).get(k)
            return '    ' + (v[0] if v else k)
        lines = ['%s - assets' % label, '=' * (len(label) + 9), '']
        for g in SHARED_GROUPS:
            lines.append('  %-11s %d' % (g + ':', len(mine.get(g, ()))))
        if not others:
            lines += ['', 'No other game lists yet: click "Show Assets" on your other game tabs, then save again.']
        for olabel, o in others:
            lines += ['', '', 'COMPARED WITH %s' % olabel.upper(), '']
            for g in SHARED_GROUPS:
                a, b = mine.get(g, set()), set(o['assets'].get(g, []))
                lines.append('  %-11s shared %d, only in %s %d, only in %s %d' % (
                    g + ':', len(a & b), label, len(a - b), olabel, len(b - a)))
            for title, pick in (('IN BOTH', lambda a, b: a & b), ('ONLY IN %s' % label.upper(), lambda a, b: a - b)):
                for g in SHARED_GROUPS:
                    rows = sorted(pick(mine.get(g, set()), set(o['assets'].get(g, []))))
                    if rows:
                        lines += ['', '  %s %s (%d)' % (g.upper(), title, len(rows))]
                        lines += [shown(g, k) for k in rows]
        try:
            with open(out, 'w') as fh:
                fh.write('\n'.join(lines) + '\n')
        except (IOError, OSError) as ex:
            messagebox.showerror('Bad Company Workbench', 'Could not save: %s' % ex)
            return
        app.log('Saved the asset report to %s%s' % (out, (' (compared with %s)' % ', '.join(l for l, _o in others))
                                                    if others else ''))
        if messagebox.askyesno('Bad Company Workbench', 'Saved the asset report.%s\n\nOpen it now?' % (
                ('\n\nCompared with: %s.' % ', '.join(l for l, _o in others)) if others else
                '\n\nShow Assets on another game tab too, and the report will compare the games.')):
            app._open_path(out)

    OTHER_KINDS = (
        ('Characters', r'^characters/|/characters?/|soldier|/head|/face'),
        ('Plants and trees', r'vegetation|foliage|/trees?/|tree_|/plants?/|bush|grass|palm|undergrowth|overgrowth'),
        ('Buildings', r'building|house|architecture|/structures?/|bridge|bunker|hangar|church|tower|wall'),
        ('Terrain and sky', r'terrain|/sky|skydome|skybox|water|/rocks?/|cliff'),
        ('Effects', r'^fx/|^effects/|/fx/|particle|explosion|smoke|debris|decal'),
        ('Menus and HUD', r'^menu|^ui/|/ui/|/hud|awards/|loading'),
        ('Animations', r'^animations/|animtree|/anims?/'),
        ('Props and objects', r'^objects/|/props?/|/objects/'),
    )
    NOT_OTHER = r'(?i)(^|/)objects/(weapons|vehicles)/|/handheld/|^animations/weapons/|^sound/|^levels/[^/]+/sound'

    def list_other(self):
        """Other Assets > By Kind: every asset that is not a weapon or vehicle, by what it is."""
        if not self._need_game():
            return
        import re as _re
        idx = self.app.index
        human = self.labels[3]
        kinds = [(label, _re.compile(rx, _re.I)) for label, rx in self.OTHER_KINDS]
        skip = _re.compile(self.NOT_OTHER)
        groups = {}
        for rel, files in idx.archives.items():
            for name, typ, size in files:
                if typ in ('*deleted*',) or typ == '<non-resource>' and not name.lower().endswith('.dbx'):
                    continue
                k = name.replace('\\', '/').lower()
                if skip.search(k):
                    continue
                for label, rx in kinds:
                    if rx.search(k):
                        bucket = groups.setdefault(label, {})
                        if k not in bucket:
                            bucket[k] = (name, rel, size)
                        break
        t = self.otree
        self._clear(t)
        total = 0
        for label, _rx in self.OTHER_KINDS:
            files = groups.get(label)
            if not files:
                continue
            total += len(files)
            node = self._add(t, '', label, (len(files), human(sum(x[2] for x in files.values()))))
            self._folders_later(t, node, files)
        self.oinfo.set('%d files in %d kinds. Open a kind, then a folder, to see its files; click one to preview it.'
                       % (total, len(groups)))

    def _folders_later(self, tree, node, files):
        human = self.labels[3]

        def fill(iid):
            byfolder = {}
            for k, v in files.items():
                byfolder.setdefault(k.rsplit('/', 1)[0] if '/' in k else '(top)', []).append(v)
            for folder in sorted(byfolder):
                items = byfolder[folder]
                f = self._add(tree, iid, self._ez(folder), (len(items), human(sum(x[2] for x in items))))

                def fill_files(fid, items=items):
                    for name, rel, size in sorted(items, key=lambda x: x[0].lower()):
                        self._add(tree, fid, self._ez_file(name.split('/')[-1]), ('', human(size)), action=('file', rel, name))
                tree.insert(f, 'end', text='...')
                self.lazy[f] = fill_files
        tree.insert(node, 'end', text='...')
        self.lazy[node] = fill

    # ------------------------------------------------------------ sounds and videos
    def list_media(self):
        if not self._need_game():
            return
        from . import media
        app = self.app
        idx = app.index
        human = self.labels[3]

        def work():
            found = {}               # folder -> [(name, kind, size, action)]
            for rel, entries in idx.archives.items():
                for n, t, size in entries:
                    k = media.kind_of(n, t)
                    if k and t != '*deleted*':
                        folder = n.rsplit('/', 1)[0] if '/' in n else '(top)'
                        found.setdefault(folder, {})[n] = (n, k, size, ('file', rel, n))
            for dp, dn, fns in os.walk(idx.root):     # loose files, such as the BC1 recomp's movies
                dn[:] = [d for d in dn if d.lower() not in ('out', 'generated', '.git', 'tools', 'logs')]
                for fn in fns:
                    path = os.path.join(dp, fn)
                    rel = os.path.relpath(path, idx.root).replace('\\', '/')
                    k = media.kind_of(rel, '')
                    if k and not fn.lower().endswith('.fbrb'):
                        found.setdefault('On disk: ' + os.path.dirname(rel), {})[rel] = (
                            rel, k, os.path.getsize(path), ('loose', path, rel))
            return found

        def done(found):
            app.status_var.set('Ready')
            t = self.avtree
            self._clear(t)
            total = 0
            for folder in sorted(found, key=lambda f: self._ez(f, False).lower()):
                items = sorted(found[folder].values(), key=lambda x: x[0].lower())
                total += len(items)
                node = self._add(t, '', self._ez(folder), ('%d files' % len(items),
                                                           human(sum(x[2] for x in items))))

                def fill(iid, items=items):
                    for n, k, size, act in items:
                        self._add(t, iid, self._ez_file(n.split('/')[-1]), (k, human(size)), action=act)
                t.insert(node, 'end', text='...')
                self.lazy[node] = fill
            self.avinfo.set('%d sounds and videos in %d folders. Click one to play it in the preview; '
                            'Save as WAV / Save Video keeps a copy.' % (total, len(found)) if total else
                            'No sounds or videos found in this game folder.')
        app._run('Listing sounds and videos...', work, done)

    # ------------------------------------------------------------ levels
    def list_levels(self, kind):
        if not self._need_game():
            return
        idx = self.app.index
        human = self.labels[3]
        levels = {}
        for rel, files in idx.archives.items():
            m = LEVEL.search(rel.replace('\\', '/').lower())
            if m and level_kind(m.group(1)) == kind:
                levels.setdefault(m.group(1), []).append(rel)
        t, info = (self.ctree, self.cinfo) if kind == 'campaign' else (self.mtree, self.minfo)
        self._clear(t)
        for lvl in sorted(levels):
            rels = sorted(levels[lvl])
            nfiles = sum(len(idx.archives[r]) for r in rels)
            size = sum(os.path.getsize(idx.full_path(r)) for r in rels)
            node = self._add(t, '', self._ez(lvl), (len(rels), nfiles, human(size)))
            self._level_later(t, node, rels)
        what = 'campaign levels' if kind == 'campaign' else 'multiplayer maps'
        info.set('%d %s. Open one to see its archives, weapons and vehicles.' % (len(levels), what) if levels else
                 'No %s found in this game folder.' % what)

    def _level_later(self, tree, node, rels):
        idx = self.app.index
        human = self.labels[3]

        def fill(iid):
            a = self._add(tree, iid, 'Archives (%d)' % len(rels))
            for r in rels:
                self._add(tree, a, r.split('/')[-1], ('', len(idx.archives[r]), human(os.path.getsize(idx.full_path(r)))),
                          action=('archive', r, None))
            weps, vehs = {}, {}
            for r in rels:
                for name, typ, size in idx.archives[r]:
                    k = name.replace('\\', '/').lower()
                    w = weapons.WEAPON_DBX.match(k)
                    if w and k.split('/')[-1][:-4] == w.group(1):
                        weps.setdefault(w.group(1), (r, name))
                    v = VEHICLE.match(k)
                    if v and k.split('/')[-1][:-4] == v.group(2):
                        vehs.setdefault(v.group(2), (r, name))
            for label, d in (('Weapons', weps), ('Vehicles', vehs)):
                g = self._add(tree, iid, '%s (%d)' % (label, len(d)))
                for n in sorted(d):
                    self._add(tree, g, self._ez(n), (), action=('file', d[n][0], d[n][1]))
        tree.insert(node, 'end', text='...')
        self.lazy[node] = fill

    # ------------------------------------------------------------ unused
    def find_unused(self):
        if not self._need_game():
            return
        app = self.app
        idx = app.index
        archives = sorted(idx.archives)
        cache = os.path.join(app.mods.state_dir, 'unused_cache') if app.mods else None

        def work():
            scans = {}
            for i, rel in enumerate(archives):
                app._progress(i, len(archives), rel)
                try:
                    scans[rel] = unused.scan_archive(idx.full_path(rel), cache)
                except Exception as ex:
                    app.q.put(('log', '  skipped %s: %s' % (rel, ex)))
            return unused.analyze(scans)

        def done(rep):
            app.status_var.set('Ready')
            self.unused_rep = rep
            self._fill_unused(rep)
            app.log('Unused content: %d archives, %d files; %d unreferenced, %d missing.'
                    % (rep['archives'], rep['files'], len(rep['unreferenced']), len(rep['missing'])))
        self._show(self.utree)
        app._run('Finding unused content...', work, done)

    def _fill_unused(self, rep):
        t = self.utree
        self._clear(t)

        def by_folder(parent, rows, kind, info_of, act_of):
            folders = {}
            for r in rows:
                n = r['name']
                folders.setdefault(n.rsplit('/', 1)[0] if '/' in n else '(top)', []).append(r)
            for folder in sorted(folders, key=lambda f: f.lower()):
                f = self._add(t, parent, '%s (%d)' % (self._ez(folder), len(folders[folder])))

                def fill(fid, items=folders[folder]):
                    for r in items:
                        self._add(t, fid, self._ez_file(r['name'].split('/')[-1]), (kind, info_of(r)), action=act_of(r))
                t.insert(f, 'end', text='...')
                self.lazy[f] = fill

        m = self._add(t, '', 'Missing: referenced but not in the game (%d)' % len(rep['missing']))
        by_folder(m, rep['missing'], 'missing', lambda r: 'used by ' + ', '.join(r['referenced_by'][:2]) +
                  (' (+%d)' % (r['count'] - 2) if r['count'] > 2 else ''), lambda r: None)
        file_act = lambda r: ('file', self._first(r['archives']), r['name'])
        u = self._add(t, '', 'Unreferenced: nothing refers to these (%d)' % len(rep['unreferenced']))
        by_folder(u, rep['unreferenced'], 'unreferenced', lambda r: r['type'], file_act)
        if rep.get('textures'):
            x = self._add(t, '', 'Textures nothing names - weak leads (%d)' % len(rep['textures']))
            by_folder(x, rep['textures'], 'texture', lambda r: r['type'], file_act)
        e = self._add(t, '', 'Loaded by the engine by convention (%d)' % len(rep.get('engine', ())))
        by_folder(e, rep.get('engine', []), 'engine', lambda r: r['type'], file_act)
        self.uinfo.set('%d files in %d archives. Open a group to browse by folder; click a file to see it on the '
                       'right. These are leads, not proof: some files are loaded by name in code.'
                       % (rep['files'], rep['archives']))

    def save_unused(self):
        if not self.unused_rep:
            messagebox.showinfo('Bad Company Workbench', 'Click "Find Unused Content" first.')
            return
        app = self.app
        label = self._game()
        safe = re.sub(r'[^A-Za-z0-9 ._-]+', '', label).strip() or 'game'
        out = filedialog.asksaveasfilename(title='Save the unused content report as', defaultextension='.txt',
                                           initialfile='%s - Unused Content.txt' % safe,
                                           initialdir=app.settings.get('export_dir') or None,
                                           filetypes=[('Text report', '*.txt')])
        if not out:
            return
        app.settings['export_dir'] = os.path.dirname(out)
        unused.write_report(self.unused_rep, out, '%s - unused content' % label)
        app.log('Saved the unused content report to %s' % out)
        if messagebox.askyesno('Bad Company Workbench', 'Saved the report.\n\nOpen it now?'):
            app._open_path(out)
