"""The Private Match window (Bad Company 2): pick a map, press Play.

Workbench finds the server folders and the emulator by itself and shows all their maps in one list. Folders and other
settings are under Advanced. The work is done by privmatch.py (the match) and phoenix.py (bots on both teams).
"""
import os
import random
import re
import threading
import time

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, font as tkfont
except ImportError:
    import Tkinter as tk
    import ttk
    import tkFont as tkfont
    import tkFileDialog as filedialog
    import tkMessageBox as messagebox

from . import extramaps, holiday, lobby, menufix, napimaps, pathmap, phoenix, privmatch, research, testscript, updater, servermods

TITLE = 'Bad Company Workbench'
WHO = ('Project Phoenix (the original)', 'Arizona (AZ Bots, our version)', 'AZ vs PHX: one team each, with a score')
TICKETS = ('Usual', '100', '200', '300', '400', '500', '1000')
HEALTH = ('Normal', 'Jesus mode', 'God mode', 'Body armor')   # DICE's names (saved by number). Jesus: hits hurt but never kill; god: no
                                                              # damage; ours: half of every hit comes back (Arizona's BodyArmor)
SIDES = ('The server decides', 'Attack', 'Defend', 'Ask in the list')    # by the team's number; 3: two lines a map in the game's list
ORDER = {'Normal maps': 0, "Napisal's maps": 1, "Diesel's bot maps": 2}
BEST, ALL = 'Maps with bots', 'All maps and modes'
MINE, EVERY, ALL_MAPS, ALL_NAM, ALL_NAPI = '*mine', '*every', '*all', '*nam', '*napi'       # the rows whose map is picked in the game
PICK = 'Pick the map in the game'
MODE_ORDER = ('CONQUEST', 'RUSH', 'SQRUSH', 'SQDM')
GAME_START = 40                                          # seconds the game needs to get from its start into a match


class TankBar(tk.Canvas):
    """A tank on its way to the flag, instead of a plain bar: where it is shows how much is done. When nobody can tell,
    it patrols."""
    H = 30

    def __init__(self, parent):
        st = ttk.Style()
        self.fg = st.lookup('TLabel', 'foreground') or '#202020'
        self.hot = st.lookup('TProgressbar', 'background') or '#c8641e'
        tk.Canvas.__init__(self, parent, height=self.H, highlightthickness=0, bd=0,
                           background=st.lookup('TFrame', 'background') or '#f0f0f0')
        self.part, self.x, self.way, self.step, self.job = None, 0.0, 1, 0, None

    def go(self, part):
        self.part = None if part is None else max(0.0, min(part, 1.0))
        if self.job is None:
            self.x, self.way = 0.0, 1
            self.tick()

    def halt(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None

    def tick(self):
        room = max(self.winfo_width() - 84, 50)
        if self.part is None:
            self.x += self.way * 2.0
            if not 0 <= self.x <= room:
                self.x, self.way = min(max(self.x, 0), room), -self.way
        else:
            self.way = 1
            self.x += (self.part * room - self.x) * 0.08      # rolls there, does not jump
        self.step = (self.step + 1) % 8
        self.draw()
        self.job = self.after(40, self.tick)

    def draw(self):
        self.delete('all')
        w, y, x, d = self.winfo_width(), self.H - 4, self.x + 22, self.way
        self.create_line(4, y, w - 4, y, fill=self.fg, dash=(2, 4))
        if self.part is not None:
            self.create_line(4, y, x, y, fill=self.hot, width=3)
        f = w - 24                                            # the flag
        self.create_line(f, y, f, 3, fill=self.fg, width=2)
        s = 2 if self.step < 4 else -1
        self.create_polygon(f + 1, 3, f + 9, 3 + s, f + 17, 3, f + 17, 13, f + 9, 13 + s, f + 1, 13, fill=self.hot)
        up = y - 1 - (self.step // 4)                         # shakes a little
        self.create_polygon(x - 18, y - 7, x - 13, y - 1, x + 13, y - 1, x + 18, y - 7, fill=self.fg)
        for i in range(-10, 11, 5):
            self.create_oval(x + i - 2, y - 6, x + i + 2, y - 2, fill=self['background'], outline='')
        self.create_polygon(x - 17, up - 7, x - 14, up - 12, x + 14, up - 12, x + 17, up - 7, fill=self.hot)
        self.create_polygon(x - 9, up - 12, x - 6, up - 18, x + 6, up - 18, x + 9, up - 12, fill=self.hot)
        self.create_line(x + 6 * d, up - 15, x + 25 * d, up - 16, fill=self.hot, width=3)


class MatchWindow(object):
    def __init__(self, app, exe, settings_folder):
        self.app, self.exe = app, exe
        self.game_dir = os.path.dirname(exe)
        self.tools = os.path.join(settings_folder, 'tools')
        self.pm = app.settings.setdefault('private_match', {})
        self.servers, self.rows, self.match = [], {}, None
        self.known = {}                                       # server folder: maps the bots have learned
        self.asked = set()                                    # maps already asked about (or learned just now)
        self.maps_tried = False
        self.runner = None                                    # the test script that is playing (testscript.Runner)
        self.waiting = None                                  # the map that starts when they are there
        self.begun = None                                     # when the programs of a match were started, until you are in it
        self.mods_ready = False                               # the server has the mods' values (or its own again)
        self.learn_only = self.fetching = self.no_game = self.scripting = False
        self.script_error, self.resume = None, None
        self.searching = False
        self.preparing = False
        self.d = d = tk.Toplevel(app.root)
        app._pm_window = d
        d.title('Private Match - Bad Company 2')
        d.transient(app.root)
        self._clean_up()
        self._build()
        for v in (self.px_on, self.px_bots, self.px_diff, self.px_who, self.unlock, self.ammo, self.instant, self.health, self.join,
                  self.mods_on, self.tickets):
            v.trace('w', self.keep_options)
        self.naps_on.trace('w', lambda *_a: (self.keep_options(), self.fill()))
        h = min(740, d.winfo_screenheight() - 120)          # the buttons stay above the taskbar
        self.d.update_idletasks()                             # room for Advanced beside the map list, not under it?
        self.room = d.winfo_screenwidth() >= 540 + self.adv.winfo_reqwidth() + 60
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
        self.btn_play = ttk.Button(bottom, text='Play', command=self.play_clicked)
        self.btn_play.pack(side='right')
        self.btn_stop = ttk.Button(bottom, text='Stop', command=self.stop_clicked)
        self.btn_stop.pack(side='right', padx=(0, 6))
        self.btn_stop.state(['disabled'])
        self.btn_adv = ttk.Button(bottom, text='Advanced...', command=self.toggle_advanced)
        self.btn_adv.pack(side='right', padx=(0, 6))
        if phoenix.has_arizona():
            ttk.Button(bottom, text='Dog Tags...', command=lambda: TagsWindow(self)).pack(side='left')
            ttk.Button(bottom, text='Bot Paths...', command=self.paths).pack(side='left', padx=(6, 0))
            self.btn_bots = ttk.Button(bottom, text='Bots...', command=lambda: BotsWindow(self))
            self.btn_bots.pack(side='left', padx=(6, 0))
            if self.app.settings.get('check_updates', True):
                self.look_for_bots()
        ttk.Label(f, textvariable=self.status, wraplength=680, justify='left').pack(side='bottom', anchor='w', pady=(6, 0))
        self.bar = TankBar(f)                                 # shown only while a match gets ready (MrMagoo's idea)
        self.bar_at, self.news = None, ''
        main = ttk.Frame(f)                                   # the maps on the left, Advanced beside them, from top to bottom
        main.pack(fill='both', expand=True)
        self.left = ttk.Frame(main)
        self.left.pack(side='left', fill='both', expand=True)
        self.adv = ttk.Frame(main)
        f = self.left
        self.mase = None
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
        ttk.Combobox(opts, textvariable=self.px_bots, values=[str(n) for n in range(1, 21)], width=3,
                     state='readonly').pack(side='left')
        ttk.Label(opts, text='Skill:').pack(side='left', padx=(12, 2))
        ttk.Combobox(opts, textvariable=self.px_diff, values=phoenix.DIFFICULTY, width=8, state='readonly'
                     ).pack(side='left')
        ttk.Button(opts, text='Tune...', width=8, command=lambda: TunerWindow(self)).pack(side='left', padx=(6, 0))
        self.unlock = tk.BooleanVar(value=pm.get('unlock_all', True))
        ttk.Checkbutton(opts, text='Unlock everything', variable=self.unlock).pack(side='left', padx=(16, 0))

        ttk.Label(f, text='Choose a map and press Play.', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        ttk.Label(f, text='An offline match on this PC. Workbench starts everything it needs, and puts your game back as it '
                  'was when you press Stop. The bots are a work in progress.', style='Hint.TLabel', wraplength=660, justify='left').pack(anchor='w')
        top = ttk.Frame(f)
        top.pack(fill='x', pady=(8, 4))
        ttk.Label(top, text='Show:').pack(side='left')
        self.show = tk.StringVar(value=ALL if pm.get('show_all') else BEST)
        cb = ttk.Combobox(top, textvariable=self.show, values=(BEST, ALL), width=20, state='readonly')
        cb.pack(side='left', padx=4)
        cb.bind('<<ComboboxSelected>>', lambda e: self.fill())
        self.player = tk.StringVar(value=pm.get('player', ''))
        ttk.Label(top, text='Your player name:').pack(side='left', padx=(24, 4))
        ttk.Entry(top, textvariable=self.player, width=17).pack(side='left')
        self.box = box = self.app._scrolled_box(f)
        self.tv = tv = ttk.Treeview(box, columns=('mode', 'bots'), selectmode='browse', height=6)
        for c, t, w in (('#0', 'Map', 330), ('mode', 'Mode', 110), ('bots', 'Bots', 170)):
            tv.heading(c, text=t)
            tv.column(c, width=w, stretch=(c == '#0'))
        tv.tag_configure('off', foreground='#808080')
        self.app._add_scrollbars(box, tv)
        bar = box.grid_slaves(row=1, column=0)[0]             # the lower bar only when there is something to scroll

        def across(first, last):
            bar.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                bar.grid_remove()
            else:
                bar.grid()
        tv.configure(xscrollcommand=across)
        box.pack(fill='both', expand=True)
        tv.bind('<<TreeviewSelect>>', self.on_select)
        tv.bind('<Double-1>', lambda e: self.play_clicked() if self.chosen() and tv.identify_row(e.y) == tv.selection()[0]
                else None)
        tv.bind('<Button-3>', self.star_menu)
        # shown only when there is no server yet
        self.setup = ttk.Frame(f, padding=(0, 8))
        ttk.Label(self.setup, text='Workbench needs a server for this, and found none on this PC.',
                  font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        row = ttk.Frame(self.setup)
        row.pack(anchor='w', pady=(4, 0))
        ttk.Button(row, text='Download It (417 MB)...', command=self.download_server).pack(side='left')
        ttk.Button(row, text='I Have One...', command=self.add_folder).pack(side='left', padx=(6, 0))

    def _build_advanced(self):
        """Three groups, all on the same three columns: what is played, what it runs on, and the other windows."""
        a, pm = self.adv, self.pm
        small = a.winfo_screenheight() < 900
        gap = 6 if small else 10

        def group(title):
            g = ttk.LabelFrame(a, text=title, padding=(10, 4, 10, gap))
            g.pack(fill='x', pady=(0, gap))
            g.columnconfigure(0, minsize=self.label_width)
            g.columnconfigure(1, weight=1)
            return g

        def label(g, row, text, **kw):
            ttk.Label(g, text=text).grid(row=row, column=0, sticky=kw.pop('sticky', 'w'), pady=3, padx=(0, 8), **kw)

        def ticks(g, row, left, right=None):
            box = ttk.Frame(g)
            box.grid(row=row, column=0, columnspan=3, sticky='ew', pady=2)
            box.columnconfigure((0, 1), weight=1, uniform='ticks')
            for col, one in enumerate((left, right)):
                if one:
                    ttk.Checkbutton(box, text=one[0], variable=one[1], **({'command': one[2]} if len(one) > 2 else {})
                                    ).grid(row=0, column=col, sticky='w', columnspan=1 if right else 2)

        self.label_width = tkfont.Font(font='TkDefaultFont').measure('Server program:') + 14

        # what is played
        g = group('Match')
        self.px_who = tk.StringVar(value=WHO[0 if not phoenix.has_arizona() else 2 if pm.get('phoenix_versus') else
                                             0 if pm.get('phoenix_original') else 1])
        self.who_box = None
        label(g, 0, 'Bots:')
        if phoenix.has_arizona():
            self.who_box = ttk.Combobox(g, textvariable=self.px_who, values=[WHO[1], WHO[0], WHO[2]], width=38, state='readonly')
            self.who_box.grid(row=0, column=1, columnspan=2, sticky='ew', pady=3)
            self.name_bots()
        else:
            ttk.Label(g, text='Project Phoenix. Our version, Arizona, comes with the GitHub download.', style='Hint.TLabel'
                      ).grid(row=0, column=1, columnspan=2, sticky='w')
        self.health = tk.StringVar(value=HEALTH[pm.get('health', 0)])
        label(g, 1, 'Health:')
        r = ttk.Frame(g)
        r.grid(row=1, column=1, columnspan=2, sticky='ew', pady=3)
        ttk.Combobox(r, textvariable=self.health, values=[HEALTH[i] for i in ((0, 3, 1, 2) if phoenix.has_arizona() else (0, 1, 2))],
                     width=14, state='readonly').pack(side='left')
        self.side = tk.StringVar(value=SIDES[pm.get('side', 0)])
        ttk.Combobox(r, textvariable=self.side, values=SIDES, width=16, state='readonly').pack(side='right')
        ttk.Label(r, text='Your side in Rush:').pack(side='right', padx=(12, 6))
        self.mode = tk.StringVar(value='')
        self.team = tk.StringVar(value='2')
        label(g, 2, 'Mode:')
        r = ttk.Frame(g)
        r.grid(row=2, column=1, columnspan=2, sticky='ew', pady=3)
        ttk.Combobox(r, textvariable=self.mode, values=privmatch.MODES, width=14, state='readonly').pack(side='left')
        ttk.Combobox(r, textvariable=self.team, values=('2', '1'), width=3, state='readonly').pack(side='right')
        ttk.Label(r, text="The map's own bots play on team:").pack(side='right', padx=(12, 6))
        self.tickets = tk.StringVar(value=str(pm.get('tickets') or TICKETS[0]))
        label(g, 3, 'Tickets:')
        r = ttk.Frame(g)
        r.grid(row=3, column=1, columnspan=2, sticky='ew', pady=3)
        ttk.Combobox(r, textvariable=self.tickets, values=TICKETS, width=14).pack(side='left')
        ttk.Label(r, text='Pick or type 10 to 5000. Usual: Conquest 200, Rush 100.', style='Hint.TLabel').pack(side='left', padx=(8, 0))
        self.ammo = tk.BooleanVar(value=pm.get('ammo', False))
        self.instant = tk.BooleanVar(value=pm.get('instant', False))
        self.mods_on = tk.BooleanVar(value=pm.get('mods_count', True))
        self.join = tk.BooleanVar(value=False)
        ticks(g, 4, ('Unlimited ammo' + (' for your side' if phoenix.has_arizona() else ''), self.ammo), ('Instant respawn', self.instant))
        self.naps_on = tk.BooleanVar(value=pm.get('naps_listed', True))
        ticks(g, 5, ('My mods count in matches', self.mods_on), ("Napisal's maps in the game's list", self.naps_on))    # (self.join: the game's launch option for it does nothing)

        # what it runs on
        g = group('Server')
        label(g, 0, 'Server folders:', sticky='nw')
        self.lb = tk.Listbox(g, height=2 if small else 3, exportselection=False, width=44)
        try:
            self.lb.configure(bg=self.app.logbox.cget('bg'), fg=self.app.logbox.cget('fg'))
        except Exception:
            pass
        self.lb.grid(row=0, column=1, sticky='nsew', pady=3)
        side = ttk.Frame(g)
        side.grid(row=0, column=2, sticky='new', padx=(8, 0), pady=2)
        ttk.Button(side, text='Add...', command=self.add_folder).pack(fill='x')
        ttk.Button(side, text='Search Again', command=self.search).pack(fill='x', pady=(4, 0))
        self.mase_var = tk.StringVar(value='')
        self.prog = tk.StringVar(value='')
        label(g, 1, 'Emulator:')
        ttk.Entry(g, textvariable=self.mase_var, state='readonly').grid(row=1, column=1, sticky='ew', pady=3)
        ttk.Button(g, text='Change...', command=self.pick_mase).grid(row=1, column=2, sticky='ew', padx=(8, 0), pady=2)
        label(g, 2, 'Server program:')
        self.prog_box = ttk.Combobox(g, textvariable=self.prog, state='readonly')
        self.prog_box.grid(row=2, column=1, sticky='ew', pady=3)
        ttk.Button(g, text='File Library...', command=lambda: self.app._get_server_files(
            self.d, lambda e, folder: self.search(add=folder))).grid(row=2, column=2, sticky='ew', padx=(8, 0), pady=2)
        if not pm.get('login'):                               # for the emulator on this PC only, so short to type
            pm['login'] = 'play%04d' % random.SystemRandom().randrange(10000)
        self.password = tk.StringVar(value=pm['login'])
        label(g, 3, 'Password:')
        r = ttk.Frame(g)
        r.grid(row=3, column=1, columnspan=2, sticky='w', pady=3)
        ttk.Entry(r, textvariable=self.password, width=17).pack(side='left')
        ttk.Label(r, text='for this PC only', style='Hint.TLabel').pack(side='left', padx=(8, 0))
        self.clan = tk.StringVar(value=pm.get('clan', ''))
        if phoenix.has_arizona():                             # shown before the name on the scoreboard
            ttk.Entry(r, textvariable=self.clan, width=9).pack(side='right')
            ttk.Label(r, text='Clan tag:').pack(side='right', padx=(12, 4))
        self.autoclose = tk.BooleanVar(value=pm.get('autoclose', True))
        ticks(g, 4, ('Close the server and emulator when I quit', self.autoclose, self.keep_ticks))
        self.sendlogs = tk.BooleanVar(value=bool(pm.get('sendlogs', False) and research.find_gh()))
        if research.find_gh():                                # only with an own research archive
            ticks(g, 5, ('After each match, send its logs to Claude (your private archive)', self.sendlogs, self.test_send))

        # the other windows
        g = group('More')
        g.columnconfigure(0, minsize=0)
        g.columnconfigure((0, 1, 2, 3), weight=1, uniform='more')
        for col, (text, what) in enumerate((('Match Rules...', lambda: RulesWindow(self)), ("Napisal's Maps...", self.napisal),
                                            ('Server List Fix...', self.fix_list), ('Test Script...', lambda: ScriptWindow(self)))):
            ttk.Button(g, text=text, command=what).grid(row=0, column=col, sticky='ew', padx=(0 if not col else 3, 0 if col == 3 else 3), pady=2)

    def paths(self):
        """A map from above to draw on: where the bots should walk and drive, stay out, and snipe (pathmap)."""
        old = getattr(self, 'paths_window', None)
        if old and old.d.winfo_exists():
            old.d.lift()
            return
        c = self.chosen()
        level = self.match.level if self.match else c[1]['level'] if c else None
        first = [c[0]['dir']] if c else []
        self.paths_window = pathmap.PathWindow(self.d, [os.path.join(d, 'PhoenixNavcache') for d in first + [
            s['dir'] for s in self.servers if s['dir'] not in first]], level, send=lambda what, text, then: self.app.send_match_logs(
                what, [('Drawn bot paths', text)], then))

    def napisal(self):
        """Napisal's maps into the game, from the user's copy of his ModPack v5 (napimaps), or out again."""
        app = self.app
        if not app.mods:
            messagebox.showinfo(TITLE, 'Open the game folder first (Open Game Folder).', parent=self.d)
            return
        if self.match:
            messagebox.showinfo(TITLE, 'Stop the match first: the game is using its files.', parent=self.d)
            return
        NapisalWindow(self)

    def napisal_done(self, game, text):
        self.app.log('Private Match: ' + text)
        self.app.load_game(game)
        if self.d.winfo_exists():
            self.status.set(text)
            self.d.after(3000, lambda: self.d.winfo_exists() and self.search())

    def fix_list(self):
        """The game's own server list: search by itself, clearer colors (menufix makes the mod from the game's file)."""
        import tempfile
        app = self.app
        if not app.mods:
            messagebox.showinfo(TITLE, 'Open the game folder first (Open Game Folder).', parent=self.d)
        elif self.match:
            messagebox.showinfo(TITLE, 'Stop the match first: the game is using its menu files.', parent=self.d)
        elif menufix.installed(app.mods) and not menufix.outdated(app.mods):
            messagebox.showinfo(TITLE, 'It is installed. You can switch it off or delete it in the Mods list ("%s").' % menufix.NAME, parent=self.d)
        else:
            try:
                path = menufix.make(app.mods, tempfile.gettempdir())
                old = [m['package'] for m in app.mods.installed if m['name'] == menufix.NAME]
                if old:
                    app._update_mod(old[0], path)             # it was asked already
                else:
                    app.install_mod(path)
            except Exception as ex:
                messagebox.showerror(TITLE, str(ex), parent=self.d)

    def toggle_advanced(self):
        d, shown = self.d, self.adv.winfo_ismapped()
        if self.room and d.state() == 'normal':               # as much wider as it needs, and back
            d.update_idletasks()
            more = self.adv.winfo_reqwidth() + 16
            wide = d.winfo_screenwidth() - 16
            w = 700 if shown else min(wide, d.winfo_width() + more)
            high = d.winfo_height() if shown else max(d.winfo_height(), min(740, d.winfo_screenheight() - 80))
            d.geometry('%dx%d+%d+%d' % (w, high, max(0, min(d.winfo_x() - (w - d.winfo_width()) // 2, d.winfo_screenwidth() - w - 16)),
                                        min(d.winfo_y(), max(0, d.winfo_screenheight() - high - 75))))
        if shown:
            self.adv.pack_forget()
            if not self.left.winfo_ismapped():
                self.left.pack(side='left', fill='both', expand=True)
            self.btn_adv.configure(text='Advanced...')
        elif self.room:
            self.adv.pack(side='right', fill='y', padx=(16, 0), before=self.left)
        else:                                                 # a small screen: in the place of the maps
            self.left.pack_forget()
            self.adv.pack(fill='both', expand=True)
            self.btn_adv.configure(text='Back')

    # -------------------------------------------------------------- finding servers
    def _clean_up(self):
        """A match that was cut off (Workbench closed): put everything back without asking."""
        last = self.pm.get('last') or {}
        if not privmatch.leftover(self.game_dir) or privmatch.already_running(last.get('rcon', 48888)):
            return
        try:
            privmatch.restore_all(self.game_dir, last.get('server_dir') or self.pm.get('server_dir'),
                                  last.get('instance'), last.get('mase'))
            for folder, instance in last.get('more') or []:
                privmatch.restore_all(self.game_dir, folder, instance, last.get('mase'))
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
        box, manager = [], self.app.mods

        def work():
            out = []
            try:
                names, numbers = (extramaps.names(manager), extramaps.versions(manager)) if manager else ({}, {})
                for p in privmatch.discover(known=known):
                    try:
                        if manager and extramaps.server_sync(p, manager):
                            self.app.q.put(('log', 'Private Match: the server in %s has the same extra maps as your game now.' % p))
                    except Exception as ex:                    # the server goes on without them
                        self.app.q.put(('log', 'Private Match: the extra maps did not go into the server in %s (%s).' % (p, ex)))
                    try:
                        sv = privmatch.find_server(p)
                    except (privmatch.MatchError, IOError, OSError):
                        continue
                    sv['title'] = privmatch.server_title(sv)
                    sv['maps'] = [privmatch.map_info(l, sv['ai'], names) for l in sv['levels']]
                    for m in sv['maps']:
                        m['client'] = privmatch.client_has(self.app.index.root, m['level'])
                        m['version'] = numbers.get(m['level'].lower())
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
            if s['title'] == 'Normal maps' and self.fill_every(s, last):
                pick = self.every_row
            if s['title'] in ('Normal maps', "Napisal's maps"):
                pick = self.fill_browser(s, last) or pick
            if s['title'] == 'Normal maps' and self.fill_mine(s, last):
                pick = self.mine_row
            if not rows:
                continue
            g = tv.insert('', 'end', text='%s (%d)' % (s['title'], len(rows)), open=True)
            for _n, _m, m, bots in sorted(rows, key=lambda x: x[:2]):
                iid = tv.insert(g, 'end', text=('\u2605 ' if m['level'].lower() in self.mine() else '') + m['name'], tags=() if m['client'] else ('off',),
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

    def modes(self):
        """The game's own list is long: without the squad modes, unless all modes are shown here too."""
        return MODE_ORDER if self.show.get() == ALL else MODE_ORDER[:2]

    def fill_browser(self, s, last):
        """The rows that put every map in the game's own server list."""
        pick, napi = None, s['title'] != 'Normal maps'
        normal = set(m['level'].lower() for x in self.servers if x['title'] == 'Normal maps' for m in x['maps'])
        for level, start, nam, name in ((ALL_NAPI, '', False, "All of Napisal's own maps"),) if napi else (
                (ALL_MAPS, 'mp_001', False, 'All normal maps'), (ALL_NAM, 'nam_mp_002cq', True, 'All Vietnam maps')):
            maps = [m for m in s['maps'] if m['mode'] in self.modes() and
                    m['level'].lower().startswith('nam_mp_') == nam and
                    (m['level'].lower() not in normal if napi else not m['bots'])]
            total, maps = len(maps), [m for m in maps if m['client']]
            if len(maps) < 2:
                if napi and total > 1:
                    i = self.tv.insert(self.browser_row(), 'end', text='%s (%d)' % (name, total), tags=('off',),
                                       values=('all modes', 'needs the client pack'))
                    self.rows[i] = (s, {'level': level, 'name': name, 'mode': 'CONQUEST', 'bots': False, 'bot_team': 2,
                                        'client': False, 'maps': [], 'entries': []})
                continue
            maps.sort(key=lambda m: (MODE_ORDER.index(m['mode']), m['name']))
            entries = [e for m in maps for e in lobby.lines(m)]
            m = {'level': level, 'start': start if any(x['level'].lower() == start for x in maps) else maps[0]['level'],
                 'name': '%s (%d)' % (name, len(maps)), 'mode': 'CONQUEST', 'bots': False, 'bot_team': 2, 'client': True,
                 'entries': entries, 'maps': maps, 'own': napi}
            i = self.tv.insert(self.browser_row(), 'end', text=m['name'], values=(
                'all modes', "Napisal's own" if napi else 'both teams' if self.px_on.get() else ''))
            self.rows[i] = (s, m)
            if (s['dir'], level) == last:
                pick = i
        return pick

    def mine(self):
        return set(self.pm.get('my_maps') or [])

    def star(self, *_e):
        """The map that is selected goes on the list of your own maps, or off it."""
        c = self.chosen()
        if not c or self.match or c[1]['level'].startswith('*'):
            return
        mine, level = self.mine(), c[1]['level'].lower()
        mine.symmetric_difference_update([level])
        self.pm['my_maps'] = sorted(mine)
        self.app._save_settings()
        self.fill()

    def star_menu(self, e):
        row = self.tv.identify_row(e.y)
        if not row or row not in self.rows or self.match or self.rows[row][1]['level'].startswith('*'):
            return
        self.tv.selection_set(row)
        menu = tk.Menu(self.d, tearoff=0)
        menu.add_command(label='Take off My Maps' if self.rows[row][1]['level'].lower() in self.mine() else 'Add to My Maps', command=self.star)
        menu.tk_popup(e.x_root, e.y_root)

    def fill_mine(self, s, last):
        """One row for the maps with a star, whatever mode they have. True: it was chosen last time."""
        mine, maps, have = self.mine(), [], set()
        for x in [s] + [x for x in self.servers if x is not s]:
            for m in x['maps']:
                if m['level'].lower() in mine and m['client'] and not m['bots'] and m['level'].lower() not in have:
                    have.add(m['level'].lower())
                    maps.append((x, m))
        self.mine_row = None
        if not maps:
            return False
        maps.sort(key=lambda t: (t[0] is not s, lobby.half(t[1]['level']) == 'VIETNAM', MODE_ORDER.index(t[1]['mode']), t[1]['name']))
        home = maps[0][0]
        start = [m['level'] for x, m in maps if x is home and m['mode'] == 'CONQUEST'] or [maps[0][1]['level']]
        i = self.mine_row = self.tv.insert(self.browser_row(), 0, text='My maps (%d)' % len(maps),
                                           values=('all modes', 'both teams' if self.px_on.get() else ''))
        self.rows[i] = (home, {
            'level': MINE, 'start': start[0], 'name': 'My maps (%d)' % len(maps), 'mode': 'CONQUEST', 'bots': False, 'bot_team': 2,
            'client': True, 'maps': [m for x, m in maps if x is home],
            'homes': [home] + [x for x in self.servers if x is not home and any(y is x for y, m in maps)],
            'entries': [e for x, m in maps for e in lobby.lines(m, x)]})
        return (home['dir'], MINE) == last

    def fill_every(self, s, last):
        """One row for all of them: normal, Vietnam and Napisal's, each on the server that has it. True: it was chosen last time."""
        maps, have = [], set()
        for x in [s] + [x for x in self.servers if x['title'] == "Napisal's maps" and self.naps_on.get()]:
            for m in x['maps']:
                if m['mode'] in self.modes() and m['client'] and m['level'].lower() not in have and not (x is s and m['bots']):
                    have.add(m['level'].lower())
                    maps.append((x, m))
        kinds = [k for k, some in (('normal', [1 for x, m in maps if x is s and lobby.half(m['level']) == 'BC2']),
                                   ('Vietnam', [1 for x, m in maps if lobby.half(m['level']) == 'VIETNAM']),
                                   ("Napisal's", [1 for x, m in maps if x is not s])) if some]
        if len(kinds) < 2:
            return False
        maps.sort(key=lambda t: (t[0] is not s, lobby.half(t[1]['level']) == 'VIETNAM', MODE_ORDER.index(t[1]['mode']), t[1]['name']))
        start = [m['level'] for x, m in maps if x is s and m['level'].lower() == 'mp_001'] or [m['level'] for x, m in maps if x is s]
        homes = [s] + [x for x in self.servers if x is not s and any(y is x for y, m in maps)]
        i = self.every_row = self.tv.insert(self.browser_row(), 0, text='Every map: %s (%d)' % (', '.join(kinds), len(maps)),
                                            values=('all modes', 'both teams' if self.px_on.get() else ''))
        self.rows[i] = (s, {
            'level': EVERY, 'start': start[0], 'name': 'Every map (%d)' % len(maps), 'mode': 'CONQUEST', 'bots': False, 'bot_team': 2,
            'client': True, 'maps': [m for x, m in maps if x is s], 'homes': homes,
            'entries': [e for x, m in maps for e in lobby.lines(m, x)]})
        return (s['dir'], EVERY) == last

    def browser_row(self):
        for i in self.tv.get_children():
            if self.tv.item(i)['text'] == PICK:
                return i
        return self.tv.insert('', 0, text=PICK, open=True)

    def chosen(self):
        sel = self.tv.selection()
        return self.rows.get(sel[0]) if sel else None

    def on_select(self, _e=None):
        c = self.chosen()
        if self.match:
            return
        self.btn_play.state(['!disabled'] if c and not self.fetching else ['disabled'])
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
            self.note.set("Your game does not have this map yet. It comes with Napisal's ModPack v5 (Advanced, "
                          "Napisal's Maps).")
        elif m['bots']:
            self.note.set('This map has its own bots, all on the other team. Workbench keeps you off their team.')
        elif m.get('own'):
            self.note.set('Press Play, then open the server list in the game: Napisal\'s own maps are in it. Join one; the server '
                          'changes to that map first, which takes a few seconds.')
        elif m.get('entries'):
            n = sum(self.knows(s, x) for x in m['maps'])
            if not phoenix.has_maps(phoenix.folder(self.tools)):
                n = len(m['maps'])                            # they come when Play is pressed
            self.note.set('Press Play, then open the server list in the game%s: every map and mode is in it. Join one; the '
                          'server changes to that map first, which takes a few seconds. %s' % (
                              ' (Vietnam menu)' if m['level'] == ALL_NAM else ' (the Vietnam menu shows only the Vietnam maps)' if m['level'] == EVERY
                              else '',
                              'The bots know %s of these maps; the others lag while they learn them.' % (
                                  'all' if n == len(m['maps']) else '%d' % n) if self.px_on.get() and n < len(m['maps'])
                              else 'To play another map, leave the match and join the next one.'))
        elif not self.px_on.get():
            self.note.set('No bots: you have the map to yourself.')
        elif m['mode'] != 'CONQUEST':
            self.note.set('Bots by %s. They are best at Conquest.' % self.bots_by())
        elif int(self.px_bots.get()) > 15:
            self.note.set('More than 15 bots per team is an experiment: the game was made for 32 players.')
        else:
            self.note.set('Bots by %s. %s If the game pulls you back while you move, use fewer bots.' % (
                self.bots_by(), 'They know this map.' if self.knows(s, m) else 'They do not know this map yet: learning it takes a few '
                'minutes, once.'))
        if not self.mine() and m['client'] and not m['level'].startswith('*'):
            self.note.set(self.note.get() + ' Right-click the maps you play to put them on My Maps: one short list for the game.')
        if m.get('version'):                                   # MrMagoo looked for it here
            self.note.set('%s, version %s. %s' % (m['name'], m['version'], self.note.get()))

    def bots_by(self):
        return ('Project Phoenix', 'Arizona, our version of Project Phoenix',
                'Arizona, against a team that plays like Project Phoenix')[self.who()]

    def knows(self, s, m):
        if m.get('entries'):                                  # no learning first: the map is picked later
            return True
        if s['dir'] not in self.known:
            self.known[s['dir']] = phoenix.learned(phoenix.folder(self.tools), s['dir'])
        return m['level'].lower() in self.known[s['dir']]

    # -------------------------------------------------------------- playing
    def test_send(self):
        """The tick box sends a small file straight away, so it is clear whether sending works."""
        self.keep_ticks()
        if self.sendlogs.get():
            self.status.set('Trying to send...')
            self.app.send_match_logs('test', [('Test', 'Sending works.')], self.sent)

    def sent(self, why):
        if self.d.winfo_exists():
            self.status.set('Sending logs works.' if not why else 'The logs could not be sent: %s' % why)

    def keep_ticks(self):
        self.pm.update(autoclose=self.autoclose.get(), sendlogs=self.sendlogs.get())
        self.app._save_settings()

    def keep_options(self, *_a):
        """Every option is saved as soon as it is changed, so closing the window loses nothing."""
        if self.scripting or not self.d.winfo_exists():       # a test script changes some for a while
            return
        self.pm.update({'phoenix_default': self.px_on.get(), 'phoenix_bots': int(self.px_bots.get()),
                        'phoenix_difficulty': phoenix.DIFFICULTY.index(self.px_diff.get()) + 1,
                        'phoenix_original': self.who() == 0 and phoenix.has_arizona(),
                        'phoenix_versus': self.who() == 2, 'unlock_all': self.unlock.get(),
                        'ammo': self.ammo.get(), 'instant': self.instant.get(),
                        'side': SIDES.index(self.side.get()),
                        'health': HEALTH.index(self.health.get()), 'join': self.join.get(), 'mods_count': self.mods_on.get(), 'naps_listed': self.naps_on.get(),
                        'tickets': privmatch.ticket_count(self.tickets.get())})
        self.app._save_settings()
        self.status.set('Saved.' if not self.match else 'Saved. It counts from the next match.')

    def working(self, part=None):
        """The bar: how much is done (0 to 1), or just moving when nobody can tell. Play waits meanwhile."""
        if not self.d.winfo_exists():
            return
        if self.bar_at is None:
            self.bar.pack(side='bottom', fill='x', pady=(6, 0))
            self.btn_play.config(text='Starting...')
            self.btn_play.state(['disabled'])
        self.bar_at = True
        self.bar.go(part)

    def rest(self):
        if self.bar_at is None or not self.d.winfo_exists():
            return
        self.bar.halt()
        self.bar.pack_forget()
        self.bar_at = None
        self.btn_play.config(text='Play')
        self.btn_play.state(['!disabled'] if self.chosen() and not self.match and not self.fetching else ['disabled'])

    def follow(self):
        """While a job in the background gets something ready: its words and its "3 of 12" in this window too."""
        if not self.fetching or not self.d.winfo_exists():
            return
        if self.news:
            self.status.set(self.news)
            m = re.search(r'(\d+) of (\d+)', self.news)
            self.working((int(m.group(1)) - 1) / float(m.group(2)) if m else None)
        else:
            self.working()
        self.d.after(200, self.follow)

    def loading(self, mt):
        """From the start of the programs until you are in the match. None when that is over, else what to say."""
        secs, last = time.time() - self.begun, self.pm.get('loads') or 0
        there = mt.arrived or bool(mt.lobby and mt.lobby.listed)
        if there or self.no_game or secs > max(300, 2 * last) or not mt.account:
            if there:
                self.pm['loads'] = int(secs)                  # the next bar goes by this
                self.app._save_settings()
            self.rest()
            self.begun = None
            return None
        self.working(min(secs / float(last), 0.97) if last else None)
        return 'The game is loading: %d seconds%s. Nothing to click%s.' % (
            secs, ', last time it took %d' % last if last else '', '; pick your map in its server list when it is there' if mt.entries else '')

    def play_clicked(self):
        if not self.runner:
            self.play()

    def stop_clicked(self):
        if self.runner:
            self.runner.finish('stopped by you')
        else:
            self.stop()

    def tell(self, text):
        """Why a match cannot start: a message box, or a line in the script's report."""
        if self.runner:
            self.script_error = text
        else:
            messagebox.showinfo(TITLE, text, parent=self.d)

    def play(self):
        self.resume = None
        c = self.chosen()
        if not c or self.match or self.fetching:              # fetching: it starts by itself in a moment
            return
        s, m = c
        want = self.mode.get()
        if want and want != m['mode'] and not m.get('entries'):
            # another mode is another map file (Harvest Day: ..._cq and ..._gr): the server takes any other map for one that does not go together
            other = [x for x in s['maps'] if x['mode'] == want and x['name'] == m['name'] and x['bots'] == m['bots']]
            if not other:
                self.tell('%s has no %s on this server. Choose another mode under Advanced.' % (m['name'], want.title()))
                return
            m = dict(m, level=other[0]['level'], mode=want, client=other[0]['client'], start=None)
        if not m['client'] and not self.learn_only:
            self.tell("Your game does not have this map, so it could not join. It comes with Napisal's "
                      "ModPack v5 (Advanced, Napisal's Maps).")
            return
        if not self.mase:
            self.tell('The emulator (mase_bc2.exe) was not found. Get it from Advanced, File Library.')
            return
        hook = privmatch.find_zapeth_hook(os.path.dirname(self.mase), os.path.dirname(os.path.dirname(self.mase)),
                                          *[x['dir'] for x in self.servers])
        if not hook:
            self.tell('The emulator\'s dinput8.dll (about 37 KB) was not found next to it.')
            return
        player = self.player.get().strip()
        if not privmatch.valid_player(player):
            self.tell('Type a player name first (top right): 3 to 16 letters or numbers, no spaces.')
            return
        if self.app.mods and menufix.outdated(self.app.mods) and self.pm.get('asked_list_fix') != menufix.VERSION and not self.runner \
                and not self.learn_only:
            self.pm['asked_list_fix'] = menufix.VERSION
            self.app._save_settings()
            if messagebox.askyesno(TITLE, 'There is a new version of the Server List Fix: the chosen server stays lit, brighter colors, and an easier double '
                                   'click. Update it now?', parent=self.d):
                self.fix_list()
                self.status.set('Press Play again when the main window says it is installed.')
                return
        if not self.pm.get('asked_list_fix') and not self.runner and not self.learn_only and self.app.mods \
                and not menufix.installed(self.app.mods):
            self.pm['asked_list_fix'] = True                  # once; the button in Advanced stays
            self.app._save_settings()
            if messagebox.askyesno(TITLE, "One thing first: the game's server list only searches when you click Search, and the chosen server "
                                   'is hard to see. Workbench can fix both with a small mod made from your own menu file.\n\nInstall it now? '
                                   '(You can switch it off in the Mods list.)', parent=self.d):
                self.fix_list()
                self.status.set('Press Play again when the main window says it is installed.')
                return
        self.pm['login'] = self.password.get().strip()
        if not re.match(r'^[A-Za-z0-9_-]{3,16}$', self.pm['login']):
            self.tell('The password (under Advanced) needs 3 to 16 letters or numbers, no spaces.')
            return
        use_px = (self.px_on.get() or self.learn_only) and not m['bots'] and not m.get('own')
        if use_px and not phoenix.installed(self.tools):
            self.get_phoenix()                                # comes back here when it is there
            return
        if use_px and not phoenix.has_maps(phoenix.folder(self.tools)) and not self.maps_tried:
            self.get_maps()                                   # comes back here either way
            return
        learn = False
        if self.runner:                                       # nobody is there to answer
            learn = use_px and not self.knows(s, m)
            if self.learn_only and not learn:
                self.script_error = 'learned'
                return
        elif use_px and not self.knows(s, m) and s['dir'] + m['level'] not in self.asked:
            a = messagebox.askyesnocancel(
                TITLE, 'The bots do not know %s yet. While they learn it, the match lags badly.\n\nLet them learn it '
                'first? It takes about 4 minutes, only once for each map. Your match then starts by itself.\n\n'
                'Yes: learn first (recommended)\nNo: play now' % m['name'], parent=self.d)
            if a is None:
                return
            learn = a
            self.asked.add(s['dir'] + m['level'])
        if not self.mods_ready and not learn:                 # learning comes back here afterwards
            self.waiting = (s['dir'], c[1]['level'])
            self.give_mods(m.get('homes') or [s], self.mods_on.get() and not self.no_game)
            if self.fetching:                                 # comes back here when the server has them
                self.asked.add(s['dir'] + m['level'])
                return
        self.mods_ready = False
        program = self.prog.get().split('  (')[0] or privmatch.SERVER_EXE
        diff = phoenix.DIFFICULTY.index(self.px_diff.get()) + 1
        self.pm.setdefault('programs', {})[s['dir']] = program
        versus = self.who() == 2                  # the two sides change every match: some maps favor one
        side = 3 - self.pm.get('versus_side', 2) if versus and use_px and not learn else self.pm.get('versus_side', 2)
        self.pm.update({'player': player, 'clan': self.clan.get().strip()[:8], 'server_dir': s['dir'], 'level': m['level'], 'unlock_all': self.unlock.get(),
                        'phoenix_default': self.px_on.get(), 'phoenix_bots': int(self.px_bots.get()),
                        'phoenix_difficulty': diff, 'phoenix_original': self.who() == 0 and phoenix.has_arizona(),
                        'phoenix_versus': versus, 'versus_side': side,
                        'ammo': self.ammo.get(), 'instant': self.instant.get(),
                        'side': SIDES.index(self.side.get()),
                        'health': HEALTH.index(self.health.get()), 'join': self.join.get(), 'show_all': self.show.get() == ALL,
                        'last': {'server_dir': s['dir'], 'instance': s['instance'], 'mase': self.mase,
                                 'rcon': s['rcon'][0],
                                 'more': [(x['dir'], x['instance']) for x in m.get('homes') or [] if x is not s]}})
        self.app._save_settings()
        match = privmatch.Match(self.exe, s, program, self.mase, hook, m.get('start') or m['level'],
                                m['mode'] if m.get('entries') else self.mode.get() or m['mode'],
                                m['bots'] or bool(m.get('own')), bot_team=int(self.team.get()), unlock_all=self.unlock.get(),
                                log=lambda t: self.app.q.put(('log', t)), account=(player, self.pm['login']),
                                instant_spawn=self.instant.get(), unlimited_ammo=self.ammo.get(),
                                health=HEALTH.index(self.health.get()) % 3, join=self.join.get() and not m.get('entries'),
                                entries=lobby.with_side(m.get('entries'), SIDES.index(self.side.get())), rules=self.pm.get('rules'),
                                tickets=privmatch.ticket_count(self.tickets.get()),
                                side=SIDES.index(self.side.get()) % 3,
                                phoenix={'dir': phoenix.folder(self.tools), 'bots': 1 if learn else int(self.px_bots.get()),
                                         'difficulty': diff, 'learn': learn, 'original': self.who() == 0,
                                         'versus': side if versus and not learn else 0,
                                         'santa': 1 if holiday.on(self.app.settings) and not holiday.winter() else 2, 'armor': 50 if self.health.get() == HEALTH[3] else 0,
                                         'clan': self.pm.get('clan'), 'tune': self.pm.get('tune')} if use_px else None)
        self.status.set('Starting the server and the game...')
        self.working()
        self.begun = None if learn else time.time()
        self.d.update_idletasks()
        try:
            match.start(start_game=not learn and not self.no_game)
        except Exception as ex:
            if match.running:                                 # nothing was changed if it never got that far
                try:
                    match.stop()
                except Exception:
                    pass
            self.rest()
            self.status.set('')
            self.app.log('Private Match: could not start: %s' % ex)
            if self.runner:
                self.script_error = 'could not start: %s' % ex
            else:
                messagebox.showerror(TITLE, 'The match could not start:\n%s' % ex, parent=self.d)
            return
        self.match, self.preparing, self.gone = match, learn, 0
        if learn:
            self.rest()
        self.btn_play.state(['disabled'])
        self.btn_stop.state(['!disabled'])
        self.label, self.playing = m['name'], self.tv.selection()[0]
        if learn:
            self.note.set('The bots are learning %s. You can leave this alone; the game starts when they are done. The black '
                          'windows belong to it.' % m['name'])
            self.watch()
            return
        join = 'open the server list and join %s.' % ('any map: they are all there' if m.get('entries') else
                                                      '"%s"' % privmatch.SERVER_NAME)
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
                'version %s from its author\'s GitHub page now, with the maps the bots know already (about 13 MB)?\n\n%s\n\nIt adds bots by loading itself into '
                'the running server, which some antivirus programs object to. Workbench only runs the version it was '
                'made for.\n\nWith No you can still play: untick "Bots on both teams".'
                % (phoenix.VERSION, phoenix.PAGE), parent=self.d):
            return

        def work():
            try:
                return phoenix.install(self.tools, updater.download, lambda g, t: self.app._progress(g, t),
                                       log=lambda t: self.app.q.put(('log', t)))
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
            self.known.clear()                                # some maps came with it
            if self.d.winfo_exists():
                self.play()
        self.status.set('Getting the bots...')
        self.app._run('Downloading Project Phoenix...', work, done)

    def who(self):
        """Which bots are chosen, as a number of WHO (Arizona's text has its version in it)."""
        now = self.px_who.get()
        return WHO.index(now) if now in WHO else 1

    def name_bots(self):
        """Arizona's version number in the Bots box (MrMagoo's idea)."""
        if self.who_box is None:
            return
        try:
            n = phoenix.arizona(phoenix.folder(self.tools))
        except Exception:
            return
        text, mine = 'Arizona %d%s (AZ Bots, our version)' % (n['number'], ', your pick' if n.get('pick') else ''), self.who() == 1
        self.who_box.configure(values=[text, WHO[0], WHO[2]])
        if mine:
            self.px_who.set(text)

    def look_for_bots(self):
        """Once, when the window opens: are there newer bots? Says so on the button, nothing else."""
        path, box = phoenix.folder(self.tools), []
        if not phoenix.installed(self.tools):
            return

        def work():
            try:
                box.append(phoenix.find_bots(path, updater.download, self.pm.get('test_bots', False)))
            except Exception:
                box.append(None)

        def done():
            if not self.d.winfo_exists():
                return
            if not box:
                self.d.after(400, done)
            elif box[0]:
                if self.pm.get('auto_bots', False) and not self.match and not updater.is_newer(box[0]['needs'], self.app.VERSION):
                    self.auto_bots(path, box[0])
                else:
                    self.btn_bots.configure(text='New Bots!')
        t = threading.Thread(target=work)
        t.daemon = True
        t.start()
        self.d.after(400, done)

    def auto_bots(self, path, new):
        """New bots by themselves (MrMagoo's idea), without a question. A match that is started meanwhile keeps the old ones."""
        box = []

        def work():
            try:
                phoenix.get_bots(path, new, updater.download)
                box.append(None)
            except Exception as ex:
                box.append(ex)

        def done():
            if not self.d.winfo_exists():
                return
            if not box:
                self.d.after(400, done)
            elif box[0]:
                self.app.log('The new bots did not come: %s' % box[0])
                self.btn_bots.configure(text='New Bots!')
            else:
                self.app.log('The bots are now Arizona %d: %s' % (new['number'], '; '.join(new['what'])))
                self.status.set('The bots are now Arizona %d.' % new['number'])
                self.name_bots()
        t = threading.Thread(target=work)
        t.daemon = True
        t.start()
        self.d.after(400, done)

    def get_maps(self):
        self.maps_tried = self.fetching = True
        path = phoenix.folder(self.tools)

        def work():
            try:
                return phoenix.add_maps(path, updater.download, lambda g, t: self.app._progress(g, t))
            except Exception as ex:
                return ex

        def done(res):
            self.fetching = False
            self.app.status_var.set('Ready')
            if isinstance(res, Exception):
                self.app.log('Private Match: the ready-made map data did not come (%s). The bots learn the maps '
                             'themselves.' % res)
            else:
                self.app.log('Private Match: the bots now know more maps (%d files).' % res)
            self.known.clear()
            if self.d.winfo_exists():
                self.status.set('')
                self.play()
                if not self.match and not self.fetching:
                    self.rest()
        self.status.set('Getting the maps the bots know already...')
        self.news = ''
        self.follow()
        self.app._run('Getting map data for the bots (20 MB)...', work, done)

    def give_mods(self, homes, on):
        """The server gets the values your mods changed (magazines, damage...), or its own files back."""
        manager = getattr(self.app, 'mods', None)
        if manager and os.path.normcase(os.path.abspath(manager.index.root)) != os.path.normcase(os.path.abspath(self.game_dir)):
            manager = None                                    # another game is open in Workbench
        if not (on and manager) and not any(servermods.is_applied(s['dir']) for s in homes):
            if manager and manager.installed and not self.no_game:
                self.app.log('Private Match: your mods do not count in this match (Advanced: My mods count in matches).')
            return
        self.fetching = True
        cache = os.path.join(manager.state_dir, 'match_values.json') if manager else None

        self.news = ''

        def tell(text):
            self.news = text
            self.app.q.put(('status', text))

        def work():
            try:
                changes = servermods.collect(manager, cache, tell) if on and manager else {}
                extra = servermods.extras(manager) if on and manager else None
                res = [servermods.apply(s['dir'], changes, lambda t: self.app.q.put(('log', t)), tell, extra) for s in homes]
                return sorted(set(n for r in res for n in r or ()))
            except Exception as ex:
                return ex

        def done(res):
            self.fetching, self.mods_ready = False, True
            self.app.status_var.set('Ready')
            if isinstance(res, Exception):
                self.app.log('Private Match: the server keeps its own weapon values (%s).' % res)
            elif res:
                names = sorted(n.split('/')[-1][:-4] for n in res)
                self.app.log('Private Match: your mods count in this match. The server has their values for %s%s.' % (
                    ', '.join(names[:8]), ' and %d more' % (len(names) - 8) if len(names) > 8 else ''))
            elif on:
                self.app.log('Private Match: your mods that are on change no multiplayer values, so the server stays as it is.')
            else:
                self.app.log('Private Match: the server has its own weapon values back.')
            if self.d.winfo_exists():
                self.status.set('')
                now = self.chosen()
                if not now or (now[0]['dir'], now[1]['level']) != self.waiting:     # the list was filled again meanwhile
                    for i, (x, y) in self.rows.items():
                        if (x['dir'], y['level']) == self.waiting:
                            self.tv.selection_set(i)
                            break
                if self.chosen():
                    self.play()
                    if not self.match and not self.fetching:
                        self.rest()                           # it could not start, and has said why
                else:
                    self.rest()
                    self.status.set('Your mods are ready. Pick the map again and press Play.')
            self.mods_ready = False
        self.status.set('Giving the server your mods. The first time takes a minute...' if on else
                        "Putting the server's own files back...")
        self.follow()
        self.app._run('Mods for the match...', work, done)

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
                if self.learn_only:
                    self.script_error = 'learned'
                    return
                self.status.set('The bots know %s now. Starting your match...' % self.label)
                if self.tv.exists(self.playing):              # in case another map was clicked meanwhile
                    self.tv.selection_set(self.playing)
                self.resume = self.d.after(2500, self.play)
                return
            self.status.set('Learning %s: %s' % (self.label, mt.phoenix_state if mt.phoenix_state.startswith('no bots') else
                                                 {'start': 'starting...', 'check': 'step 2 of 2, about 2 minutes'}.get(
                                                     step, 'step 1 of 2, %s%%' % pct)))
            self.d.after(2000, self.watch)
            return
        if self.autoclose.get() and not self.runner:
            self.gone = self.gone + 1 if mt.game_closed() else 0
            if self.gone > 1:                                 # twice in a row: it really is closed
                self.app.log('Private Match: you closed the game, so the server and the emulator are closed too.')
                self.stop()
                return
        mt.sync_tags()
        extra = mt.phoenix_state if mt.phoenix else (
            'moved you off the bot team' if mt.guard and mt.guard.moved else 'bots are in the map' if mt.bots else '')
        wait = self.loading(mt) if self.begun else None
        if wait:
            self.status.set(wait)
            self.d.after(1000, self.watch)
            return
        label = self.label
        if mt.entries:
            label = next((e.name for e in mt.entries if e.level.lower() == mt.level.lower() and e.side == mt.side), label)
        score = mt.score() if mt.phoenix and mt.phoenix.get('versus') else ''
        self.status.set('Running: %s%s' % (label, ' - ' + (score or extra) if score or extra else ''))
        self.d.after(2000, self.watch)

    def stop(self):
        mt, self.match = self.match, None
        was, self.preparing = self.preparing, False
        self.begun = None
        self.rest()
        end = ''
        self.known.clear()
        if mt:
            logs = mt.logs() if self.sendlogs.get() and not was else None
            end = '' if was or not mt.phoenix or not mt.phoenix.get('versus') else mt.score()
            if end:
                self.app.log('Private Match: final score on %s: %s' % (self.label, end))
            try:
                mt.stop()
            except Exception as ex:
                self.app.log('Private Match: stopping: %s' % ex)
            if logs:
                self.app.send_match_logs(mt.level, logs)
        if self.d.winfo_exists():
            self.btn_stop.state(['disabled'])
            self.on_select()
            self.status.set('Stopped. The bots had not finished learning.' if was else
                            'Final score: %s' % end if end else 'Stopped. Your game is back as it was.')

    def close(self):
        if self.match or self.runner:
            if not messagebox.askyesno(TITLE, 'Stop the match (server, emulator and game) and close?', parent=self.d):
                return
            if self.runner:
                self.runner.finish('stopped by you')
            self.stop()
        self.app._pm_window = None
        self.d.destroy()

    # -------------------------------------------------------------- test scripts (what testscript.Runner asks for)
    def run_script(self, steps, say, finished):
        self.scripting = True
        self.kept = [(v, v.get()) for v in (self.show, self.px_on, self.px_bots, self.join)]
        self.kept_pm = dict(self.pm)
        self.show.set(ALL)
        self.join.set(True)                                   # nobody has to click through the menus
        self.fill()
        self.runner = testscript.Runner(steps, self, say)
        self.d.after(100, lambda: self._script_tick(finished))

    def _script_tick(self, finished):
        r = self.runner
        if not r:
            return
        if not r.done:
            stay_awake()
            try:
                r.tick(time.time())
            except Exception as ex:
                r.finish('Workbench had a problem: %s' % ex)
        if not r.done:
            self.d.after(1000, lambda: self._script_tick(finished))
            return
        self.runner, self.learn_only, self.script_error, self.no_game = None, False, None, False
        for v, was in self.kept:
            v.set(was)
        for k in ('level', 'server_dir', 'phoenix_default', 'phoenix_bots', 'join', 'show_all', 'tune'):
            if k in self.kept_pm:
                self.pm[k] = self.kept_pm[k]
            else:
                self.pm.pop(k, None)
        self.app._save_settings()
        self.scripting = False
        self.fill()
        finished(r)

    def _script_start(self, level, learn):
        self.script_error, self.learn_only = None, learn
        rows = [(i, s, m) for i, (s, m) in self.rows.items() if m['level'].lower() == level.lower() and not m.get('entries')]
        rows.sort(key=lambda x: (not x[2]['client'], ORDER.get(x[1]['title'], 9)))
        if not rows:
            return 'none of your servers has this map'
        if learn and rows[0][2]['bots']:
            return 'this map has its own bots'
        self.tv.selection_set(rows[0][0])
        self.on_select()
        self.seen_ready, self.said_bots = None, False
        self.play()

    def load(self, level):
        return self._script_start(level, False)

    def learn(self, level):
        return self._script_start(level, True)

    def exit(self):
        if self.resume:
            self.d.after_cancel(self.resume)
            self.resume = None
        if self.match:
            self.stop()

    def bots(self, n):
        self.px_on.set(n > 0)
        if n:
            self.px_bots.set(str(n))

    def only(self, on):
        self.no_game = on

    def tune(self, key, value):
        self.pm['tune'] = dict(self.pm.get('tune') or {}, **{str(key): value})

    def notes(self):
        return self.match.bot_report() if self.match and not self.learn_only and not self.preparing else []

    def maps(self):
        """Every normal map the bots do not know yet, Conquest first."""
        out = [m for s in self.servers if s['title'] == 'Normal maps' for m in s['maps']
               if not m['bots'] and not self.knows(s, m)]
        return [m['level'] for m in sorted(out, key=lambda m: (m['mode'] != 'CONQUEST', m['mode'], m['name']))]

    def state(self):
        if self.script_error:
            return 'stopped' if self.script_error == 'learned' else 'failed: ' + self.script_error
        mt = self.match
        if not mt:
            return 'starting' if self.resume or self.fetching else 'failed: the match ended by itself'
        what = ['the emulator', 'the server', 'the game']
        for i, p in enumerate(mt.procs[:3]):
            code = p.poll()
            if code is None or (i == 2 and privmatch.GAME_EXE.lower() in privmatch._programs()):
                continue
            after = ' after %d seconds' % (time.time() - self.seen_ready) if self.seen_ready else ' while the map was loading'
            return 'failed: %s %s%s' % (what[i], 'closed' if code == 0 else 'crashed (code %08X)' % (code & 0xffffffff),
                                        after)
        if self.preparing:
            return 'failed: ' + mt.phoenix_state if mt.phoenix_state.startswith('no bots') else 'learning'
        if not self.seen_ready:
            if time.time() - mt.started < (5 if self.no_game else GAME_START) or not privmatch.server_ready(mt.server['instance'], mt.started):
                return 'starting'
            self.seen_ready = time.time()
        if mt.phoenix_state.startswith('no bots') and not self.said_bots:
            self.said_bots = True
            self.runner.say('%s: %s' % (mt.level, mt.phoenix_state))
        return 'running'

    def admin(self, *words):
        """Sends one command to the server's admin port. None, or why it did not work."""
        return self.match.admin(*words)[0] if self.match else 'no server is running'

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


def stay_awake():
    """Called every second while a script plays: Windows does not go to sleep meanwhile (the screen may turn off)."""
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(1)          # ES_SYSTEM_REQUIRED: "somebody is working here"
        except Exception:
            pass


class ScriptWindow(object):
    """Write, open and play a test script (testscript.py)."""

    def __init__(self, mw):
        self.mw = mw
        old = getattr(mw, 'script_window', None)
        if old and old.d.winfo_exists():
            old.d.lift()
            return
        mw.script_window = self
        self.d = d = tk.Toplevel(mw.d)
        d.title('Test Script - Private Match')
        d.transient(mw.d)
        d.geometry('660x%d' % min(640, d.winfo_screenheight() - 120))
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Plays maps one after another and reports whether the game or the server closed: a quick way to '
                          'test a mod. Uses the format of DICE\'s own test scripts.', wraplength=620, justify='left'
                  ).pack(anchor='w')
        self.ready = [('Example: two maps', testscript.EXAMPLE), ('Teach the bots every map', testscript.LEARN_ALL),
                      ('Compare two bot tunings', testscript.COMPARE),
                      ('Bots practise all night', testscript.NIGHT)]
        seen = set()
        for s in mw.servers:
            for n, t in sorted(testscript.dice_scripts(os.path.join(s['dir'], 'dist', 'linux', 'config.zz')).items()):
                if n not in seen:
                    seen.add(n)
                    self.ready.append(('DICE: ' + n, t))
        row = ttk.Frame(f)
        row.pack(fill='x', pady=(8, 4))
        ttk.Label(row, text='Script:').pack(side='left')
        self.pick = ttk.Combobox(row, values=[n for n, _t in self.ready], state='readonly', width=30)
        self.pick.pack(side='left', padx=4)
        self.pick.bind('<<ComboboxSelected>>', lambda e: self.put(self.ready[self.pick.current()][1]))
        ttk.Button(row, text='Open...', command=self.open).pack(side='left')
        ttk.Button(row, text='Save As...', command=self.save).pack(side='left', padx=(4, 0))
        bottom = ttk.Frame(f)
        bottom.pack(side='bottom', fill='x', pady=(8, 0))
        self.btn = ttk.Button(bottom, text='Run', command=self.run)
        self.btn.pack(side='right')
        self.status = tk.StringVar(value='')
        ttk.Label(bottom, textvariable=self.status, wraplength=520, justify='left').pack(side='left')
        if research.find_gh():                                # the same tick as under Advanced
            ttk.Checkbutton(f, text='After each map, send its logs to Claude (your private archive)', variable=mw.sendlogs,
                            command=mw.test_send).pack(side='bottom', anchor='w', pady=(6, 0))
        colors = {}
        try:
            colors = {'bg': mw.app.logbox.cget('bg'), 'fg': mw.app.logbox.cget('fg')}
        except Exception:
            pass
        self.log = tk.Text(f, height=9, wrap='word', font=('Consolas', 9), state='disabled', **colors)
        self.log.pack(side='bottom', fill='x')
        ttk.Label(f, text='What happened:').pack(side='bottom', anchor='w', pady=(6, 2))
        self.text = tk.Text(f, wrap='none', undo=True, font=('Consolas', 10), insertbackground=colors.get('fg', 'black'),
                            **colors)
        self.text.pack(fill='both', expand=True)
        self.pick.current(0)
        self.put(mw.pm.get('script') or testscript.EXAMPLE)
        if mw.pm.get('script'):
            self.pick.set('')
        d.protocol('WM_DELETE_WINDOW', self.close)

    def put(self, text):
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', text)

    def open(self):
        p = filedialog.askopenfilename(title='Open a test script', parent=self.d,
                                       filetypes=[('Text files', '*.txt'), ('All files', '*.*')])
        if p:
            try:
                with open(p, 'rb') as fh:
                    self.put(fh.read(1 << 20).decode('utf-8', 'replace').replace('\r', ''))
                self.pick.set('')
            except (IOError, OSError) as ex:
                messagebox.showerror(TITLE, 'The file could not be opened:\n%s' % ex, parent=self.d)

    def save(self):
        p = filedialog.asksaveasfilename(title='Save the test script', parent=self.d, defaultextension='.txt',
                                         filetypes=[('Text files', '*.txt')])
        if p:
            try:
                with open(p, 'wb') as fh:
                    fh.write(self.text.get('1.0', 'end-1c').encode('utf-8'))
            except (IOError, OSError) as ex:
                messagebox.showerror(TITLE, 'The file could not be saved:\n%s' % ex, parent=self.d)

    def say(self, line):
        line = time.strftime('%H:%M:%S  ') + line
        self.lines.append(line)
        self.mw.app.log('Test script: ' + line[10:])
        if self.d.winfo_exists():
            self.log.configure(state='normal')
            self.log.insert('end', line + '\n')
            self.log.see('end')
            self.log.configure(state='disabled')

    def run(self):
        mw = self.mw
        if mw.runner:
            mw.stop_clicked()
            return
        if mw.match or mw.resume or mw.fetching:
            messagebox.showinfo(TITLE, 'Stop the match first.', parent=self.d)
            return
        text = self.text.get('1.0', 'end-1c')
        try:
            steps, notes = testscript.parse(text)
        except testscript.ScriptError as ex:
            messagebox.showinfo(TITLE, str(ex), parent=self.d)
            return
        needs = mw.px_on.get() or any(c == 'learn' or (c == 'bots' and v) for _n, c, v in steps)
        if needs and not phoenix.installed(mw.tools):
            messagebox.showinfo(TITLE, 'The bots are not on this PC yet. Press Play on any map once, so Workbench can get '
                                       'them, then run the script.', parent=self.d)
            return
        mw.pm['script'] = text
        self.lines = []
        self.log.configure(state='normal')
        self.log.delete('1.0', 'end')
        self.log.configure(state='disabled')
        for n in notes:
            self.say(n)
        n = sum(1 for _n, c, _v in steps if c == 'load')
        if n:
            self.say('%d map%s, at least %d minutes.' % (n, '' if n == 1 else 's', (testscript.seconds(steps) + 45 * n) // 60 + 1))
        self.btn.configure(text='Stop')
        self.status.set('Running. The game opens and closes by itself; leave it alone, or press Stop.')
        mw.run_script(steps, self.say, self.finished)

    def finished(self, runner):
        self.say(runner.summary())
        d = os.path.join(os.path.dirname(self.mw.tools), 'test reports')
        p = os.path.join(d, time.strftime('%Y-%m-%d %H%M%S') + '.txt')
        try:
            if not os.path.isdir(d):
                os.makedirs(d)
            with open(p, 'wb') as fh:
                fh.write('\r\n'.join(self.lines).replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8'))
        except (IOError, OSError) as ex:
            self.mw.app.log('Test script: the report could not be saved: %s' % ex)
            p = None
        if self.d.winfo_exists():
            self.btn.configure(text='Run')
            self.status.set('Done.' + (' Report: %s' % p if p else ''))

    def close(self):
        if self.mw.runner:
            messagebox.showinfo(TITLE, 'The script is still running. Press Stop first.', parent=self.d)
            return
        self.d.destroy()


class RulesWindow(object):
    """The server's rules (privmatch.RULES): friendly fire, crosshair, minimap... In a running match they change at once."""

    def __init__(self, mw):
        self.mw = mw
        old = getattr(mw, 'rules_window', None)
        if old and old.d.winfo_exists():
            old.d.lift()
            return
        mw.rules_window = self
        self.d = d = tk.Toplevel(mw.d)
        d.title('Match Rules - Private Match')
        d.transient(mw.d)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        row = ttk.Frame(f)
        row.pack(fill='x', pady=(0, 8))
        ttk.Label(row, text='Start from:').pack(side='left')
        for name, changed in privmatch.RULE_SETS:
            ttk.Button(row, text=name, command=lambda c=changed: self.show(c)).pack(side='left', padx=(4, 0))
        self.vars = {}
        for key, text, _usual in privmatch.RULES:
            self.vars[key] = tk.BooleanVar()
            ttk.Checkbutton(f, text=text, variable=self.vars[key]).pack(anchor='w', pady=1)
        ttk.Label(f, text='In a running match they change at once; some show after your next spawn or the next round.',
                  style='Hint.TLabel', wraplength=400, justify='left').pack(anchor='w', pady=(8, 0))
        bottom = ttk.Frame(f)
        bottom.pack(fill='x', pady=(8, 0))
        ttk.Button(bottom, text='Cancel', command=d.destroy).pack(side='right')
        ttk.Button(bottom, text='Save', command=self.save).pack(side='right', padx=(0, 6))
        self.show(mw.pm.get('rules'))

    def show(self, changed):
        for k, v in privmatch.rules(changed).items():
            self.vars[k].set(v)

    def save(self):
        usual = privmatch.rules(None)
        changed = dict((k, bool(v.get())) for k, v in self.vars.items() if bool(v.get()) != usual[k])
        self.mw.pm['rules'] = changed
        self.mw.app._save_settings()
        text = 'The rules are saved.' if changed else 'The usual rules are back.'
        if self.mw.match:
            try:
                bad = self.mw.match.set_rules(changed)
                text = 'The rules changed.' if not bad else 'The server did not take: %s.' % ', '.join(bad)
            except Exception as ex:
                text = 'The rules count from the next match (the server did not answer: %s).' % ex
        self.mw.status.set(text)
        self.d.destroy()


class NapisalWindow(object):
    """Which of Napisal's maps are in the game: tick to add, untick to take out (napimaps)."""

    def __init__(self, mw):
        self.mw = mw
        old = getattr(mw, 'napisal_window', None)
        if old and old.d.winfo_exists():
            old.d.lift()
            return
        mw.napisal_window = self
        self.game = mw.app.index.root
        self.have = napimaps.installed(self.game)
        self.d = d = tk.Toplevel(mw.d)
        d.title("Napisal's Maps - Private Match")
        d.transient(mw.d)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text="Tick the maps you want in your game. They come from your copy of Napisal's BBC2 ModPack v5; Workbench only "
                  'reads it. Your own maps and mods stay. Some maps share files, so the first one is the biggest.', style='Hint.TLabel',
                  wraplength=640, justify='left').pack(anchor='w')
        cols = ttk.Frame(f)
        cols.pack(fill='x', pady=(8, 0))
        self.vars = {}
        for c, (title, own) in enumerate((('With their own bots', True), ('For our bots', False))):
            g = ttk.LabelFrame(cols, text=title, padding=8)
            g.grid(row=0, column=c, sticky='nsew', padx=(0, 8) if not c else 0)
            for level in (x for x in napimaps.MAPS if (x in napimaps.OWN_BOTS) == own):
                v = self.vars[level] = tk.BooleanVar(value=level in self.have)
                ttk.Checkbutton(g, text=napimaps.MAPS[level][0], variable=v, command=self.count).pack(anchor='w', pady=1)
        self.room = tk.StringVar()
        ttk.Label(f, textvariable=self.room).pack(anchor='w', pady=(8, 0))
        bottom = ttk.Frame(f)
        bottom.pack(fill='x', pady=(8, 0))
        ttk.Button(bottom, text='All', width=6, command=lambda: self.tick(True)).pack(side='left')
        ttk.Button(bottom, text='None', width=6, command=lambda: self.tick(False)).pack(side='left', padx=(6, 0))
        ttk.Button(bottom, text='Cancel', command=d.destroy).pack(side='right')
        ttk.Button(bottom, text='Save', command=self.save).pack(side='right', padx=(0, 6))
        self.count()

    def tick(self, on):
        for v in self.vars.values():
            v.set(on)
        self.count()

    def wanted(self):
        return set(x for x, v in self.vars.items() if v.get())

    def count(self):
        more = napimaps.size(self.wanted()) - napimaps.size(self.have)
        free = napimaps.free(self.game)
        self.room.set('%s %.1f GB on the drive of the game.%s' % ('Needs' if more >= 0 else 'Frees', abs(more) / 1000.0,
                                                                 '' if free is None else ' Free now: %.1f GB.' % (free / 1e9)))

    def save(self):
        app, game, want = self.mw.app, self.game, self.wanted()
        add, out = want - self.have, self.have - want
        if not add and not out:
            self.d.destroy()
            return
        exe = None
        if add:
            exe = napimaps.find([p for d in privmatch._places() for p in (d, os.path.join(d, 'Downloads'))])
            if not exe:
                messagebox.showinfo(TITLE, 'This needs your copy of Napisal\'s "BBC2 ModPack v5": the .exe and the .nsisbin (7.8 GB) in one '
                                    'folder. Choose the .exe next.', parent=self.d)
                exe = filedialog.askopenfilename(parent=self.d, title='Choose "%s"' % napimaps.EXE,
                                                 filetypes=[('ModPack v5', '*.exe')])
                if not exe:
                    return

        def work():
            import tempfile
            if out:
                if not want:                                  # the last one goes, and so does the list of his maps
                    for i in reversed(range(len(app.mods.installed))):
                        if app.mods.installed[i]['name'] == napimaps.MOD_NAME:
                            app.mods.uninstall(i)
                napimaps.remove(game, out)
            if add:
                _levels, startup = napimaps.install(game, exe, add, progress=lambda n, m, rel: app.q.put(
                    ('status', "Napisal's maps: file %d of %d (%s)" % (n + 1, m, rel.split('/')[-2]))))
                if not any(m['name'] == napimaps.MOD_NAME for m in app.mods.installed):
                    try:
                        app.mods.install(napimaps.map_list_mod(startup, app.index.full_path(napimaps.STARTUP), tempfile.gettempdir()))
                    except Exception:
                        napimaps.remove(game, add)
                        raise
            return len(want)
        app._run("Changing Napisal's maps...", work, lambda n: self.mw.napisal_done(
            game, "%d of Napisal's maps are in your game now. They are in the map list under his server." % n if n else
            "Napisal's maps are out of the game."))
        self.mw.status.set("Changing Napisal's maps. The main window shows how far it is.")
        self.d.destroy()


class TagsWindow(object):
    """Your dog tags: whom you knifed and who knifed you, from what the bots write down (phoenix.dog_tags)."""

    def __init__(self, mw):
        self.mw = mw
        old = getattr(mw, 'tags_window', None)
        if old and old.d.winfo_exists():
            old.fill()
            old.d.lift()
            return
        mw.tags_window = self
        self.d = d = tk.Toplevel(mw.d)
        d.title('Dog Tags - Private Match')
        d.transient(mw.d)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        self.head = tk.StringVar()
        ttk.Label(f, textvariable=self.head, font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.last = tk.StringVar()
        ttk.Label(f, textvariable=self.last, style='Hint.TLabel', wraplength=460, justify='left').pack(anchor='w', pady=(2, 8))
        ttk.Button(f, text='Close', command=d.destroy).pack(side='bottom', anchor='e', pady=(8, 0))
        box = ttk.Frame(f)
        box.pack(fill='both', expand=True)
        self.tv = ttk.Treeview(box, columns=('you', 'they', 'when'), height=12)
        for c, text, w in (('#0', 'Name', 190), ('you', 'You took', 85), ('they', 'They took', 90), ('when', 'Last time', 150)):
            self.tv.heading(c, text=text, anchor='w')
            self.tv.column(c, width=w, anchor='w', stretch=c == '#0')
        sb = ttk.Scrollbar(box, command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y')
        self.tv.pack(side='left', fill='both', expand=True)
        self.shown = None
        self.tick()

    def tick(self):
        if self.d.winfo_exists():
            self.fill()
            self.d.after(3000, self.tick)

    def fill(self):
        path = phoenix.folder(self.mw.tools)
        rows = phoenix.dog_tags(path) if path else []
        if rows == self.shown:
            return
        self.shown = rows
        table = phoenix.tag_table(rows)
        self.head.set('You took %d, they took %d.' % (sum(r[1] for r in table), sum(r[2] for r in table)))
        if rows:
            day, at, where, killer, victim = rows[-1][:5]
            self.last.set('Last one: %s took %s\'s%s, %s %s.' % (killer, victim, ' on ' + where if where else '', day, at))
        else:
            self.last.set('Knife someone in an offline match with bots, and his tags show up here. It works with Arizona, our '
                          'bots, from Workbench 0.34.1 on.')
        self.tv.delete(*self.tv.get_children())
        for name, you, they, when in table:
            self.tv.insert('', 'end', text=name, values=(you, they, when))


NEWEST = 'Newest'


def bot_name(d):
    return 'Arizona %d%s' % (d['number'], ' (test)' if d['test'] else '')


class BotsWindow(object):
    """New bots (Arizona) without a new Workbench."""

    def __init__(self, mw):
        self.mw, self.path, self.new, self.picked = mw, phoenix.folder(mw.tools), None, False
        old = getattr(mw, 'bots_window', None)
        if old and old.d.winfo_exists():
            old.d.lift()
            return
        mw.bots_window = self
        self.d = d = tk.Toplevel(mw.d)
        d.title('Update Bots - Private Match')
        d.transient(mw.d)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        self.head, self.text = tk.StringVar(), tk.StringVar()
        ttk.Label(f, textvariable=self.head, font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        ttk.Label(f, textvariable=self.text, wraplength=460, justify='left').pack(anchor='w', pady=(6, 10))
        self.test = tk.BooleanVar(value=mw.pm.get('test_bots', False))
        ttk.Checkbutton(f, text='Test versions too (the newest work, hardly tried)', variable=self.test, command=self.look).pack(anchor='w')
        self.auto = tk.BooleanVar(value=mw.pm.get('auto_bots', False))
        ttk.Checkbutton(f, text='Get new bots automatically when the Multiplayer window opens', variable=self.auto, command=self.save_auto).pack(anchor='w')
        r = ttk.Frame(f, padding=(0, 10, 0, 0))
        r.pack(fill='x')
        ttk.Label(r, text='Version:').pack(side='left')
        self.pick = ttk.Combobox(r, state='readonly', width=34, values=[NEWEST])
        self.pick.set(NEWEST)
        self.pick.pack(side='left', padx=(6, 0))
        self.pick.bind('<<ComboboxSelected>>', lambda e: self.show())
        self.versions, self.newest = [], None
        r = ttk.Frame(f, padding=(0, 10, 0, 0))
        r.pack(fill='x')
        ttk.Button(r, text='Close', command=d.destroy).pack(side='right')
        self.btn = ttk.Button(r, text='Get Them', command=self.get)
        self.btn.pack(side='right', padx=(0, 6))
        self.look()

    def save_auto(self):
        self.mw.pm['auto_bots'] = bool(self.auto.get())
        self.mw.app._save_settings()

    def show(self):
        """What the chosen version is, and whether there is something to get."""
        if self.pick.get() == NEWEST and not self.newest:
            phoenix.unpick(self.path)
            self.mw.name_bots()
        here, name = phoenix.arizona(self.path), self.pick.get()
        d = next((x for x in self.versions if bot_name(x) == name), None)
        self.new, self.picked = d or self.newest, bool(d)
        self.head.set('You have Arizona %d' % here['number'] + (', your pick' if here.get('pick') else ''))
        self.btn.state(['disabled'])
        if self.new and updater.is_newer(self.new['needs'], self.mw.app.VERSION):
            self.text.set('Arizona %d needs Bad Company Workbench %s. Update Workbench first.' % (self.new['number'], self.new['needs']))
        elif d and d['number'] == here['number'] and here.get('pick'):
            self.text.set('Workbench stays with this version until you choose "%s".' % NEWEST)
        elif self.new:
            if not d:
                self.head.set('Arizona %d is ready (you have %d)' % (self.new['number'], here['number']))
            self.text.set('\n'.join('- ' + x for x in self.new['what']) or 'Arizona %d.' % self.new['number'])
            self.btn.state(['!disabled'])
        else:
            self.text.set('These are the newest bots.')

    def look(self):
        self.mw.pm['test_bots'] = bool(self.test.get())
        self.mw.app._save_settings()
        self.btn.state(['disabled'])
        self.head.set('You have Arizona %d' % phoenix.arizona(self.path)['number'])
        if not phoenix.installed(self.mw.tools):
            self.text.set('The bots are not here yet. They come when you press Play the first time.')
            return
        self.text.set('Looking for newer ones...')
        box, test = [], bool(self.test.get())

        def work():
            try:
                new = phoenix.find_bots(self.path, updater.download, test, picked=True)
                try:
                    some = phoenix.list_bots(self.path, updater.download, test)
                except Exception:                              # the list is an extra
                    some = []
                box.append((new, some))
            except Exception as ex:
                box.append(ex)

        def done():
            if not self.d.winfo_exists() or test != bool(self.test.get()):
                return
            if not box:
                self.d.after(200, done)
                return
            new = box[0]
            if isinstance(new, Exception):
                self.text.set('Could not look for newer ones: %s' % new)
            else:
                self.newest, self.versions = new
                here = phoenix.arizona(self.path)
                self.pick.configure(values=[NEWEST] + [bot_name(x) for x in self.versions])
                self.pick.set(next((bot_name(x) for x in self.versions if here.get('pick') and x['number'] == here['number']), NEWEST))
                self.show()
        t = threading.Thread(target=work)
        t.daemon = True
        t.start()
        self.d.after(200, done)

    def get(self):
        new, app, picked = self.new, self.mw.app, self.picked
        self.btn.state(['disabled'])

        def work():
            try:
                phoenix.get_bots(self.path, new, updater.download, lambda g, t: app._progress(g, t), pick=picked)
            except Exception as ex:
                return ex

        def done(res):
            app.status_var.set('Ready')
            if isinstance(res, Exception):
                app.log('The new bots did not come: %s' % res)
                if self.d.winfo_exists():
                    self.text.set('That did not work: %s' % res)
                    self.btn.state(['!disabled'])
                return
            app.log('The bots are now Arizona %d.' % new['number'])
            if self.mw.d.winfo_exists():
                self.mw.btn_bots.configure(text='Bots...')
                self.mw.name_bots()
                self.mw.status.set('The bots are now Arizona %d%s.' % (new['number'], ', from the next match on' if self.mw.match else ''))
            if self.d.winfo_exists():
                self.d.destroy()
        app._run('Getting the new bots...', work, done)


class TunerWindow(object):
    """The Bot Tuner: the bots' own settings (phoenix.TUNE), used at once, also in a match."""

    def __init__(self, mw):
        self.mw = mw
        old = getattr(mw, 'tuner_window', None)
        if old and old.d.winfo_exists():
            old.d.lift()
            return
        mw.tuner_window = self
        self.d = d = tk.Toplevel(mw.d)
        d.title('Bot Tuner - Private Match')
        d.transient(mw.d)
        d.resizable(False, False)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        row = ttk.Frame(f)
        row.pack(fill='x')
        ttk.Label(row, text='Start from:').pack(side='left')
        for name, values in phoenix.PRESETS:
            ttk.Button(row, text=name, command=lambda v=values: self.show(phoenix.tuning(v))).pack(side='left', padx=(4, 0))
        self.vars, groups, pair = {}, {}, None
        for t in phoenix.TUNE:
            key, group, text = t[:3]
            if group not in groups:
                groups[group] = g = ttk.LabelFrame(f, text=group, padding=8)
                g.pack(fill='x', pady=(8, 0))
                g.columnconfigure(1, weight=1)
            g = groups[group]
            n = g.grid_size()[1]
            pair = pair if t[5:] and t[5] == 1 and not isinstance(t[4], tuple) else None
            if isinstance(t[4], tuple):
                v = tk.StringVar()
                ttk.Label(g, text=text).grid(row=n, column=0, sticky='w', pady=1)
                ttk.Combobox(g, textvariable=v, values=[c[1] for c in t[4]], state='readonly', width=20
                             ).grid(row=n, column=1, sticky='e')
            elif t[5] == 1:
                v = tk.BooleanVar()
                if pair and pair[1] is g and len(text) < 45:   # two short ones share a row, so Save stays on the screen
                    ttk.Checkbutton(pair[0], text=text, variable=v).grid(row=0, column=1, sticky='w')
                    pair = None
                else:
                    box = ttk.Frame(g)
                    box.grid(row=n, column=0, columnspan=2, sticky='ew')
                    box.columnconfigure((0, 1), weight=1, uniform='two')
                    ttk.Checkbutton(box, text=text, variable=v).grid(row=0, column=0, columnspan=1 if len(text) < 45 else 2, sticky='w')
                    pair = (box, g) if len(text) < 45 else None
                self.vars[key] = v
                continue
            else:
                v = tk.DoubleVar()
                shown = tk.StringVar()
                ttk.Label(g, text=text).grid(row=n, column=0, sticky='w', pady=1)
                right = ttk.Frame(g)
                right.grid(row=n, column=1, sticky='e')
                ttk.Scale(right, variable=v, from_=t[4], to=t[5], length=170).pack(side='left')
                ttk.Label(right, textvariable=shown, width=5, anchor='e').pack(side='left')
                v.trace('w', lambda *_a, v=v, shown=shown, t=t: shown.set(self.fmt(t, v.get())))
            self.vars[key] = v
        ttk.Label(f, text='How good they are overall is "Skill" in the Private Match window.', style='Hint.TLabel'
                  ).pack(anchor='w', pady=(8, 0))
        bottom = ttk.Frame(f)
        bottom.pack(fill='x', pady=(8, 0))
        ttk.Button(bottom, text='Cancel', command=d.destroy).pack(side='right')
        ttk.Button(bottom, text='Save', command=self.save).pack(side='right', padx=(0, 6))
        self.show(phoenix.tuning(mw.pm.get('tune')))

    @staticmethod
    def snap(t, x):
        x = round((x - t[4]) / t[6]) * t[6] + t[4]
        return round(x, 2) if isinstance(t[3], float) else int(round(x))

    def fmt(self, t, x):
        return ('%.1f' if isinstance(t[3], float) else '%d') % self.snap(t, x)

    def show(self, values):
        for t in phoenix.TUNE:
            v = values[t[0]]
            self.vars[t[0]].set(dict(t[4])[v] if isinstance(t[4], tuple) else v)

    def values(self):
        out = {}
        for t in phoenix.TUNE:
            x = self.vars[t[0]].get()
            out[t[0]] = [c[0] for c in t[4] if c[1] == x][0] if isinstance(t[4], tuple) else \
                int(bool(x)) if t[5] == 1 else self.snap(t, x)
        return out

    def save(self):
        if self.mw.runner:
            messagebox.showinfo(TITLE, 'A test script is running. Stop it first.', parent=self.d)
            return
        usual, now = phoenix.tuning(None), self.values()
        self.mw.pm['tune'] = dict((k, v) for k, v in now.items() if v != usual[k])
        self.mw.app._save_settings()
        match, live = self.mw.match, False
        if match and getattr(match, 'with_phoenix', False) and not match.phoenix.get('original') and not match.phoenix.get('learn'):
            try:                                              # Arizona reads the file again when it changes
                phoenix.set_options(match.phoenix['dir'], **phoenix.tuning(self.mw.pm['tune']))
                live = True
            except (phoenix.PhoenixError, IOError, OSError):
                pass
        self.mw.status.set('The bots are tuned, also in the match that is running.' if live else
                           'The bots are tuned. It counts from the next match on.' if self.mw.match else
                           'The bots are tuned.' if self.mw.pm['tune'] else 'The bots are back to their usual settings.')
        self.d.destroy()
