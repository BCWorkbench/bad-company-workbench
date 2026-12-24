"""The Private Match window (Bad Company 2): pick a map, press Play.

Workbench finds the server folders and the emulator by itself and shows all their maps in one list. Folders and other
settings are under Advanced. The work is done by privmatch.py (the match) and phoenix.py (bots on both teams).
"""
import os
import random
import re
import threading

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:
    import Tkinter as tk
    import ttk
    import tkFileDialog as filedialog
    import tkMessageBox as messagebox

from . import phoenix, privmatch, research, updater

TITLE = 'Bad Company Workbench'
HEALTH = ('Normal', 'Test mode 1', 'Test mode 2')       # DICE's god and "Jesus" modes; which is which is not known yet
ORDER = {'Normal maps': 0, "Napisal's maps": 1, "Diesel's bot maps": 2}
BEST, ALL = 'Maps with bots', 'All maps and modes'


class MatchWindow(object):
    def __init__(self, app, exe, settings_folder):
        self.app, self.exe = app, exe
        self.game_dir = os.path.dirname(exe)
        self.tools = os.path.join(settings_folder, 'tools')
        self.pm = app.settings.setdefault('private_match', {})
        self.servers, self.rows, self.match = [], {}, None
        self.known = {}                                       # server folder: maps the bots have learned
        self.asked = set()                                    # maps already asked about (or learned just now)
        self.searching = False
        self.preparing = False
        self.d = d = tk.Toplevel(app.root)
        app._pm_window = d
        d.title('Private Match - Bad Company 2')
        d.transient(app.root)
        self._clean_up()
        self._build()
        h = min(740, d.winfo_screenheight() - 120)          # the buttons stay above the taskbar
        d.geometry('700x%d+%d+20' % (h, max(0, (d.winfo_screenwidth() - 700) // 2)))
        d.protocol('WM_DELETE_WINDOW', self.close)
        self.search()

    # -------------------------------------------------------------- layout
    def _build(self):
        pm, f = self.pm, ttk.Frame(self.d, padding=12)
        f.pack(fill='both', expand=True)
        # bottom first, so it is never pushed out of the window
        bottom = ttk.Frame(f, padding=(0, 10, 0, 0))
        bottom.pack(side='bottom', fill='x')
        self.status = tk.StringVar(value='')
        self.btn_play = ttk.Button(bottom, text='Play', command=self.play)
        self.btn_play.pack(side='right')
        self.btn_stop = ttk.Button(bottom, text='Stop', command=self.stop)
        self.btn_stop.pack(side='right', padx=(0, 6))
        self.btn_stop.state(['disabled'])
        self.btn_adv = ttk.Button(bottom, text='Advanced...', command=self.toggle_advanced)
        self.btn_adv.pack(side='right', padx=(0, 6))
        ttk.Label(bottom, textvariable=self.status, wraplength=330, justify='left').pack(side='left')
        self.mase = None
        self.adv = ttk.Frame(f, padding=(0, 8, 0, 0))
        self._build_advanced()
        opts = ttk.Frame(f, padding=(0, 8, 0, 0))
        opts.pack(side='bottom', fill='x')
        self.note = tk.StringVar(value='')
        ttk.Label(f, textvariable=self.note, style='Hint.TLabel', wraplength=660, justify='left'
                  ).pack(side='bottom', anchor='w', pady=(6, 0))
        self.px_on = tk.BooleanVar(value=pm.get('phoenix_default', True))
        self.px_bots = tk.StringVar(value=str(pm.get('phoenix_bots', 8)))
        self.px_diff = tk.StringVar(value=phoenix.DIFFICULTY[pm.get('phoenix_difficulty', 2) - 1])
        self.px_check = ttk.Checkbutton(opts, text='Bots on both teams', variable=self.px_on, command=self.fill)
        self.px_check.pack(side='left')
        ttk.Label(opts, text='Per team:').pack(side='left', padx=(12, 2))
        ttk.Combobox(opts, textvariable=self.px_bots, values=[str(n) for n in range(1, 16)], width=3,
                     state='readonly').pack(side='left')
        ttk.Label(opts, text='Skill:').pack(side='left', padx=(12, 2))
        ttk.Combobox(opts, textvariable=self.px_diff, values=phoenix.DIFFICULTY, width=8, state='readonly'
                     ).pack(side='left')
        self.unlock = tk.BooleanVar(value=pm.get('unlock_all', True))
        ttk.Checkbutton(opts, text='Unlock everything', variable=self.unlock).pack(side='left', padx=(16, 0))

        ttk.Label(f, text='Choose a map and press Play.', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        ttk.Label(f, text='An offline match on this PC. Workbench starts everything it needs, and puts your game back as it '
                  'was when you press Stop.', style='Hint.TLabel', wraplength=660, justify='left').pack(anchor='w')
        top = ttk.Frame(f)
        top.pack(fill='x', pady=(8, 4))
        ttk.Label(top, text='Show:').pack(side='left')
        self.show = tk.StringVar(value=ALL if pm.get('show_all') else BEST)
        cb = ttk.Combobox(top, textvariable=self.show, values=(BEST, ALL), width=20, state='readonly')
        cb.pack(side='left', padx=4)
        cb.bind('<<ComboboxSelected>>', lambda e: self.fill())
        self.player = tk.StringVar(value=pm.get('player', ''))
        ttk.Entry(top, textvariable=self.player, width=17).pack(side='right')
        ttk.Label(top, text='Your player name:').pack(side='right', padx=(0, 4))
        box = self.app._scrolled_box(f)
        self.tv = tv = ttk.Treeview(box, columns=('mode', 'bots'), selectmode='browse', height=6)
        for c, t, w in (('#0', 'Map', 330), ('mode', 'Mode', 110), ('bots', 'Bots', 170)):
            tv.heading(c, text=t)
            tv.column(c, width=w, stretch=(c == '#0'))
        tv.tag_configure('off', foreground='#808080')
        self.app._add_scrollbars(box, tv)
        box.pack(fill='both', expand=True)
        tv.bind('<<TreeviewSelect>>', self.on_select)
        tv.bind('<Double-1>', lambda e: self.play() if self.chosen() and tv.identify_row(e.y) == tv.selection()[0]
                else None)
        # shown only when there is no server yet
        self.setup = ttk.Frame(f, padding=(0, 8))
        ttk.Label(self.setup, text='Workbench needs a server for this, and found none on this PC.',
                  font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        row = ttk.Frame(self.setup)
        row.pack(anchor='w', pady=(4, 0))
        ttk.Button(row, text='Download It (417 MB)...', command=self.download_server).pack(side='left')
        ttk.Button(row, text='I Have One...', command=self.add_folder).pack(side='left', padx=(6, 0))

    def _build_advanced(self):
        a = self.adv
        a.columnconfigure(1, weight=1)
        ttk.Label(a, text='Server folders:').grid(row=0, column=0, sticky='nw', pady=2)
        self.lb = tk.Listbox(a, height=3, exportselection=False)
        try:
            self.lb.configure(bg=self.app.logbox.cget('bg'), fg=self.app.logbox.cget('fg'))
        except Exception:
            pass
        self.lb.grid(row=0, column=1, sticky='ew', padx=4)
        side = ttk.Frame(a)
        side.grid(row=0, column=2, sticky='n')
        ttk.Button(side, text='Add...', command=self.add_folder).pack(fill='x')
        ttk.Button(side, text='Search Again', command=self.search).pack(fill='x', pady=(2, 0))
        ttk.Label(a, text='Emulator:').grid(row=1, column=0, sticky='w', pady=2)
        self.mase_var = tk.StringVar(value='')
        ttk.Entry(a, textvariable=self.mase_var, state='readonly').grid(row=1, column=1, sticky='ew', padx=4)
        ttk.Button(a, text='Change...', command=self.pick_mase).grid(row=1, column=2, sticky='ew')
        ttk.Label(a, text='Server program:').grid(row=2, column=0, sticky='w', pady=2)
        self.prog = tk.StringVar(value='')
        self.prog_box = ttk.Combobox(a, textvariable=self.prog, state='readonly')
        self.prog_box.grid(row=2, column=1, sticky='ew', padx=4)
        ttk.Button(a, text='File Library...', command=lambda: self.app._get_server_files(
            self.d, lambda e, folder: self.search(add=folder))).grid(row=2, column=2, sticky='ew')
        r = ttk.Frame(a)
        r.grid(row=3, column=1, sticky='w', padx=4, pady=2)
        ttk.Label(a, text='This map:').grid(row=3, column=0, sticky='w')
        self.mode = tk.StringVar(value='')
        ttk.Label(r, text='Mode').pack(side='left')
        ttk.Combobox(r, textvariable=self.mode, values=privmatch.MODES, width=11, state='readonly'
                     ).pack(side='left', padx=(4, 12))
        ttk.Label(a, text='Sign-in:').grid(row=4, column=0, sticky='w', pady=2)
        r2 = ttk.Frame(a)
        r2.grid(row=4, column=1, columnspan=2, sticky='w', padx=4)
        if not self.pm.get('login'):                          # for the emulator on this PC only, so short to type
            self.pm['login'] = 'play%04d' % random.SystemRandom().randrange(10000)
        self.password = tk.StringVar(value=self.pm['login'])
        ttk.Label(r2, text='Password').pack(side='left')
        ttk.Entry(r2, textvariable=self.password, width=17).pack(side='left', padx=(4, 8))
        ttk.Label(r2, text='filled in for you; only used on this PC', style='Hint.TLabel').pack(side='left')
        ttk.Label(a, text='Extras:').grid(row=5, column=0, sticky='w', pady=2)
        r3 = ttk.Frame(a)
        r3.grid(row=5, column=1, columnspan=2, sticky='w', padx=4)
        self.ammo = tk.BooleanVar(value=self.pm.get('ammo', False))
        ttk.Checkbutton(r3, text='Unlimited ammo', variable=self.ammo).pack(side='left')
        self.instant = tk.BooleanVar(value=self.pm.get('instant', False))
        ttk.Checkbutton(r3, text='Instant respawn', variable=self.instant).pack(side='left', padx=(10, 0))
        ttk.Label(r3, text='Health:').pack(side='left', padx=(10, 2))
        self.health = tk.StringVar(value=HEALTH[self.pm.get('health', 0)])
        ttk.Combobox(r3, textvariable=self.health, values=HEALTH, width=12, state='readonly').pack(side='left')
        r4 = ttk.Frame(a)
        r4.grid(row=6, column=1, columnspan=2, sticky='w', padx=4)
        self.join = tk.BooleanVar(value=self.pm.get('join', False))
        ttk.Checkbutton(r4, text='Go straight into the match (new, not tried yet)', variable=self.join).pack(side='left')
        self.team = tk.StringVar(value='2')
        ttk.Label(r, text='Team its own bots are on').pack(side='left')
        ttk.Combobox(r, textvariable=self.team, values=('2', '1'), width=3, state='readonly').pack(side='left', padx=4)

    def toggle_advanced(self):
        if self.adv.winfo_ismapped():
            self.adv.pack_forget()
        else:
            self.adv.pack(side='bottom', fill='x')

    # -------------------------------------------------------------- finding servers
    def _clean_up(self):
        """A match that was cut off (Workbench closed): put everything back without asking."""
        last = self.pm.get('last') or {}
        if not privmatch.leftover(self.game_dir) or privmatch.already_running(last.get('rcon', 48888)):
            return
        try:
            privmatch.restore_all(self.game_dir, last.get('server_dir') or self.pm.get('server_dir'),
                                  last.get('instance'), last.get('mase'))
            self.app.log('Private Match: put the game\'s own files back after an unfinished match.')
        except (IOError, OSError) as ex:
            self.app.log('Private Match: could not put the game\'s own files back: %s' % ex)

    def search(self, add=None):
        if self.searching or self.match:
            return
        self.searching = True
        self.note.set('Looking for servers on this PC...')
        known = ([add] if add else []) + list(self.pm.get('servers') or [])
        if self.pm.get('server_dir'):
            known.append(self.pm['server_dir'])
        known.append(os.path.join(self.tools, '..', 'servers', privmatch.FULL_SERVER['folder']))
        box = []

        def work():
            out = []
            try:
                for p in privmatch.discover(known=known):
                    try:
                        sv = privmatch.find_server(p)
                    except (privmatch.MatchError, IOError, OSError):
                        continue
                    sv['title'] = privmatch.server_title(sv)
                    sv['maps'] = [privmatch.map_info(l, sv['ai']) for l in sv['levels']]
                    for m in sv['maps']:
                        m['client'] = privmatch.client_has(self.app.index.root, m['level'])
                    out.append(sv)
                out.sort(key=lambda s: ORDER.get(s['title'], 3))
                own = self.pm.get('mase')
                mase = privmatch.find_mase(*([own] if own else []) + ([add] if add else []) + [s['dir'] for s in out])
            except Exception as ex:
                box.append(ex)
                return
            box.append((out, mase))

        def done():
            if not self.d.winfo_exists():
                return
            if not box:
                self.d.after(150, done)
                return
            self.searching = False
            if isinstance(box[0], Exception):
                self.note.set('Could not look for servers: %s' % box[0])
                return
            self._found(*box[0])
        t = threading.Thread(target=work)
        t.daemon = True
        t.start()
        done()

    def _found(self, servers, mase):
        seen, keep = set(), []
        for s in servers:                                    # the same server twice (a copy): the first one is used
            key = (s['title'], tuple(s['levels']))
            if key not in seen:
                seen.add(key)
                keep.append(s)
        self.servers = keep
        self.mase = mase
        self.mase_var.set(mase or 'not found')
        if mase:
            self.pm['mase'] = os.path.dirname(mase)          # always the same one: one login for every map
            if not self.player.get():
                self.player.set((privmatch.players(mase) or [''])[0])
        self.lb.delete(0, 'end')
        for s in self.servers:
            self.lb.insert('end', '%s   (%s)' % (s['dir'], s['title']))
        self.pm['servers'] = [s['dir'] for s in self.servers]
        self.app._save_settings()
        if self.servers:
            self.setup.pack_forget()
        else:
            self.setup.pack(side='top', fill='x', before=self.tv.master)
        self.fill()

    def add_folder(self):
        p = filedialog.askdirectory(title='Choose the server folder (with %s)' % privmatch.SERVER_EXE, parent=self.d)
        if not p:
            return
        try:
            found = privmatch.find_server(os.path.normpath(p))['dir']
        except privmatch.MatchError as ex:
            messagebox.showinfo(TITLE, str(ex), parent=self.d)
            return
        self.search(add=found)

    def pick_mase(self):
        p = filedialog.askdirectory(title='Choose the folder with mase_bc2.exe', parent=self.d)
        if not p:
            return
        m = privmatch.find_mase(os.path.normpath(p))
        if not m:
            messagebox.showinfo(TITLE, 'There is no mase_bc2.exe in that folder.', parent=self.d)
            return
        self.pm['mase'], self.mase = os.path.dirname(m), m
        self.mase_var.set(m)

    # -------------------------------------------------------------- the map list
    def fill(self):
        tv = self.tv
        sel = self.chosen()
        last = (sel[0]['dir'], sel[1]['level']) if sel else (self.pm.get('server_dir'), self.pm.get('level'))
        tv.delete(*tv.get_children())
        self.rows = {}
        every, pick = self.show.get() == ALL, None
        for s in self.servers:
            rows = []
            for m in s['maps']:
                own = m['bots']
                px = not own and self.px_on.get()
                if not every and not (own or m['mode'] == 'CONQUEST'):
                    continue
                bots = 'on the other team' if own else ('both teams' if px and m['mode'] == 'CONQUEST' else
                                                        'both teams (experimental)' if px else '')
                rows.append((m['name'].lower(), m['mode'], m, bots))
            if not rows:
                continue
            g = tv.insert('', 'end', text='%s (%d)' % (s['title'], len(rows)), open=True)
            for _n, _m, m, bots in sorted(rows, key=lambda x: x[:2]):
                iid = tv.insert(g, 'end', text=m['name'], tags=() if m['client'] else ('off',),
                                values=(m['mode'].title() if m['mode'] in ('CONQUEST', 'RUSH') else
                                        {'SQRUSH': 'Squad Rush', 'SQDM': 'Squad DM'}.get(m['mode'], m['mode']),
                                        bots if m['client'] else 'needs the client pack'))
                self.rows[iid] = (s, m)
                if (s['dir'], m['level']) == last or (pick is None and m['client'] and m['level'].lower() == 'mp_001'):
                    pick = iid
        if pick:
            tv.selection_set(pick)
            tv.see(pick)
        self.on_select()

    def chosen(self):
        sel = self.tv.selection()
        return self.rows.get(sel[0]) if sel else None

    def on_select(self, _e=None):
        c = self.chosen()
        if self.match:
            return
        self.btn_play.state(['!disabled'] if c else ['disabled'])
        if not c:
            self.note.set('' if self.servers else 'With a server, every normal map is listed here.')
            return
        s, m = c
        self.mode.set(m['mode'])
        self.team.set(str(m['bot_team']))
        progs = ['%s  (%s)' % (n, privmatch.server_version(os.path.join(s['dir'], n))) for n in s['programs']]
        self.prog_box['values'] = progs
        want = (self.pm.get('programs') or {}).get(s['dir'])
        self.prog.set(([p for p in progs if want and p.startswith(want + ' ')] or progs or [''])[0])
        if not m['client']:
            self.note.set("Your game does not have this map yet. It comes with Napisal's client pack (Advanced, File "
                          "Library).")
        elif m['bots']:
            self.note.set('This map has its own bots, all on the other team. Workbench keeps you off their team.')
        elif not self.px_on.get():
            self.note.set('No bots: you have the map to yourself.')
        elif m['mode'] != 'CONQUEST':
            self.note.set('Bots by Project Phoenix. They fully support only Conquest so far.')
        else:
            self.note.set('Bots by Project Phoenix. %s If the game pulls you back while you move, use fewer bots.' % (
                'They know this map.' if self.knows(s, m) else 'They do not know this map yet: learning it takes a few '
                'minutes, once.'))

    def knows(self, s, m):
        if s['dir'] not in self.known:
            self.known[s['dir']] = phoenix.learned(phoenix.folder(self.tools), s['dir'])
        return m['level'].lower() in self.known[s['dir']]

    # -------------------------------------------------------------- playing
    def play(self):
        c = self.chosen()
        if not c or self.match:
            return
        s, m = c
        if not m['client']:
            messagebox.showinfo(TITLE, "Your game does not have this map, so it could not join. It comes with Napisal's "
                                'client pack (Advanced, File Library).', parent=self.d)
            return
        if not self.mase:
            messagebox.showinfo(TITLE, 'The emulator (mase_bc2.exe) was not found. Get it from Advanced, File Library.',
                                parent=self.d)
            return
        hook = privmatch.find_zapeth_hook(os.path.dirname(self.mase), os.path.dirname(os.path.dirname(self.mase)),
                                          *[x['dir'] for x in self.servers])
        if not hook:
            messagebox.showinfo(TITLE, 'The emulator\'s dinput8.dll (about 37 KB) was not found next to it.',
                                parent=self.d)
            return
        player = self.player.get().strip()
        if not privmatch.valid_player(player):
            messagebox.showinfo(TITLE, 'Type a player name first (top right): 3 to 16 letters or numbers, no spaces.',
                                parent=self.d)
            return
        self.pm['login'] = self.password.get().strip()
        if not re.match(r'^[A-Za-z0-9_-]{3,16}$', self.pm['login']):
            messagebox.showinfo(TITLE, 'The password (under Advanced) needs 3 to 16 letters or numbers, no spaces.',
                                parent=self.d)
            return
        use_px = self.px_on.get() and not m['bots']
        if use_px and not phoenix.installed(self.tools):
            self.get_phoenix()                                # comes back here when it is there
            return
        learn = False
        if use_px and not self.knows(s, m) and s['dir'] + m['level'] not in self.asked:
            a = messagebox.askyesnocancel(
                TITLE, 'The bots do not know %s yet. While they learn it, the match lags badly.\n\nLet them learn it '
                'first? It takes about 4 minutes, only once for each map. Your match then starts by itself.\n\n'
                'Yes: learn first (recommended)\nNo: play now' % m['name'], parent=self.d)
            if a is None:
                return
            learn = a
            self.asked.add(s['dir'] + m['level'])
        program = self.prog.get().split('  (')[0] or privmatch.SERVER_EXE
        diff = phoenix.DIFFICULTY.index(self.px_diff.get()) + 1
        self.pm.setdefault('programs', {})[s['dir']] = program
        self.pm.update({'player': player, 'server_dir': s['dir'], 'level': m['level'], 'unlock_all': self.unlock.get(),
                        'phoenix_default': self.px_on.get(), 'phoenix_bots': int(self.px_bots.get()),
                        'phoenix_difficulty': diff, 'ammo': self.ammo.get(), 'instant': self.instant.get(),
                        'health': HEALTH.index(self.health.get()), 'join': self.join.get(), 'show_all': self.show.get() == ALL,
                        'last': {'server_dir': s['dir'], 'instance': s['instance'], 'mase': self.mase,
                                 'rcon': s['rcon'][0]}})
        self.app._save_settings()
        match = privmatch.Match(self.exe, s, program, self.mase, hook, m['level'], self.mode.get() or m['mode'],
                                m['bots'], bot_team=int(self.team.get()), unlock_all=self.unlock.get(),
                                log=lambda t: self.app.q.put(('log', t)), account=(player, self.pm['login']),
                                instant_spawn=self.instant.get(), unlimited_ammo=self.ammo.get(),
                                health=HEALTH.index(self.health.get()), join=self.join.get(),
                                phoenix={'dir': phoenix.folder(self.tools), 'bots': 1 if learn else int(self.px_bots.get()),
                                         'difficulty': diff, 'learn': learn} if use_px else None)
        self.status.set('Starting...')
        self.d.update_idletasks()
        try:
            match.start(start_game=not learn)
        except Exception as ex:
            if match.running:                                 # nothing was changed if it never got that far
                try:
                    match.stop()
                except Exception:
                    pass
            self.status.set('')
            self.app.log('Private Match: could not start: %s' % ex)
            messagebox.showerror(TITLE, 'The match could not start:\n%s' % ex, parent=self.d)
            return
        self.match, self.preparing = match, learn
        self.btn_play.state(['disabled'])
        self.btn_stop.state(['!disabled'])
        self.label, self.playing = m['name'], self.tv.selection()[0]
        if learn:
            self.note.set('The bots are learning %s. You can leave this alone; the game starts when they are done. The black '
                          'windows belong to it.' % m['name'])
            self.watch()
            return
        join = 'open the server list and join "%s".' % privmatch.SERVER_NAME
        if match.signs_in and match.join:
            self.note.set('The game signs in as %s and should go straight into the match. If it stays in the menu, %s'
                          % (player, join))
        elif match.signs_in:
            self.note.set('The game signs in by itself as %s. Then %s' % (player, join))
        else:
            self.note.set('In the game, sign in as  %s  with password  %s . Then %s' % (player, self.pm['login'], join))
        self.watch()

    def get_phoenix(self):
        if not messagebox.askyesno(
                TITLE, 'The bots come from Project Phoenix, a separate free program for noncommercial use. Download '
                'version %s (about 2 MB) from its author\'s GitHub page now?\n\n%s\n\nIt adds bots by loading itself into '
                'the running server, which some antivirus programs object to. Workbench only runs the version it was '
                'made for.\n\nWith No you can still play: untick "Bots on both teams".'
                % (phoenix.VERSION, phoenix.PAGE), parent=self.d):
            return

        def work():
            try:
                return phoenix.install(self.tools, updater.download, lambda g, t: self.app._progress(g, t))
            except Exception as ex:
                return ex

        def done(res):
            self.app.status_var.set('Ready')
            if self.d.winfo_exists():
                self.status.set('')
            if isinstance(res, Exception):
                self.app.log('Private Match: Project Phoenix could not be installed: %s' % res)
                messagebox.showerror(TITLE, 'Project Phoenix could not be installed:\n%s' % res,
                                     parent=self.d if self.d.winfo_exists() else self.app.root)
                return
            self.app.log('Private Match: Project Phoenix %s is in %s.' % (phoenix.VERSION, res))
            if self.d.winfo_exists():
                self.play()
        self.status.set('Getting the bots...')
        self.app._run('Downloading Project Phoenix...', work, done)

    def watch(self):
        mt = self.match
        if not mt or not self.d.winfo_exists():
            return
        if not mt.alive():
            self.stop()
            return
        if self.preparing:
            step, pct = mt.learning()
            if step == 'done':
                self.known.clear()
                self.stop()
                self.status.set('The bots know %s now. Starting your match...' % self.label)
                if self.tv.exists(self.playing):              # in case another map was clicked meanwhile
                    self.tv.selection_set(self.playing)
                self.d.after(2500, self.play)
                return
            self.status.set('Learning %s: %s' % (self.label, mt.phoenix_state if mt.phoenix_state.startswith('no bots') else
                                                 {'start': 'starting...', 'check': 'step 2 of 2, about 2 minutes'}.get(
                                                     step, 'step 1 of 2, %s%%' % pct)))
            self.d.after(2000, self.watch)
            return
        extra = mt.phoenix_state if mt.phoenix else (
            'moved you off the bot team' if mt.guard and mt.guard.moved else 'bots are in the map' if mt.bots else '')
        self.status.set('Running: %s%s' % (self.label, ' - ' + extra if extra else ''))
        self.d.after(2000, self.watch)

    def stop(self):
        mt, self.match = self.match, None
        was, self.preparing = self.preparing, False
        self.known.clear()
        if mt:
            try:
                mt.stop()
            except Exception as ex:
                self.app.log('Private Match: stopping: %s' % ex)
        if self.d.winfo_exists():
            self.btn_stop.state(['disabled'])
            self.on_select()
            self.status.set('Stopped. The bots had not finished learning.' if was else
                            'Stopped. Your game is back as it was.')

    def close(self):
        if self.match:
            if not messagebox.askyesno(TITLE, 'Stop the match (server, emulator and game) and close?', parent=self.d):
                return
            self.stop()
        self.app._pm_window = None
        self.d.destroy()

    # -------------------------------------------------------------- the server download
    def download_server(self):
        """Bc2emu V09: from the user's own research archive if it is there, else from its author's page."""
        full = privmatch.FULL_SERVER
        base = filedialog.askdirectory(title='Where should the folder "%s" go? (about 1 GB while unpacking)'
                                       % full['folder'], parent=self.d)
        if not base:
            return
        base = os.path.normpath(base)
        if os.path.exists(os.path.join(base, full['folder'])):
            messagebox.showinfo(TITLE, '%s is already there. Use "I Have One..." to choose it.'
                                % os.path.join(base, full['folder']), parent=self.d)
            return
        rar = os.path.join(base, 'Bc2emu_V09.rar')

        def work():
            try:
                if not (os.path.isfile(rar) and phoenix.sha256(rar) == full['sha256']):
                    self._fetch_server(rar)
                out = privmatch.unpack_server(rar, base, full['folder'])
                os.remove(rar)
                return out
            except Exception as ex:
                return ex

        def done(res):
            self.app.status_var.set('Ready')
            if self.d.winfo_exists():
                self.status.set('')
            if isinstance(res, Exception):
                self.app.log('Private Match: the server download did not finish: %s' % res)
                messagebox.showerror(TITLE, 'The server could not be set up:\n%s\n\nIts page: %s' % (res, full['page']),
                                     parent=self.d if self.d.winfo_exists() else self.app.root)
                return
            self.app.log('Private Match: the server is in %s.' % res)
            if self.d.winfo_exists():
                self.search(add=res)
        self.status.set('Getting the server; this takes a few minutes...')
        self.app._run('Downloading the server (417 MB)...', work, done)

    def _fetch_server(self, rar):
        full = privmatch.FULL_SERVER
        try:
            c = research.Client(research.get_token())
            owner = c.login()
            e = [x for x in research.packs_index(c, owner) if x.get('id') == full['archive_id']][0]
            research.fetch_pack(c, owner, e, rar, lambda i, n: self.app._progress(i, n))
        except Exception:                                     # no archive: everyone else gets it from its page
            updater.download(full['url'], rar, lambda g, t: self.app._progress(g, t))
        if phoenix.sha256(rar) != full['sha256']:
            os.remove(rar)
            raise privmatch.MatchError('The download is not the file Workbench knows, so it was deleted.')
