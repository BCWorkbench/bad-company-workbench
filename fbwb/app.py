# -*- coding: utf-8 -*-
"""Bad Company Workbench - archive browser window (Tkinter). Python 2.7 and 3.x."""
from __future__ import print_function

import json
import os
import subprocess
import sys
import base64
import threading
import webbrowser
import time
import re
import traceback
import zlib
import zipfile
import shutil

try:  # Python 3
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import queue
except ImportError:  # Python 2.7
    import Tkinter as tk
    import ttk
    import tkFileDialog as filedialog
    import tkMessageBox as messagebox
    import Queue as queue

from . import library, media, overlay, xas, filedrop, fbrb, dbx, dbxedit, game, mods, gamecfg, updater, unused, weapons, browse, texture, mesh, viewer, rome, research, privmatch, phoenix


# Tk 8.5 (Python 2.7) ignores Treeview row background from the theme; colour rows through a tag instead.
_tv_insert = ttk.Treeview.insert


ROW_COLORS = {}   # set by dark mode: {'row': {...}, 'sel': {...}}


def _insert_with_row_tag(self, parent, index, iid=None, **kw):
    if ROW_COLORS and not getattr(self, '_rows_painted', False):
        # the tag configured FIRST wins in a Treeview, so 'sel' must exist before 'row'
        self.tag_configure('sel', **ROW_COLORS['sel'])
        self.tag_configure('row', **ROW_COLORS['row'])
        self._rows_painted = True
    tags = kw.get('tags', ())
    if isinstance(tags, (str, type(u''))):
        tags = (tags,) if tags else ()
    kw['tags'] = tuple(tags) + ('row',)
    if iid is None:
        return _tv_insert(self, parent, index, **kw)
    return _tv_insert(self, parent, index, iid, **kw)


ttk.Treeview.insert = _insert_with_row_tag

APP_NAME = 'Bad Company Workbench'
UPDATE_REPO = 'BCWorkbench/bad-company-workbench'          # GitHub owner/repo that publishes releases; filled in once the project is online
CHECK_ON = u'\u2611'    # ballot box with check
CHECK_OFF = u'\u2610'   # empty ballot box
BACKUP_SUFFIX = ' - Workbench Backups'
VERSION = '0.28.0'
TEXT_EXT = ('.ini', '.txt', '.xml', '.lua', '.cfg', '.dbmanifest')
PREVIEW_LIMIT = 4 * 1024 * 1024
LOOSE = '(file on disk)'


def settings_dir():
    base = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), '.config')
    d = os.path.join(base, 'BCWorkbench')
    if not os.path.isdir(d):
        try:
            os.makedirs(d)
        except OSError:
            pass
    return d


EASY = [False]      # Easy names in the file lists (set from the Game Files checkbox)

TYPE_NAMES = {
    'ITexture': 'Picture (texture)', 'XenonTexture': 'Picture (Xbox texture)', 'Ps3Texture': 'Picture (PS3 texture)',
    'MeshData': '3D model data', 'SkinnedMeshSet': '3D model (character / bends)', 'RigidMeshSet': '3D model (solid)',
    'CompositeMeshSet': '3D model (breakable)', 'SootMesh': 'Scorch marks model', 'OccluderMesh': 'Hidden-surface model',
    'Wave': 'Sound', 'SoundBank': 'Sound bank', 'GrannyAnimation': 'Animation', 'DeltaAnimation': 'Animation (layered)',
    'AimAnimation': 'Animation (aiming)', 'AnimTreeInfo': 'Animation setup', 'HavokPhysicsData': 'Physics',
    'XenonPixelShader': 'Shader (Xbox)', 'XenonVertexShader': 'Shader (Xbox)', 'ShaderDatabase': 'Shaders',
    'ShaderDb': 'Shaders', 'Terrain': 'Terrain', 'TerrainHeightfield': 'Terrain height map', 'Bink': 'Video',
    'BinkMemory': 'Video', 'LocalizedStrings': 'Text (translations)', 'SwfMovie': 'Menu / HUD screen',
    'Dx10PixelShader': 'Shader', 'Dx10VertexShader': 'Shader', 'Dx9PixelShader': 'Shader', 'Dx9VertexShader': 'Shader',
}

FOLDER_NAMES = {
    'levels': 'Maps and missions', 'async': 'Loaded during play', 'weapon': 'Weapons', 'weapons': 'Weapons',
    'handheld': 'Hand-held weapons', 'vehicles': 'Vehicles', 'characters': 'Soldiers and characters',
    'objects': 'Objects', 'sound': 'Sounds', 'sounds': 'Sounds', 'audio': 'Sounds', 'vo': 'Voice', 'voice': 'Voice',
    'textures': 'Pictures (textures)', 'animations': 'Animations', 'fx': 'Effects', 'effects': 'Effects',
    'ui': 'Menus and HUD', 'menu': 'Menus', 'persistence': 'Unlocks and stats', 'shaders': 'Shaders',
    'terrain': 'Terrain', 'dist': 'Game data', 'win32': 'PC data', 'xenon': 'Xbox data', 'ps3': 'PS3 data',
    'common': 'Shared', 'sp_common': 'Single-player (shared)', 'mp_common': 'Multiplayer (shared)',
    'levels-common': 'Maps (shared)', 'gameplay': 'Gameplay', 'kits': 'Kits (classes)', 'props': 'Props',
}


def easy_name(text, is_archive=False):
    """A friendlier label for a folder or archive name (Easy names)."""
    low = text.lower()
    if is_archive:
        low = re.sub(r'-0+$', '', low)
        if low in ('level', 'level-00'):
            return 'Map (main)'
        if low.startswith('reduced-level'):
            return 'Map'
    if low in FOLDER_NAMES:
        return FOLDER_NAMES[low]
    m = re.match(r'^(sp|mp)_(\d+)(?:_(.*))?$', low)
    if m:
        kind = 'Single-player' if m.group(1) == 'sp' else 'Multiplayer'
        rest = (m.group(3) or '').replace('_', ' ').title()
        return '%s %s%s' % (kind, m.group(2), (': ' + rest) if rest else '')
    w = re.match(r'^(?:(sp|ai)_)?(?:(bu|us|ru|mec|jap|ger|uk)_)?(?:(sp|ai)_)?(?:(rif|rgl|lmg|hmg|smg|shg|sni|hg|at)_)?'
                 r'([a-z0-9][a-z0-9_.-]*)$', low)
    if w and (w.group(2) or w.group(4)) and not is_archive:
        # weapon names: model first, then the class; the side and AI/campaign copies in brackets
        model = MODEL_NAMES.get(w.group(5)) or easy_name(w.group(5))
        model = re.sub(r'\b(\w+) \1\b', r'\1', model, flags=re.I)
        cls = {'sni': 'Sniper Rifle', 'at': 'Rocket Launcher'}.get(w.group(4)) or EASY_WORDS.get(w.group(4) or '', '')
        if cls and cls.lower() in model.lower():
            cls = ''
        side = {'us': 'US', 'ru': 'Russian', 'mec': 'MEC', 'jap': 'Japanese', 'ger': 'German',
                'uk': 'British'}.get(w.group(2) or '')
        extra = [x for x in (side, {'sp': 'campaign', 'ai': 'AI'}.get(w.group(1) or w.group(3) or '')) if x]
        return ' '.join(x for x in (model, cls) if x) + (' (%s)' % ', '.join(extra) if extra else '')
    pretty = re.sub(r'_s$', '', low).replace('_', ' ').replace('-', ' ').strip()
    pretty = {'guadal canal': 'guadalcanal'}.get(pretty, pretty)
    if not pretty:
        return text
    return ' '.join(EASY_WORDS.get(w, w.title() if not re.match(r'^[a-z]+\d', w) else w.upper())
                    for w in pretty.split())


MODEL_NAMES = {
    'mp443grach': 'MP-443 Grach', 'usas-12': 'USAS-12', 'an94abakan': 'AN-94 Abakan', 'aks74u': 'AKS-74U',
    'aek971': 'AEK-971', 'fnminimi': 'FN Minimi', 'imiuzi': 'Uzi', 'pp2000': 'PP-2000', 'mp412rex': 'MP-412 Rex',
    'vssvintores': 'VSS Vintorez', 'steyraug': 'Steyr AUG', 'carlgustaf': 'Carl Gustav', 'rpg7': 'RPG-7',
    'sv98': 'SV-98', 'saiga12': 'Saiga 12', 'toz194': 'TOZ-194', '870mcs': '870 MCS', 'spas15': 'SPAS-15',
    'neostead': 'Neostead', 'qby88': 'QBU-88', 'gol': 'GOL', 'ump': 'UMP', '9a91': '9A-91', 'gp30': 'GP-30',
    'm16a2': 'M16A2', 'mg36': 'MG36', 'm1911': 'M1911', 'kord': 'Kord',
}


EASY_WORDS = {
    'jap': 'Japanese', 'us': 'US', 'gren': 'Grenade', 'rgl': 'Rifle + Grenade Launcher', 'expack': 'Explosives Pack',
    'ondemand': 'On-demand', 'm1garand': 'M1 Garand', 'type97': 'Type 97', 'type5': 'Type 5', 'shingunto': 'Shin Gunto',
    'springfield1903': 'Springfield 1903', 'nambu100': 'Nambu Type 100', 'longknife': 'Long Knife', 'vo': 'Voice',
    'hg': 'Handgun', 'smg': 'SMG', 'lmg': 'Machine Gun', 'hmg': 'Heavy Machine Gun', 'sni': 'Sniper', 'rif': 'Rifle',
    'shg': 'Shotgun', 'at': 'Anti-tank', 'sp': 'Single-player', 'mp': 'Multiplayer', 'ui': 'Menus', 'fx': 'Effects',
    'en': 'English', 'pineapple': 'Pineapple', 'ru': 'Russian', 'mec': 'MEC', 'bu': 'BU',
}


def friendly_type(name, typ):
    if typ == '<non-resource>':
        ext = os.path.splitext(name)[1] or 'no extension'
        if EASY[0] and ext.lower() == '.dbx':
            return 'Settings data (.dbx)'
        return 'data (%s)' % ext
    if typ == '*deleted*':
        return 'deleted marker'
    if EASY[0]:
        return TYPE_NAMES.get(typ, typ)
    return typ


def program_dir():
    """The folder Workbench runs from: the .exe's folder for the Windows build, else the one with BCWorkbench.pyw."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def human_size(n):
    for unit in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return ('%d %s' % (n, unit)) if unit == 'bytes' else ('%.1f %s' % (n, unit))
        n /= 1024.0


def open_in_explorer(path):
    try:
        if sys.platform.startswith('win'):
            if os.path.isfile(path):
                subprocess.Popen('explorer /select,"%s"' % os.path.normpath(path))
            else:
                os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', '-R', path])
        else:
            subprocess.Popen(['xdg-open', os.path.dirname(path) if os.path.isfile(path) else path])
    except Exception:
        pass


GAME_NAMES = {'bc2': 'Bad Company 2', 'bc1': 'Bad Company 1', '1943': 'Battlefield 1943'}


def detect_game(folder, archives=()):
    """Which game a folder holds: 'bc2', 'bc1', '1943' or None. Uses the loaded archive list when there is one."""
    names = ' '.join(a.lower() for a in archives)
    low = folder.replace('\\', '/').lower()
    if names:
        if 'sp_01_greenacres' in names or 'traitor_of_zabograd' in names:
            return 'bc1'
        if any(w in names for w in ('wake', 'iwo', 'guadal', 'coral')):
            return '1943'
        if 'win32/' in names or 'sp_005' in names or 'mp_001' in names:
            return 'bc2'
    if '1943' in low:
        return '1943'
    if 'bad company 2' in low or 'bfbc2' in low or 'company 2' in low:
        return 'bc2'
    if 'bad company' in low or 'bfbc' in low:
        return 'bc1'
    return None


def game_label(folder, kind):
    name = GAME_NAMES.get(kind) or os.path.basename(folder.rstrip('/\\')) or folder
    return name + ' (PC Recomp)' if kind in ('bc1', '1943') else name


class App(object):
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self._ui_thread = threading.current_thread()
        self.index = None
        self.archive_cache = {}
        self.node_info = {}         # tree item -> dict
        self.busy = False
        self.job_queue = []      # exclusive jobs waiting their turn: (label, work, done)
        self.pending = {}        # mod package -> 'on' / 'off' / 'delete' while queued or running
        self._busy_label = ''
        self.settings_path = os.path.join(settings_dir(), 'settings.json')
        self.settings = self._load_settings()
        self.current = None         # selected file: (archive rel/abs, entry name)

        root.title('%s %s' % (APP_NAME, VERSION))
        if sys.platform.startswith('win'):
            try:   # the grenade-and-wrench icon, for this window and every dialog
                root.iconbitmap(default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icon.ico'))
            except Exception:
                pass
        root.geometry(self.settings.get('geometry', '1280x800'))
        root.minsize(900, 560)
        root.protocol('WM_DELETE_WINDOW', self._on_close)
        mode = self.settings.get('theme', 'system')
        self.dark = self.windows_prefers_dark() if mode == 'system' else (mode == 'dark')
        if self.dark:
            root.withdraw()                 # draw nothing until the dark title bar and colours are in place
        self._build_ui()
        if self.dark:
            self.set_dark(True)
            root.update_idletasks()
            root.deiconify()
            self.root.after(50, lambda: self._title_bar(self.root))
        self.root.after(100, self._poll)
        self._offered = None          # version already offered this session (Not Now)
        self._available = None        # newest release found, if newer than this copy
        if self.settings.get('check_updates', True):
            self.root.after(3000, self._periodic_update_check)
        last = self.settings.get('game_folder')
        self._fill_game_tabs(last)
        if last and os.path.isdir(last):
            self.root.after(200, lambda: self.load_game(last))
        else:
            self.log('Welcome. Use "Open Game Folder" to load your game, or "Open Archive File" for a single .fbrb.')

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        style = ttk.Style()
        self._light_theme = 'vista' if sys.platform.startswith('win') and 'vista' in style.theme_names() else 'clam'
        try:
            style.theme_use(self._light_theme)
        except tk.TclError:
            pass
        style.configure('Treeview', rowheight=22)
        style.configure('Hint.TLabel', foreground='#555')
        if getattr(self, 'dark', False):
            self.set_dark(True)            # styles + option database before any widget is created
        self.root.bind_class('Toplevel', '<Map>', self._on_toplevel_map, '+')
        self.root.bind_class('Treeview', '<<TreeviewSelect>>', self._paint_selection, '+')

        # game tabs: one per game folder you've opened; click to switch
        gbar = ttk.Frame(self.root, padding=(6, 6, 6, 0))
        gbar.pack(fill='x')
        self.game_tabs = ttk.Notebook(gbar, height=0)
        self.game_tabs.pack(side='left', fill='x', expand=True)
        self._tab_folders = []           # folder per tab, in tab order
        self._tab_lock = False
        self.game_tabs.bind('<<NotebookTabChanged>>', self._game_tab_changed)
        self.game_tabs.bind('<Button-3>', self._game_tab_menu)
        ttk.Button(gbar, text='+ Add Game...', command=self.ask_game_folder).pack(side='left', padx=(6, 0))

        # row 1: play + game/archive actions; row 2: search. Two rows so nothing gets cut off on narrow windows.
        bar = ttk.Frame(self.root, padding=(6, 6, 6, 2))
        bar.pack(fill='x')
        self.btn_play = ttk.Button(bar, text='Play Game', command=self.play_game)
        self.btn_play.pack(side='left')
        self.btn_play_more = ttk.Button(bar, text='...', width=3, command=self.game_settings)
        self.btn_play_more.pack(side='left', padx=(2, 0))
        # Project Rome tools: experimental, opened with Ctrl+Shift+R (button only if turned on there)
        self.btn_rome = ttk.Button(bar, text='Project Rome...', command=self.rome_window)
        if self.settings.get('rome_button'):
            self.btn_rome.pack(side='left', padx=(4, 0), after=self.btn_play_more)
        self.root.bind_all('<Control-Shift-P>', lambda e: self.publish_window())
        self.root.bind_all('<Control-Shift-p>', lambda e: self.publish_window())
        self.root.bind_all('<Control-Shift-A>', lambda e: self.research_window())
        self.root.bind_all('<Control-Shift-a>', lambda e: self.research_window())
        self.root.bind_all('<Control-Shift-R>', lambda e: self.rome_window())
        self.root.bind_all('<Control-Shift-r>', lambda e: self.rome_window())
        ttk.Button(bar, text='Game Settings...', command=self.graphics_settings).pack(side='left', padx=(4, 0))
        ttk.Separator(bar, orient='vertical').pack(side='left', fill='y', padx=10)
        ttk.Button(bar, text='Open Game Folder...', command=self.ask_game_folder).pack(side='left')
        ttk.Button(bar, text='Open Archive File...', command=self.ask_archive_file).pack(side='left', padx=(4, 0))
        ttk.Button(bar, text='Rescan', command=self.rescan).pack(side='left', padx=(4, 0))
        self.btn_updates = ttk.Button(bar, text='Updates...', command=self.updates_dialog)
        self.btn_updates.pack(side='right')
        ttk.Button(bar, text='App Settings...', command=self.app_settings).pack(side='right', padx=(0, 4))
        ttk.Separator(bar, orient='vertical').pack(side='left', fill='y', padx=10)
        ttk.Label(bar, text='Find files:').pack(side='left')
        self.search_var = tk.StringVar()
        ttk.Button(bar, text='Search', command=self.do_search).pack(side='right', padx=(0, 10))
        ent = ttk.Entry(bar, textvariable=self.search_var, width=12)
        ent.pack(side='left', padx=4, fill='x', expand=True)
        ent.bind('<Return>', lambda e: self.do_search())
        self._add_edit_menu(ent)
        self.status_var = tk.StringVar(value='No game folder loaded')
        # status bar is packed before the panes (at the bottom) so it never gets squeezed out
        sbar = ttk.Frame(self.root, padding=(6, 0, 6, 6))
        sbar.pack(side='bottom', fill='x')
        ttk.Label(sbar, textvariable=self.status_var, style='Hint.TLabel', width=60, anchor='w').pack(side='left')
        self.progress = ttk.Progressbar(sbar, mode='determinate')
        self.progress.pack(side='left', fill='x', expand=True)

        main = ttk.PanedWindow(self.root, orient='vertical')
        main.pack(fill='both', expand=True, padx=6, pady=(2, 6))
        top = ttk.PanedWindow(main, orient='horizontal')
        main.add(top, weight=5)

        # left: browse + search results
        lcol = ttk.PanedWindow(top, orient='vertical')     # tabs over the event log
        top.add(lcol, weight=3)
        self._lcol, self._top = lcol, top
        left = ttk.Notebook(lcol)
        lcol.add(left, weight=5)
        self.left_tabs = left
        bf = ttk.Frame(left)
        left.add(bf, text='Game Files')
        ebar = ttk.Frame(bf)
        ebar.pack(fill='x', pady=(2, 2))
        self.easy_var = tk.BooleanVar(value=bool(self.settings.get('easy_names', False)))
        EASY[0] = self.easy_var.get()
        ttk.Checkbutton(ebar, text='Easy names (plain-English labels in every tab)', variable=self.easy_var,
                        command=self._easy_changed).pack(side='left')
        tbox = self._scrolled_box(bf)
        tbox.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(tbox, columns=('type', 'size'), selectmode='browse')
        self.tree.heading('#0', text='Name')
        self.tree.heading('type', text='Type')
        self.tree.heading('size', text='Size')
        self.tree.column('#0', width=330, minwidth=200)
        self.tree.column('type', width=160, stretch=False)
        self.tree.column('size', width=80, anchor='e', stretch=False)
        self._add_scrollbars(tbox, self.tree)
        self.tree.bind('<<TreeviewOpen>>', self._on_open)
        self.tree.bind('<<TreeviewSelect>>', self._on_select)

        sf = ttk.Frame(left)
        left.add(sf, text='Search')
        rbox = self._scrolled_box(sf)
        self.results = ttk.Treeview(rbox, columns=('file', 'archive', 'type', 'size'), show='headings', selectmode='browse')
        for c, t, w, st in (('file', 'File', 260, True), ('archive', 'Archive', 300, True),
                            ('type', 'Type', 110, False), ('size', 'Size', 80, False)):
            self.results.heading(c, text=t)
            self.results.column(c, width=w, stretch=st, anchor='e' if c == 'size' else 'w')
        self._result_rows = {}
        self._add_scrollbars(rbox, self.results)
        self.results.bind('<<TreeviewSelect>>', self._on_result_select)
        self.results.bind('<Double-1>', self._on_result_double)
        rbar = ttk.Frame(sf)
        rbar.pack(side='bottom', fill='x')
        rbox.pack(fill='both', expand=True)
        ttk.Button(rbar, text='Save List...', command=self.save_results).pack(side='left', pady=(4, 0))
        ttk.Button(rbar, text='Copy List', command=self.copy_results).pack(side='left', padx=(4, 0), pady=(4, 0))
        # the Search tab only shows while there are results (Find files, top right); Close hides it again
        ttk.Button(rbar, text=u'Close Results \u2715', command=lambda: (self.left_tabs.select(0),
                                                                        self.left_tabs.hide(sf))).pack(
            side='right', pady=(4, 0))
        self._search_frame = sf
        rmenu = tk.Menu(self.root, tearoff=0)
        rmenu.add_command(label='Copy file name', command=lambda: self._copy_result_field(1))
        rmenu.add_command(label='Copy archive path', command=lambda: self._copy_result_field(0))
        rmenu.add_separator()
        rmenu.add_command(label='Copy whole list', command=self.copy_results)

        def popup(evt):
            row = self.results.identify_row(evt.y)
            if row:
                self.results.selection_set(row)
            rmenu.tk_popup(evt.x_root, evt.y_root)
        self.results.bind('<Button-3>', popup)

        mtop = ttk.Frame(left)
        left.add(mtop, text='Mods')
        self._mods_tab = mtop
        self.mods_nb = ttk.Notebook(mtop)       # Installed | Claude's Mods
        self.mods_nb.pack(fill='both', expand=True)
        mf = ttk.Frame(self.mods_nb)
        self.mods_nb.add(mf, text='Installed')
        mbar = ttk.Frame(mf)
        mbar.pack(fill='x', pady=(4, 4))
        ttk.Button(mbar, text='Install Mod...', command=self.install_mod).pack(side='left')
        self.btn_get_mod = ttk.Button(mbar, text=u'Download Mod \u25be', command=self.download_mod_menu)
        self.btn_get_mod.pack(side='left', padx=(4, 0))
        self.btn_update = ttk.Button(mbar, text='Update Mod...', command=self.update_mod_pick, state='disabled')
        self.btn_update.pack(side='left', padx=(4, 0))
        self.btn_up = ttk.Button(mbar, text=u'\u2191 Move Up', command=lambda: self.move_mod(-1), state='disabled')
        # moving is done with the arrows in each row's Move column (and Ctrl+Up / Ctrl+Down)
        self.btn_down = ttk.Button(mbar, text=u'\u2193 Move Down', command=lambda: self.move_mod(1), state='disabled')
        self.btn_fix_order = ttk.Button(mbar, text='Auto Sort', command=self.fix_order)
        self.btn_fix_order.pack(side='left', padx=(4, 0))
        ttk.Button(mbar, text='Check for Updates', command=self.check_builds).pack(side='left', padx=(8, 0))
        self.btn_update_all = ttk.Button(mbar, text='Update All', style='Update.TButton',
                                         command=self.update_all_builds)

        try:
            ttk.Style().configure('Update.TButton', foreground='#000000', background='#f2c200')
            ttk.Style().map('Update.TButton', background=[('active', '#ffd84d')])
        except tk.TclError:
            pass
        self.btn_toggle = ttk.Button(mbar, text='Disable', command=self.toggle_mod, state='disabled', width=9)
        self._trash_icon = self._make_trash_icon()
        self.btn_uninstall = ttk.Button(mbar, text='Delete', image=self._trash_icon, compound='left',
                                        command=self.uninstall_mod, state='disabled')   # not shown: trash can per row
        # second row: making and converting mod packages
        mbar2 = ttk.Frame(mf)
        mbar2.pack(fill='x', pady=(0, 4))
        ttk.Button(mbar2, text='Mod Library...', command=self.library_window).pack(side='left', padx=(0, 8))
        ttk.Button(mbar2, text='Create Mod Package...', command=self.create_mod_dialog).pack(side='left')
        ttk.Button(mbar2, text='Import from Mod Loader...', command=self.import_dialog).pack(side='left', padx=(4, 0))
        ttk.Button(mbar2, text='Export for Mod Loader...', command=self.export_modloader).pack(side='left', padx=(4, 0))
        mbox = self._scrolled_box(mf)
        self.mod_list = ttk.Treeview(mbox, columns=('on', 'upd', 'num', 'mv', 'name', 'version', 'author', 'archives', 'when'),
                                     show='tree headings', selectmode='extended')
        self.mod_list.tag_configure('off', foreground='#999')
        # the tree column (#0) holds each row's trash can
        self.mod_list.heading('#0', text='')
        self.mod_list.column('#0', width=34, minwidth=34, stretch=False, anchor='center')
        for c, t, w, st in (('on', 'On', 40, False), ('upd', '', 74, False), ('num', '#', 34, False), ('mv', u'Move', 52, False), ('name', 'Mod', 220, True), ('version', 'Version', 60, False),
                            ('author', 'Author', 100, False), ('archives', 'Archives', 70, False),
                            ('when', 'Installed', 120, False)):
            self.mod_list.heading(c, text=t)
            self.mod_list.column(c, width=w, stretch=st, anchor='center' if c in ('on', 'upd', 'num', 'mv') else 'w')
        self._add_scrollbars(mbox, self.mod_list)
        mbox.pack(fill='both', expand=True)
        self.mod_list.bind('<<TreeviewSelect>>', self._on_mod_select)
        self.mod_list.bind('<Button-1>', self._on_mod_click, add='+')
        # drag mod .zip files (or loose mod folders) from Explorer onto the list to install them
        self._drop_hooks = []
        for w in (self.mod_list, mf):
            try:
                h = filedrop.enable(w, self._files_dropped)
                if h:
                    self._drop_hooks.append(h)
            except Exception as ex:
                self.log('Drag and drop is not available here (%s).' % ex)
        self.mod_list.bind('<space>', lambda e: (self.toggle_mod(), 'break')[1])
        self.mod_list.bind('<Delete>', lambda e: (self.uninstall_mod(), 'break')[1])
        self.mod_list.bind('<Control-Up>', lambda e: (self.move_mod(-1), 'break')[1])
        self.mod_list.bind('<Control-Down>', lambda e: (self.move_mod(1), 'break')[1])
        self.mod_note = tk.StringVar(value='Open a game folder to manage mods.')
        ttk.Label(mf, textvariable=self.mod_note, style='Hint.TLabel', wraplength=520,
                  justify='left').pack(side='bottom', fill='x', pady=(4, 0), before=mbox)
        self.mods = None
        # Claude's Mods: the mods Claude built, kept in the research archive, ready to install
        cf = ttk.Frame(self.mods_nb)
        self.mods_nb.add(cf, text="Claude's Mods")
        self._cm_frame = cf
        cbar = ttk.Frame(cf)
        cbar.pack(fill='x', pady=(4, 4))
        self.btn_cm_install = ttk.Button(cbar, text='Install', command=self.install_claude_mod, state='disabled')
        self.btn_cm_install.pack(side='left')
        ttk.Button(cbar, text='Refresh List', command=lambda: self.check_builds(quiet=True)).pack(side='left',
                                                                                                padx=(4, 0))
        self.cm_show_all = tk.BooleanVar(value=False)
        ttk.Checkbutton(cbar, text='Show installed ones too', variable=self.cm_show_all,
                        command=self._fill_claude_mods).pack(side='left', padx=(12, 0))
        cbox = self._scrolled_box(cf)
        self.cm_list = ttk.Treeview(cbox, columns=('status', 'version', 'date', 'size'), selectmode='browse')
        for c, t, w, st in (('#0', 'Mod', 240, True), ('status', 'Status', 130, False), ('version', 'Version', 70, False),
                            ('date', 'Made', 90, False), ('size', 'Size', 70, False)):
            self.cm_list.heading(c, text=t)
            self.cm_list.column(c, width=w, stretch=st)
        self.cm_list.tag_configure('new', background='#d9f2d9', foreground='#000000')
        self.cm_list.tag_configure('upd', background='#fff2a8', foreground='#000000')
        self._add_scrollbars(cbox, self.cm_list)
        cbox.pack(fill='both', expand=True)
        self.cm_note = tk.StringVar(value='Mods I build for you show here. Open a game to see the ones for it.')
        ttk.Label(cf, textvariable=self.cm_note, style='Hint.TLabel', wraplength=520,
                  justify='left').pack(side='bottom', fill='x', pady=(4, 0), before=cbox)
        self.cm_list.bind('<<TreeviewSelect>>', self._on_cm_select)
        self.cm_list.bind('<Double-1>', lambda e: self.install_claude_mod())
        self._cm_rows = {}

        # Weapons, Vehicles, Assets, Campaign, Multiplayer, Unused
        self.extra = browse.ExtraTabs(self, left, (detect_game, game_label, settings_dir, human_size))
        left.hide(self._search_frame)

        # right: details + actions + preview
        right = ttk.Frame(top)
        top.add(right, weight=5)
        det = ttk.LabelFrame(right, text='Selected', padding=6)
        det.pack(fill='x')
        self.detail_vars = {}
        for i, key in enumerate(('File', 'Archive', 'Type', 'Size')):
            ttk.Label(det, text=key + ':').grid(row=i, column=0, sticky='w')
            v = tk.StringVar(value='')
            self.detail_vars[key] = v
            ttk.Label(det, textvariable=v).grid(row=i, column=1, sticky='w', padx=(6, 0))
        det.columnconfigure(1, weight=1)

        acts = ttk.Frame(right, padding=(0, 6))
        acts.pack(fill='x')
        self.btn_export = ttk.Button(acts, text='Export File...', command=self.export_file, state='disabled')
        self.btn_export.pack(side='left')
        self.btn_xml = ttk.Button(acts, text='Export as XML...', command=self.export_xml, state='disabled')
        self.btn_xml.pack(side='left', padx=(4, 0))
        self.btn_edit = ttk.Button(acts, text='Edit dbx...', command=self.edit_dbx, state='disabled')
        self.btn_edit.pack(side='left', padx=(4, 0))
        self.btn_copies = ttk.Button(acts, text='Find All Copies', command=self.find_copies, state='disabled')
        self.btn_copies.pack(side='left', padx=(4, 0))
        self.btn_extract = ttk.Button(acts, text='Extract Archive...', command=self.extract_archive, state='disabled')
        self.btn_extract.pack(side='left', padx=(4, 0))
        self.btn_show = ttk.Button(acts, text='Show in Folder', command=self.show_archive, state='disabled')
        self.btn_show.pack(side='left', padx=(4, 0))
        acts2 = ttk.Frame(right, padding=(0, 0, 0, 6))
        acts2.pack(fill='x')
        self.btn_replace = ttk.Button(acts2, text='Replace Everywhere...', command=self.replace_everywhere, state='disabled')
        self.btn_replace.pack(side='left')
        ttk.Button(acts2, text='Restore Backups...', command=self.restore_backups).pack(side='left', padx=(4, 0))
        ttk.Label(acts2, text='Changes game files (originals backed up).', style='Hint.TLabel').pack(side='left', padx=(8, 0))

        pv = ttk.LabelFrame(right, text='Preview', padding=4)
        pv.pack(fill='both', expand=True)
        findbar = ttk.Frame(pv)
        findbar.pack(fill='x')
        ttk.Label(findbar, text='Find in preview:').pack(side='left')
        self.find_var = tk.StringVar()
        fe = ttk.Entry(findbar, textvariable=self.find_var, width=30)
        fe.pack(side='left', padx=4)
        fe.bind('<Return>', lambda e: self.find_in_preview())
        self._add_edit_menu(fe)
        ttk.Button(findbar, text='Next', command=self.find_in_preview).pack(side='left')
        # Text | Picture switch: stays as chosen while you click through files
        mode = self.settings.get('preview_mode') or ('media' if self.settings.get('auto_media') else 'text')
        self.preview_mode = tk.StringVar(value=mode)
        mediabar = ttk.Frame(pv)
        mediabar.pack(fill='x', pady=(3, 0))
        self.mediabar = mediabar
        ttk.Label(mediabar, text='Show:').pack(side='left', padx=(0, 4))
        for val, label in (('text', 'Text'), ('media', 'Picture / 3D')):
            ttk.Radiobutton(mediabar, text=label, value=val, variable=self.preview_mode, style='Toolbutton',
                            command=self._preview_mode_changed).pack(side='left', padx=(0, 2))
        self.btn_media_save = ttk.Button(mediabar, text='Save as PNG...', command=self.save_media)
        self.btn_media_wav = ttk.Button(mediabar, text='Replace with WAV...', command=self.replace_sound)
        self.media_note = tk.StringVar()
        ttk.Label(mediabar, textvariable=self.media_note, style='Hint.TLabel').pack(side='left', padx=(8, 0))
        self._media_target = None
        self._mesh_folders = None
        self._media_result = None
        self._av = media.Player()
        self._av_job = None          # after() id of the play cursor / video frame timer
        self._av_reader = None
        self.text_box = ttk.Frame(pv)
        self.text_box.pack(fill='both', expand=True)
        self.media_view = viewer.MediaView(pv, dark=getattr(self, 'dark', False))
        self.preview = tk.Text(self.text_box, wrap='none', font=('Consolas', 10), undo=False)
        pys = ttk.Scrollbar(self.text_box, orient='vertical', command=self.preview.yview)
        pxs = ttk.Scrollbar(self.text_box, orient='horizontal', command=self.preview.xview)
        self.preview.configure(yscrollcommand=pys.set, xscrollcommand=pxs.set)
        pxs.pack(side='bottom', fill='x')
        pys.pack(side='right', fill='y')
        self.preview.pack(side='left', fill='both', expand=True)
        self._wheel(self.preview)
        self.preview.tag_configure('found', background='#ffe27a')
        self._add_edit_menu(self.preview, readonly=True)
        self.preview.tag_configure('tag', foreground='#1f4fbf')
        self.preview.tag_configure('attr', foreground='#a0522d')
        self._set_preview('')

        # bottom: event log
        lf = ttk.LabelFrame(lcol, text='Event Log', padding=2)
        lcol.add(lf, weight=1)
        self.root.after(400, self._place_sash)
        self.logbox = tk.Text(lf, height=6, wrap='word', font=('Consolas', 9), state='disabled')
        ls = ttk.Scrollbar(lf, orient='vertical', command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=ls.set)
        lbtn = ttk.Frame(lf)
        lbtn.pack(side='bottom', fill='x')
        ttk.Button(lbtn, text='Send Log to Claude', command=self.send_log).pack(side='left', pady=(2, 0))
        ttk.Button(lbtn, text='Save Log...', command=self.save_log).pack(side='left', padx=(4, 0), pady=(2, 0))
        ttk.Button(lbtn, text='Copy Log', command=lambda: (self._to_clipboard(self.logbox.get('1.0', 'end')),
                                                           self.log('Event log copied to the clipboard.'))).pack(side='left', padx=(4, 0), pady=(2, 0))
        ttk.Label(lbtn, text='Also saved automatically to %s' % os.path.join(settings_dir(), 'eventlog.txt'),
                  style='Hint.TLabel').pack(side='left', padx=(8, 0))
        self.logbox.pack(side='left', fill='both', expand=True)
        ls.pack(side='right', fill='y')
        self._add_edit_menu(self.logbox, readonly=True)



    # ---------------------------------------------------------------- dark mode
    DARK = {'bg': '#1f2023', 'panel': '#2a2c30', 'field': '#17181a', 'fg': '#e4e4e4', 'hint': '#9aa0a6',
            'sel': '#2f5a8f', 'border': '#3a3d42', 'off': '#6b6f75', 'accent': '#4a8ad6',
            'tag': '#7fb2ff', 'attr': '#e0a96d', 'found': '#806a1a'}
    LIGHT = {'field': 'white', 'fg': 'black', 'log': '#f7f7f7', 'tag': '#1f4fbf', 'attr': '#a0522d',
             'found': '#ffe27a', 'hint': '#555'}

    def set_dark(self, dark):
        if hasattr(self, 'media_view'):
            self.media_view.set_dark(dark)
        self.dark = bool(dark)
        style = ttk.Style()
        if self.dark:
            p = self.DARK
            style.theme_use('clam')
            style.configure('.', background=p['bg'], foreground=p['fg'], fieldbackground=p['field'],
                            bordercolor=p['border'], lightcolor=p['panel'], darkcolor=p['panel'],
                            troughcolor=p['field'], selectbackground=p['sel'], selectforeground=p['fg'],
                            insertcolor=p['fg'], arrowcolor=p['fg'], focuscolor=p['sel'])
            style.map('.', background=[('disabled', p['bg']), ('active', p['panel'])],
                      foreground=[('disabled', p['off'])])
            style.configure('TButton', background=p['panel'], padding=(8, 3))
            style.map('TButton', background=[('pressed', '#3a3d42'), ('active', '#34373b'), ('disabled', p['bg'])],
                      foreground=[('disabled', p['off'])])
            style.configure('Treeview', background=p['field'], fieldbackground=p['field'], foreground=p['fg'],
                            rowheight=22)
            style.map('Treeview', background=[('disabled', p['bg']), ('selected', p['sel']), ('!selected', p['field'])],
                      foreground=[('disabled', p['off']), ('selected', 'white')],
                      fieldbackground=[('!disabled', p['field'])])
            self._row_colors = {'row': dict(background=p['field']),
                                'sel': dict(background=p['sel'], foreground='white')}
            ROW_COLORS.clear()
            ROW_COLORS.update(self._row_colors)
            style.configure('Treeview.Heading', background=p['panel'], foreground=p['fg'], relief='flat')
            style.map('Treeview.Heading', background=[('active', '#34373b')])
            style.configure('TNotebook', background=p['bg'], bordercolor=p['border'])
            style.configure('TNotebook.Tab', background=p['panel'], foreground=p['fg'], padding=(10, 3))
            style.map('TNotebook.Tab', background=[('selected', p['bg'])], foreground=[('selected', 'white')])
            for w in ('TEntry', 'TCombobox', 'TSpinbox'):
                style.configure(w, fieldbackground=p['field'], foreground=p['fg'], background=p['panel'])
                style.map(w, fieldbackground=[('readonly', p['field']), ('disabled', p['bg'])],
                          foreground=[('disabled', p['off'])])
            style.configure('TCheckbutton', background=p['bg'], indicatorbackground=p['field'],
                            indicatorforeground=p['fg'])
            for w in ('TCheckbutton', 'TRadiobutton'):
                style.configure(w, background=p['bg'], foreground=p['fg'], indicatorbackground=p['field'],
                                indicatorforeground=p['fg'])
                style.map(w, background=[('active', p['bg'])],
                          indicatorbackground=[('selected', p['sel']), ('active', p['panel'])])
            style.configure('TLabelframe', background=p['bg'], bordercolor=p['border'])
            style.configure('TLabelframe.Label', background=p['bg'], foreground=p['fg'])
            style.configure('Vertical.TScrollbar', background=p['panel'], troughcolor=p['field'], arrowcolor=p['fg'])
            style.configure('Horizontal.TScrollbar', background=p['panel'], troughcolor=p['field'], arrowcolor=p['fg'])
            style.configure('TProgressbar', background=p['accent'], troughcolor=p['field'])
            style.configure('Hint.TLabel', foreground=p['hint'])
            text = dict(background=p['field'], foreground=p['fg'], insertbackground=p['fg'],
                        selectbackground=p['sel'], selectforeground='white')
            log_bg, win_bg = p['field'], p['bg']
            menu = dict(background=p['panel'], foreground=p['fg'], activebackground=p['sel'],
                        activeforeground='white')
            colors = p
        else:
            p = self.LIGHT
            try:
                style.theme_use(self._light_theme)
            except tk.TclError:
                pass
            style.configure('Treeview', rowheight=22)
            style.configure('Hint.TLabel', foreground=p['hint'])
            self._row_colors = None
            ROW_COLORS.clear()
            text = dict(background=p['field'], foreground=p['fg'], insertbackground=p['fg'],
                        selectbackground='#3399ff', selectforeground='white')
            log_bg, win_bg = p['log'], None
            menu = dict(background='SystemMenu' if sys.platform.startswith('win') else '#ececec',
                        foreground='black', activebackground='#3399ff', activeforeground='white')
            colors = p
        # plain Tk widgets (text boxes, lists, menus) don't follow ttk styles: set them directly,
        # and in the option database so dialogs opened later match too
        for opt, val in (('background', text['background']), ('foreground', text['foreground']),
                         ('insertBackground', text['insertbackground']),
                         ('selectBackground', text['selectbackground']),
                         ('selectForeground', text['selectforeground'])):
            self.root.option_add('*Text.%s' % opt, val)
            self.root.option_add('*Listbox.%s' % opt, val)
            self.root.option_add('*TCombobox*Listbox.%s' % opt, val)
        for k, v in menu.items():
            self.root.option_add('*Menu.%s' % k, v)
        if win_bg:
            self.root.option_add('*Toplevel.background', win_bg)
        for w in self._all_widgets(self.root):
            cls = w.winfo_class()
            try:
                if cls in ('Text', 'Listbox'):
                    w.configure(**text)
                elif cls == 'Menu':
                    w.configure(**menu)
                elif cls in ('Tk', 'Toplevel'):
                    w.configure(background=win_bg or ('SystemButtonFace' if sys.platform.startswith('win')
                                                      else '#dcdad5'))
            except tk.TclError:
                pass
        try:
            self.logbox.configure(background=log_bg)
            self.preview.tag_configure('tag', foreground=colors['tag'])
            self.preview.tag_configure('attr', foreground=colors['attr'])
            self.preview.tag_configure('found', background=colors['found'])
        except (AttributeError, tk.TclError):
            pass
        for w in [self.root] + [x for x in self._all_widgets(self.root) if x.winfo_class() == 'Toplevel']:
            self._title_bar(w)

    @staticmethod
    def windows_prefers_dark():
        """True when Windows is set to dark mode for apps (Settings > Personalization > Colors)."""
        if not sys.platform.startswith('win'):
            return False
        try:
            try:
                import winreg
            except ImportError:
                import _winreg as winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                               r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize')
            val, _t = winreg.QueryValueEx(k, 'AppsUseLightTheme')
            winreg.CloseKey(k)
            return val == 0
        except Exception:
            return False

    def app_settings(self):
        d = tk.Toplevel(self.root)
        d.title('App Settings')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        box = ttk.LabelFrame(f, text='Appearance', padding=10)
        box.pack(fill='x')
        mode = tk.StringVar(value=self.settings.get('theme', 'system'))
        for val, label in (('system', 'Match Windows (follows Light/Dark in Windows settings)'),
                           ('light', 'Light'), ('dark', 'Dark')):
            ttk.Radiobutton(box, text=label, value=val, variable=mode).pack(anchor='w', pady=1)
        ttk.Label(box, text='Workbench restarts to change its look. "Match Windows" is checked each time it starts.',
                  style='Hint.TLabel', wraplength=380, justify='left').pack(anchor='w', pady=(6, 0))
        before = self.settings.get('theme', 'system')
        nbox = ttk.LabelFrame(f, text='Nexus Mods', padding=10)
        nbox.pack(fill='x', pady=(10, 0))
        ttk.Label(nbox, text='Personal API key (optional; lets the Mod Library ask Nexus for new versions). On '
                             'nexusmods.com: account settings, "API Keys", Personal API Key.', style='Hint.TLabel',
                  wraplength=380, justify='left').pack(anchor='w')
        nkey = tk.StringVar(value=self.settings.get('nexus_api_key', ''))
        ttk.Entry(nbox, textvariable=nkey, width=48, show=u'\u2022').pack(fill='x', pady=(4, 0))

        def ok():
            new = mode.get()
            if nkey.get().strip() != self.settings.get('nexus_api_key', ''):
                self.settings['nexus_api_key'] = nkey.get().strip()
                self._save_settings()
            d.destroy()
            if new == before:
                return
            self.settings['theme'] = new
            self._save_settings()
            if self.busy:
                messagebox.showinfo(APP_NAME, 'Saved. The new look is used the next time Workbench starts.')
            elif messagebox.askyesno(APP_NAME, 'Restart Bad Company Workbench now to use the new look?'):
                self.restart()
        b = ttk.Frame(f, padding=(0, 10, 0, 0))
        b.pack(fill='x')
        ttk.Button(b, text='OK', command=ok).pack(side='right')
        ttk.Button(b, text='Cancel', command=d.destroy).pack(side='right', padx=(0, 6))
        d.grab_set()

    def _paint_selection(self, evt):
        if not getattr(self, '_row_colors', None):
            return
        tv = evt.widget
        try:
            sel = set(tv.selection())
            for item in getattr(tv, '_sel_marked', set()) - sel:
                if tv.exists(item):
                    tv.item(item, tags=tuple(t for t in (tv.item(item, 'tags') or ()) if t != 'sel'))
            tv._sel_marked = sel
            for item in sel:
                tags = tv.item(item, 'tags')
                tags = tuple(tags) if tags else ()
                if 'sel' not in tags:
                    tv.item(item, tags=tags + ('sel',))
        except tk.TclError:
            pass

    def _all_widgets(self, w):
        out = [w]
        for c in w.winfo_children():
            out.extend(self._all_widgets(c))
        return out

    def _on_toplevel_map(self, evt):
        if getattr(self, 'dark', False) and evt.widget.winfo_class() == 'Toplevel':
            self._title_bar(evt.widget)

    def _title_bar(self, w):
        """Windows 10/11: dark window title bar to match."""
        if not sys.platform.startswith('win'):
            return
        try:
            import ctypes
            w.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(w.winfo_id())
            val = ctypes.c_int(1 if getattr(self, 'dark', False) else 0)
            for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (newer, older builds)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val),
                                                              ctypes.sizeof(val)) == 0:
                    break
            # SWP_NOSIZE|SWP_NOMOVE|SWP_NOZORDER|SWP_NOACTIVATE|SWP_FRAMECHANGED: repaint the title bar now
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x4 | 0x10 | 0x20)
        except Exception:
            pass

    # ---------------------------------------------------------------- helpers
    def log(self, msg):
        if threading.current_thread() is not self._ui_thread:   # Tk may only be touched from the UI thread
            self.q.put(('log', msg))
            return
        line = time.strftime('%H:%M:%S  ') + msg + '\n'
        try:
            fh = open(os.path.join(settings_dir(), 'eventlog.txt'), 'a')
            fh.write(time.strftime('%Y-%m-%d ') + line)
            fh.close()
        except Exception:
            pass
        self.logbox.configure(state='normal')
        self.logbox.insert('end', line)
        self.logbox.see('end')
        self.logbox.configure(state='disabled')

    def _run(self, label, work, done=None, exclusive=True):
        """Runs work() in a background thread; done(result) runs on the UI thread.

        exclusive jobs (scanning, extracting) run one at a time; previews do not wait for them.
        """
        if exclusive:
            if self.busy:
                self.job_queue.append((label, work, done))
                self.log('Queued: %s (%d waiting)' % (label.rstrip('.'), len(self.job_queue)))
                self._show_busy()
                return
            self.busy = True
            self._busy_label = label
            self._set_cursor('watch')
        self.status_var.set(label)
        if exclusive:
            self._show_busy()

        def target():
            try:
                res = work()
                self.q.put(('done', done, res, exclusive))
            except Exception as ex:
                self.q.put(('error', label, '%s\n%s' % (ex, traceback.format_exc()), exclusive))
        t = threading.Thread(target=target)
        t.daemon = True
        t.start()

    def _set_cursor(self, cur):
        try:
            self.root.configure(cursor=cur)
            for w in (getattr(self, 'mod_list', None), getattr(self, 'tree', None)):
                if w is not None:
                    w.configure(cursor=cur)
        except tk.TclError:
            pass

    def _show_busy(self):
        n = len(self.job_queue)
        if self.busy:
            self.status_var.set(self._busy_label + ('   (%d more waiting)' % n if n else ''))

    def _next_job(self):
        """Starts the next queued job, if any (called when an exclusive job ends)."""
        if self.job_queue and not self.busy:
            label, work, done = self.job_queue.pop(0)
            self.log('Starting queued job: %s' % label.rstrip('.'))
            self._run(label, work, done)

    def _still_working(self):
        self.status_var.set('Still working on the last change - please wait. (%s)' % self._busy_label)
        self.root.bell()

    def _progress(self, i, n, text=''):
        self.q.put(('progress', i, n, text))

    def _poll(self):
        """Handles messages from background jobs. Never lets an error stop it: if this loop died, finished
        jobs would never be noticed and queued jobs would never start."""
        try:
            while True:
                try:
                    item = self.q.get_nowait()
                except queue.Empty:
                    break
                try:
                    self._handle(item)
                except Exception:
                    tb = traceback.format_exc()
                    self.log('Problem while finishing a job: %s' % tb.strip().splitlines()[-1])
                    try:
                        self._write_error_log(tb)
                    except Exception:
                        pass
                    if item[0] in ('done', 'error') and item[3]:
                        self.busy = False
                        self._set_cursor('')
                        self.root.after(50, self._next_job)
        finally:
            self.root.after(100, self._poll)

    def _handle(self, item):
        if item[0] == 'progress':
            _, i, n, text = item
            self.progress['maximum'] = max(n, 1)
            self.progress['value'] = i
            if text:
                self.status_var.set('%d / %d  %s' % (i, n, text))
        elif item[0] == 'log':
            self.log(item[1])
        elif item[0] == 'done':
            if item[3]:
                self.busy = False
                self._set_cursor('')
            self.progress['value'] = 0
            try:
                if item[1]:
                    item[1](item[2])
            finally:
                if item[3]:
                    self.root.after(10, self._next_job)
        elif item[0] == 'error':
            if item[3]:
                self.busy = False
                self._set_cursor('')
            self.progress['value'] = 0
            self.status_var.set('Error')
            self.log('Problem during "%s": %s' % (item[1], item[2].splitlines()[0]))
            if item[3]:
                if not self.job_queue and self.pending:
                    self.pending.clear()          # nothing left that could finish them
                self.root.after(50, self._next_job)
            if getattr(self, 'mods', None):
                self._fill_mods()          # clear any hourglass left on the mod list
            self._write_error_log(item[2])
        elif item[0] == 'log':
            self.log(item[1])

    def _write_error_log(self, text):
        try:
            fh = open(os.path.join(settings_dir(), 'error.log'), 'a')
            fh.write(time.strftime('%Y-%m-%d %H:%M:%S\n') + text + '\n')
            fh.close()
        except Exception:
            pass

    def _load_settings(self):
        try:
            fh = open(self.settings_path)
            s = json.load(fh)
            fh.close()
            return s
        except Exception:
            return {}

    def _save_settings(self):
        try:
            self.settings['geometry'] = self.root.geometry()
            fh = open(self.settings_path, 'w')
            json.dump(self.settings, fh, indent=1)
            fh.close()
        except Exception:
            pass

    def _place_sash(self):
        """The divider between the tabs (with the event log) and the preview: where it was left, else 3/8."""
        try:
            w = self._top.winfo_width()
            if w > 200:
                self._top.sashpos(0, int(w * float(self.settings.get('left_frac', 0.5))))
        except (tk.TclError, ValueError):
            pass

    def _on_close(self):
        try:
            w = self._top.winfo_width()
            if w > 200:
                self.settings['left_frac'] = round(self._top.sashpos(0) / float(w), 3)
                self._save_settings()
        except (tk.TclError, AttributeError):
            pass
        if self.busy or self.job_queue:
            waiting = len(self.job_queue)
            if not messagebox.askyesno(APP_NAME, 'Workbench is still changing game files (%s%s).\n\n'
                                       'Closing now can leave an archive half written. Close anyway?'
                                       % (self._busy_label.rstrip('.'),
                                          ', %d more waiting' % waiting if waiting else '')):
                return
        self._save_settings()
        self.root.destroy()

    def _archive(self, path):
        a = self.archive_cache.get(path)
        if a is None:
            a = fbrb.Archive(path)
            if len(self.archive_cache) > 20:
                self.archive_cache.clear()
            self.archive_cache[path] = a
        return a

    def _abs_archive(self, arc):
        if os.path.isabs(arc):
            return arc
        return self.index.full_path(arc)

    # ---------------------------------------------------------------- loading
    def ask_game_folder(self):
        d = filedialog.askdirectory(title='Choose the game folder (the one with the .fbrb archives, e.g. ...\\Win32)',
                                    initialdir=self.settings.get('game_folder') or None)
        if d:
            self.load_game(d)

    def ask_archive_file(self):
        p = filedialog.askopenfilename(title='Open an .fbrb archive',
                                       filetypes=[('Frostbite archive', '*.fbrb'), ('All files', '*.*')])
        if p:
            self.add_single_archive(p)

    def rescan(self):
        if self.index:
            self.load_game(self.index.root)

    def load_game(self, folder):
        folder = os.path.abspath(folder)
        self.settings['game_folder'] = folder
        self._save_settings()
        cache = os.path.join(settings_dir(), 'index_%08x.json' % (zlib.crc32(folder.lower().encode('utf-8')) & 0xffffffff))
        self.log('Scanning %s for archives...' % folder)

        def work():
            return game.GameIndex(folder, cache).build(progress=lambda i, n, r: self._progress(i, n, r))

        def done(idx):
            self.index = idx
            self._remember_game(folder, idx)
            if self.mods and self.mods.index.root == idx.root:
                self.mods.index = idx
                self._fill_mods()
            else:
                self._init_mods()
            self.archive_cache.clear()
            self._fill_tree()
            self.extra.reset()
            n = len(idx.archives)
            self.status_var.set('%d archives, %d files' % (n, idx.file_count))
            self.log('Loaded %d archives with %d files from %s' % (n, idx.file_count, folder))
            for rel, err in sorted(idx.errors.items()):
                self.log('Could not read %s: %s' % (rel, err))
            if n == 0:
                messagebox.showinfo(APP_NAME, 'No .fbrb archives were found in that folder.\n\n'
                                    'Choose the folder that holds them, for example ...\\Win32 '
                                    'or the game folder itself.')
        self._run('Scanning archives...', work, done)

    # ---------------------------------------------------------------- game tabs
    def _games(self):
        g = self.settings.get('games')
        if not isinstance(g, list):
            g = []
            last = self.settings.get('game_folder')
            if last:
                g.append({'folder': last, 'kind': detect_game(last)})
            self.settings['games'] = g
        return g

    def _remember_game(self, folder, idx):
        kind = detect_game(folder, list(idx.archives))
        games = self._games()
        for g in games:
            if os.path.normcase(g['folder']) == os.path.normcase(folder):
                g['kind'] = kind
                break
        else:
            games.append({'folder': folder, 'kind': kind})
        self._save_settings()
        self._fill_game_tabs(folder)
        self.root.title('%s %s - %s' % (APP_NAME, VERSION, game_label(folder, kind)))

    def _fill_game_tabs(self, current=None):
        self._tab_lock = True
        try:
            for t in self.game_tabs.tabs():
                self.game_tabs.forget(t)
            self._tab_folders = []
            labels = [game_label(g['folder'], g.get('kind')) for g in self._games()]
            for g, label in zip(self._games(), labels):
                if labels.count(label) > 1:          # two copies of the same game: add the folder name
                    label += ' - ' + os.path.basename(g['folder'].rstrip('/\\'))
                self.game_tabs.add(ttk.Frame(self.game_tabs, height=1), text=label)
                self._tab_folders.append(g['folder'])
            if current:
                for i, f in enumerate(self._tab_folders):
                    if os.path.normcase(f) == os.path.normcase(current):
                        self.game_tabs.select(i)
        finally:
            self.root.after_idle(self._unlock_tabs)

    def _unlock_tabs(self):
        self._tab_lock = False

    def _current_tab(self):
        try:
            return self.game_tabs.index('current')
        except tk.TclError:
            return -1

    def _game_tab_changed(self, _evt=None):
        if self._tab_lock:
            return
        i = self._current_tab()
        if i < 0 or i >= len(self._tab_folders):
            return
        folder = self._tab_folders[i]
        if self.index and os.path.normcase(self.index.root) == os.path.normcase(os.path.abspath(folder)):
            return
        if self.busy or self.job_queue:
            messagebox.showinfo(APP_NAME, 'Workbench is still working on the current game. '
                                'Switch games once the jobs in the queue are done.')
            self._fill_game_tabs(self.index.root if self.index else None)
            return
        if not os.path.isdir(folder):
            if messagebox.askyesno(APP_NAME, 'This folder is not there any more:\n%s\n\n'
                                   'Remove it from the game tabs?' % folder):
                self._forget_game(folder)
            else:
                self._fill_game_tabs(self.index.root if self.index else None)
            return
        self.load_game(folder)

    def _game_tab_menu(self, evt):
        try:
            i = self.game_tabs.index('@%d,%d' % (evt.x, evt.y))
        except tk.TclError:
            return
        folder = self._tab_folders[i]
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label='Open folder in Explorer', command=lambda: open_in_explorer(folder))
        m.add_command(label='Remove from tabs (files are not touched)', command=lambda: self._forget_game(folder))
        m.tk_popup(evt.x_root, evt.y_root)

    def _forget_game(self, folder):
        if self.index and os.path.normcase(self.index.root) == os.path.normcase(os.path.abspath(folder)):
            messagebox.showinfo(APP_NAME, 'That game is open now. Switch to another game first, then remove it.')
            return
        self.settings['games'] = [g for g in self._games()
                                  if os.path.normcase(g['folder']) != os.path.normcase(folder)]
        self._save_settings()
        self._fill_game_tabs(self.index.root if self.index else None)

    def add_single_archive(self, path):
        def work():
            return fbrb.Archive(path)

        def done(arc):
            self.archive_cache[path] = arc
            node = self.tree.insert('', 0, text=os.path.basename(path), values=('archive', human_size(os.path.getsize(path))), open=False)
            self.node_info[node] = {'kind': 'archive', 'arc': path, 'files': [(e.name, e.type, e.size) for e in arc.entries], 'filled': False}
            self.tree.insert(node, 'end', text='...')
            self.tree.selection_set(node)
            self.log('Opened %s (%d files)' % (path, len(arc.entries)))
        self._run('Opening archive...', work, done)

    # ---------------------------------------------------------------- tree
    def _easy_changed(self):
        EASY[0] = bool(self.easy_var.get())
        self._set_setting('easy_names', EASY[0])
        if self.index:
            self._fill_tree()
        if getattr(self, 'extra', None):
            self.extra.refresh_easy()

    def _fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        self.node_info.clear()
        folders = {'': ''}
        easy = EASY[0]

        def label(part, archive=False):
            if archive and part.endswith('.fbrb'):
                part = part[:-5]
            return easy_name(part, archive) if easy else part

        def sort_key(p):
            parts = p.split('/')
            names = [label(x, i == len(parts) - 1).lower() for i, x in enumerate(parts)] if easy else [p.lower()]
            return (p.count('/') > 0, names)
        for rel in sorted(self.index.archives, key=sort_key):
            parts = rel.split('/')
            parent = ''
            for i in range(len(parts) - 1):
                key = '/'.join(parts[:i + 1])
                if key not in folders:
                    folders[key] = self.tree.insert(folders['/'.join(parts[:i])], 'end', text=label(parts[i]),
                                                    values=('folder', ''), open=(i == 0))
                    self.node_info[folders[key]] = {'kind': 'folder'}
                parent = folders[key]
            files = self.index.archives[rel]
            size = os.path.getsize(self.index.full_path(rel))
            text = label(parts[-1], True)
            if easy and text != parts[-1][:-5]:
                text = '%s   [%s]' % (text, parts[-1][:-5] if parts[-1].endswith('.fbrb') else parts[-1])
            node = self.tree.insert(parent, 'end', text=text,
                                    values=('archive, %d files' % len(files), human_size(size)))
            self.node_info[node] = {'kind': 'archive', 'arc': rel, 'files': files, 'filled': False}
            self.tree.insert(node, 'end', text='...')

    def _on_open(self, _evt):
        node = self.tree.focus()
        info = self.node_info.get(node)
        if not info or info.get('kind') != 'archive' or info['filled']:
            return
        info['filled'] = True
        self.tree.delete(*self.tree.get_children(node))
        dirs = {'': node}
        easy = EASY[0]
        if easy:
            order = lambda x: [easy_name(p).lower() for p in x[0].split('/')[:-1]] + [x[0].split('/')[-1].lower()]
        else:
            order = lambda x: x[0].lower()
        for name, typ, size in sorted(info['files'], key=order):
            parts = name.split('/')
            for i in range(len(parts) - 1):
                key = '/'.join(parts[:i + 1])
                if key not in dirs:
                    dirs[key] = self.tree.insert(dirs['/'.join(parts[:i])], 'end',
                                                 text=easy_name(parts[i]) if easy else parts[i], values=('folder', ''))
                    self.node_info[dirs[key]] = {'kind': 'folder'}
            e = fbrb.Entry(name, typ, 0, 0, size)
            leaf = self.tree.insert(dirs['/'.join(parts[:-1])], 'end', text=e.display_name.split('/')[-1],
                                    values=(friendly_type(name, typ), human_size(size)))
            self.node_info[leaf] = {'kind': 'file', 'arc': info['arc'], 'name': name, 'type': typ, 'size': size}

    def _on_select(self, _evt):
        sel = self.tree.selection()
        if not sel:
            return
        info = self.node_info.get(sel[0])
        if not info:
            return
        if info['kind'] == 'file':
            self.select_file(info['arc'], info['name'], info['type'], info['size'])
        elif info['kind'] == 'archive':
            self.current = None
            arc = info['arc']
            self._set_details(os.path.basename(arc), arc, 'archive', human_size(os.path.getsize(self._abs_archive(arc))))
            self._set_buttons(file=False, archive=arc)
            self._set_preview('%d files in this archive.\n\nExpand it on the left to browse, or use '
                              '"Extract Whole Archive" to save every file to a folder.' % len(info['files']))

    # ---------------------------------------------------------------- search
    def do_search(self):
        text = self.search_var.get().strip()
        if not text:
            return
        if not self.index:
            messagebox.showinfo(APP_NAME, 'Open a game folder first.')
            return
        hits = self.index.search(text)
        self._show_results(hits, 'Search for "%s"' % text)

    def find_copies(self):
        if not self.current or not self.index:
            return
        arc, name = self.current[0], self.current[1]
        hits = self.index.copies_of(name)
        self._show_results(hits, 'Copies of %s' % fbrb.Entry(name, self.current[2], 0, 0, 0).display_name.split('/')[-1])

    def _show_results(self, hits, label):
        self.results.delete(*self.results.get_children())
        self._result_rows = {}
        for arc, name, typ, size in hits:
            e = fbrb.Entry(name, typ, 0, 0, size)
            iid = self.results.insert('', 'end', values=(e.display_name.split('/')[-1], arc,
                                                         friendly_type(name, typ), human_size(size)))
            self._result_rows[iid] = (arc, name, typ, size)
        self.left_tabs.add(self._search_frame)
        self.left_tabs.select(self._search_frame)
        archives = len(set(h[0] for h in hits))
        self.log('%s: %d files in %d archives%s' % (label, len(hits), archives,
                                                   ' (showing the first 5000)' if len(hits) >= 5000 else ''))

    def _on_result_select(self, _evt):
        sel = self.results.selection()
        if sel and sel[0] in self._result_rows:
            arc, name, typ, size = self._result_rows[sel[0]]
            self.select_file(arc, name, typ, size)

    def _on_result_double(self, _evt):
        pass

    def _results_text(self):
        lines = ['File\tArchive\tType\tSize (bytes)']
        for iid in self.results.get_children():
            arc, name, typ, size = self._result_rows[iid]
            lines.append('%s\t%s\t%s\t%d' % (name, arc, typ, size))
        return '\n'.join(lines) + '\n'

    def send_log(self):
        """Puts the event log in the research archive (reports/logs/), where Claude can read it."""
        text = self.logbox.get('1.0', 'end')
        cp = _crash_file()
        if cp and os.path.isfile(cp):          # error reports and hard-crash traces, the newest part
            try:
                with open(cp, 'rb') as fh_:
                    fh_.seek(max(0, os.path.getsize(cp) - 40000))
                    text += '\n\n---- crash.txt (end) ----\n' + fh_.read().decode('utf-8', 'replace')
            except Exception:
                pass
        name = 'reports/logs/eventlog_%s.txt' % time.strftime('%Y-%m-%d_%H-%M-%S')

        def work():
            c = research.Client(research.get_token())
            repo = c.ensure_repo(c.login())
            c.put(repo, name, text.encode('utf-8'), 'Event log from Workbench %s' % VERSION)
            return name

        def done(n):
            self.status_var.set('Ready')
            self.log('Event log sent to Claude (%s in the research archive).' % n)
        self._run('Sending the event log...', work, done)

    def save_log(self):
        path = filedialog.asksaveasfilename(title='Save event log', initialfile='bcworkbench_log.txt',
                                            defaultextension='.txt', filetypes=[('Text', '*.txt')])
        if path:
            fh = open(path, 'w')
            fh.write(self.logbox.get('1.0', 'end'))
            fh.close()
            self.log('Saved the event log to %s' % path)

    def save_results(self):
        if not self.results.get_children():
            return
        path = filedialog.asksaveasfilename(title='Save search results', initialfile='search_results.txt',
                                            defaultextension='.txt', filetypes=[('Text', '*.txt')])
        if not path:
            return
        fh = open(path, 'w')
        fh.write(self._results_text())
        fh.close()
        self.log('Saved %d results to %s' % (len(self.results.get_children()), path))

    def copy_results(self):
        if self.results.get_children():
            self._to_clipboard(self._results_text())
            self.log('Copied %d results to the clipboard.' % len(self.results.get_children()))

    def _copy_result_field(self, which):
        sel = self.results.selection()
        if sel and sel[0] in self._result_rows:
            self._to_clipboard(self._result_rows[sel[0]][which])

    def _to_clipboard(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def _add_edit_menu(self, widget, readonly=False):
        """Right-click Cut/Copy/Paste/Select All, and paste keys that work with Caps Lock on."""
        menu = tk.Menu(widget, tearoff=0)
        if not readonly:
            menu.add_command(label='Cut', command=lambda: widget.event_generate('<<Cut>>'))
        menu.add_command(label='Copy', command=lambda: widget.event_generate('<<Copy>>'))
        if not readonly:
            menu.add_command(label='Paste', command=lambda: self._paste_into(widget))
        menu.add_separator()
        menu.add_command(label='Select All', command=lambda: self._select_all(widget))

        def popup(evt):
            widget.focus_set()
            menu.tk_popup(evt.x_root, evt.y_root)
            return 'break'
        widget.bind('<Button-3>', popup)
        if not readonly:
            for seq in ('<Control-v>', '<Control-V>', '<Shift-Insert>'):
                widget.bind(seq, lambda e: (self._paste_into(widget), 'break')[1])
        for seq in ('<Control-a>', '<Control-A>'):
            widget.bind(seq, lambda e: (self._select_all(widget), 'break')[1])
        for seq in ('<Control-c>', '<Control-C>'):
            widget.bind(seq, lambda e: (widget.event_generate('<<Copy>>'), 'break')[1])

    def _paste_into(self, widget):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return
        text = text.strip().replace('\r', '').replace('\n', ' ')
        try:
            if widget.selection_present():
                widget.delete('sel.first', 'sel.last')
        except (tk.TclError, AttributeError):
            pass
        widget.insert('insert', text)

    def _select_all(self, widget):
        if isinstance(widget, tk.Text):
            widget.tag_add('sel', '1.0', 'end')
        else:
            widget.select_range(0, 'end')
            widget.icursor('end')

    # ---------------------------------------------------------------- updates
    def install_update(self):
        last = self.settings.get('update_folder')
        path = filedialog.askopenfilename(title='Choose a Bad Company Workbench update (.zip)',
                                          initialdir=last if last and os.path.isdir(last) else None,
                                          filetypes=[('Bad Company Workbench update', '*.zip')])
        if not path:
            return
        self.settings['update_folder'] = os.path.dirname(path)
        self._save_settings()
        self.install_update_zip(path)

    def install_update_zip(self, path, confirm=True):
        if getattr(sys, 'frozen', False):
            return self._install_exe_update(path, confirm)
        here = program_dir()
        try:
            z = zipfile.ZipFile(path)
            names = z.namelist()
            app_entry = [n for n in names if n.replace('\\', '/').endswith('fbwb/app.py')]
            if not app_entry:
                if any(n.lower().endswith('.exe') for n in names):
                    messagebox.showerror(APP_NAME, 'That is the Windows (.exe) version. This copy runs with Python: '
                                         'choose the download without "Windows" in its name.')
                    return
                messagebox.showerror(APP_NAME, 'That zip is not a Bad Company Workbench update.')
                return
            prefix = app_entry[0].replace('\\', '/')[:-len('fbwb/app.py')]
            version = '?'
            for line in z.read(app_entry[0]).decode('utf-8', 'replace').splitlines():
                if line.startswith('VERSION ='):
                    version = line.split('=', 1)[1].strip().strip('\'"')
                    break
            if confirm and not messagebox.askyesno(APP_NAME, 'Install Bad Company Workbench %s over this copy (%s)?\n\n'
                                                   'A backup of the current files is kept in the "backup" folder.'
                                                   % (version, VERSION)):
                return
            backup = os.path.join(here, 'backup', VERSION)
            if not os.path.isdir(backup):
                os.makedirs(backup)
            count = 0
            for n in names:
                rel = n.replace('\\', '/')
                if not rel.startswith(prefix) or rel.endswith('/'):
                    continue
                rel = rel[len(prefix):]
                if not rel or rel.startswith('backup/') or '..' in rel.split('/'):
                    continue
                dst = os.path.join(here, *rel.split('/'))
                if os.path.exists(dst):
                    bdst = os.path.join(backup, *rel.split('/'))
                    if not os.path.isdir(os.path.dirname(bdst)):
                        os.makedirs(os.path.dirname(bdst))
                    shutil.copy2(dst, bdst)
                elif not os.path.isdir(os.path.dirname(dst)):
                    os.makedirs(os.path.dirname(dst))
                fh = open(dst, 'wb')
                fh.write(z.read(n))
                fh.close()
                count += 1
            z.close()
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'The update could not be installed:\n%s' % ex)
            self._write_error_log(traceback.format_exc())
            return
        self.log('Installed update %s (%d files). Restart Bad Company Workbench to use it.' % (version, count))
        if messagebox.askyesno(APP_NAME, 'Update %s installed. Restart Bad Company Workbench now?' % version):
            self.restart()

    def _install_exe_update(self, path, confirm=True):
        """Windows build: unpack the new version beside this one, then a small script swaps the files in once
        Workbench has closed (a running .exe can't be overwritten) and starts the new version."""
        here = program_dir()
        exe_name = os.path.basename(sys.executable)
        try:
            z = zipfile.ZipFile(path)
            names = [n.replace('\\', '/') for n in z.namelist()]
            exe_entry = [n for n in names if n.lower().endswith('/' + exe_name.lower()) or n.lower() == exe_name.lower()]
            if not exe_entry:
                messagebox.showerror(APP_NAME, 'That zip is not the Windows (.exe) version of Bad Company Workbench. '
                                     'Choose the download with "Windows" in its name.')
                return
            prefix = exe_entry[0][:-len(exe_name)]
            m = re.search(r'(\d+(?:\.\d+)+)', os.path.basename(path))
            version = m.group(1) if m else '?'
            if confirm and not messagebox.askyesno(APP_NAME, 'Install Bad Company Workbench %s over this copy (%s)?\n\n'
                                                   'Workbench closes, the files are swapped, and the new version '
                                                   'starts by itself.' % (version, VERSION)):
                return
            stage = os.path.join(here, '_update')
            if os.path.isdir(stage):
                shutil.rmtree(stage, ignore_errors=True)
            os.makedirs(stage)
            for n in z.namelist():
                rel = n.replace('\\', '/')
                if not rel.startswith(prefix) or rel.endswith('/'):
                    continue
                rel = rel[len(prefix):]
                if not rel or '..' in rel.split('/'):
                    continue
                dst = os.path.join(stage, *rel.split('/'))
                if not os.path.isdir(os.path.dirname(dst)):
                    os.makedirs(os.path.dirname(dst))
                with open(dst, 'wb') as fh:
                    fh.write(z.read(n))
            z.close()
            bat = os.path.join(here, '_update.bat')
            with open(bat, 'w') as fh:
                fh.write('@echo off\n'
                         ':wait\n'
                         'tasklist /FI "PID eq %d" 2>NUL | find "%d" >NUL && (timeout /t 1 /nobreak >NUL & goto wait)\n'
                         'robocopy "%s" "%s" /E /MOVE /NFL /NDL /NJH /NJS /NP >NUL\n'
                         'rmdir /S /Q "%s" 2>NUL\n'
                         'ie4uinit.exe -show >NUL 2>&1\n'
                         'start "" "%s"\n'
                         'del "%%~f0"\n' % (os.getpid(), os.getpid(), stage, here, stage, sys.executable))
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'The update could not be installed:\n%s' % ex)
            self._write_error_log(traceback.format_exc())
            return
        self.log('Update %s unpacked; Workbench restarts to finish installing it.' % version)
        messagebox.showinfo(APP_NAME, 'Update %s is ready. Workbench will close now and start again in a few '
                            'seconds with the new version.' % version)
        self._save_settings()
        try:
            subprocess.Popen(['cmd', '/c', bat], creationflags=0x08000000, cwd=here)   # CREATE_NO_WINDOW
        except Exception:
            pass
        self.root.destroy()

    def restart(self):
        """Starts a fresh copy of Workbench and closes this one (also works for the .exe build)."""
        self._save_settings()
        here = program_dir()
        if getattr(sys, 'frozen', False):
            cmd = [sys.executable]
        else:
            exe = sys.executable
            if exe.lower().endswith('python.exe'):
                exe = exe[:-len('python.exe')] + 'pythonw.exe'
            cmd = [exe, os.path.join(here, 'BCWorkbench.pyw')]
        try:
            subprocess.Popen(cmd)
        except Exception:
            pass
        self.root.destroy()

    # ---------------------------------------------------------------- online updates
    def _update_repo(self):
        return (self.settings.get('update_repo') or UPDATE_REPO).strip()

    def updates_dialog(self):
        d = tk.Toplevel(self.root)
        d.title('Updates')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='This is Bad Company Workbench %s.' % VERSION).pack(anchor='w')
        if self._available and updater.is_newer(self._available['version'], VERSION):
            rel = self._available
            row = ttk.Frame(f)
            row.pack(fill='x', pady=(6, 2))
            ttk.Label(row, text='Version %s is available.' % rel['version']).pack(side='left')
            ttk.Button(row, text='Install %s' % rel['version'],
                       command=lambda: (d.destroy(), self._download_and_install(rel))).pack(side='right')
        repo = self._update_repo()
        msg = tk.StringVar(value=('Updates come from github.com/%s.' % repo) if repo else
                           'Online updates are not set up yet. Use Install from File for a .zip you downloaded.')
        ttk.Label(f, textvariable=msg, style='Hint.TLabel', wraplength=420, justify='left').pack(anchor='w', pady=(2, 8))
        d._keep = msg   # Tk variables vanish when their Python object is garbage-collected
        auto = tk.BooleanVar(value=self.settings.get('check_updates', True))

        def save_auto():
            self.settings['check_updates'] = bool(auto.get())
            self._save_settings()
        ttk.Checkbutton(f, text='Check for updates automatically (at start and every 2 hours)', variable=auto,
                        command=save_auto).pack(anchor='w')
        b = ttk.Frame(f, padding=(0, 12, 0, 0))
        b.pack(fill='x')
        ttk.Button(b, text='Check Now', state='normal' if repo else 'disabled',
                   command=lambda: (d.destroy(), self.check_for_updates(quiet=False))).pack(side='left')
        ttk.Button(b, text='Install from File...',
                   command=lambda: (d.destroy(), self.install_update())).pack(side='left', padx=(6, 0))
        ttk.Button(b, text='Close', command=d.destroy).pack(side='right')
        d.grab_set()

    def _periodic_update_check(self):
        """At start-up, then every 2 hours while Workbench is open (a new release can come out any time)."""
        if self.settings.get('check_updates', True):
            self.check_for_updates()
        self.root.after(2 * 60 * 60 * 1000, self._periodic_update_check)

    def _mark_update(self, rel):
        """Show that an update is waiting: on the Updates button and in the window title."""
        self._available = rel
        try:
            try:
                ttk.Style().configure('Update.TButton', foreground='#000000', background='#f2c200',
                                      font=('TkDefaultFont', 9, 'bold'))
                ttk.Style().map('Update.TButton', background=[('active', '#ffd84d')])
                self.btn_updates.configure(style='Update.TButton')
            except tk.TclError:
                pass
            self.btn_updates.configure(text=u'Update %s available!' % rel['version'])
            if not self.root.title().endswith('(update available)'):
                self.root.title(self.root.title() + '  (update available)')
        except tk.TclError:
            pass

    def check_for_updates(self, quiet=True):
        """quiet: the start-up check, which says nothing unless there is a newer version."""
        repo = self._update_repo()
        if not repo:
            return

        def work():
            return updater.latest_release(repo)

        def done(rel):
            self.status_var.set('Ready')
            if not updater.is_newer(rel['version'], VERSION):
                if not quiet:
                    messagebox.showinfo(APP_NAME, 'You have the newest version (%s).' % VERSION)
                return
            self._mark_update(rel)
            if quiet and self._offered == rel['version']:
                return                    # already asked this session; the button still shows it
            self.log('Bad Company Workbench %s is available (you have %s).' % (rel['version'], VERSION))
            self._offered = rel['version']
            if quiet and (self.busy or self.job_queue):
                self.root.after(15000, lambda: self._offer_when_idle(rel))   # don't pop up mid-job
                return
            self._offer_update(rel)

        if quiet:
            # never block or nag at start-up: run outside the busy/queue system, ignore failures
            def bg():
                try:
                    rel = work()
                except Exception:
                    return
                self.q.put(('done', lambda r: updater.is_newer(r['version'], VERSION) and done(r), rel, False))
            t = threading.Thread(target=bg)
            t.daemon = True
            t.start()
        else:
            def safe():
                try:
                    return ('ok', work())
                except updater.UpdateError as ex:
                    return ('err', str(ex))
            self._run('Checking for updates...',
                      safe, lambda res: done(res[1]) if res[0] == 'ok' else
                      messagebox.showerror(APP_NAME, res[1]), exclusive=False)

    def _offer_when_idle(self, rel):
        if self.busy or self.job_queue:
            self.root.after(15000, lambda: self._offer_when_idle(rel))
        else:
            self._offer_update(rel)

    def _offer_update(self, rel):
        d = tk.Toplevel(self.root)
        d.title('Update available')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Bad Company Workbench %s is available. You have %s.' % (rel['version'], VERSION)).pack(anchor='w')
        ttk.Label(f, text="What's new:", padding=(0, 8, 0, 2)).pack(anchor='w')
        t = tk.Text(f, width=70, height=12, wrap='word')
        t.pack(fill='both', expand=True)
        t.insert('1.0', rel['notes'] or '(no notes)')
        t.configure(state='disabled')
        b = ttk.Frame(f, padding=(0, 10, 0, 0))
        b.pack(fill='x')

        def go():
            d.destroy()
            self._download_and_install(rel)
        ttk.Button(b, text='Download and Install', command=go).pack(side='right')
        ttk.Button(b, text='Not Now', command=d.destroy).pack(side='right', padx=(0, 6))
        d.grab_set()

    def _download_and_install(self, rel):
        import tempfile
        dest = os.path.join(tempfile.gettempdir(), rel['zip_name'])

        def work():
            updater.download(rel['zip_url'], dest,
                             progress=lambda got, total: self._progress(got // 1024, max(total // 1024, 1),
                                                                        'Downloading %s' % rel['zip_name']))
            return dest

        def done(path):
            self.status_var.set('Ready')
            self.log('Downloaded %s' % rel['zip_name'])
            self.install_update_zip(path, confirm=False)
        self._run('Downloading update...', work, done)

    # ---------------------------------------------------------------- selection + preview
    def _set_details(self, f, arc, typ, size):
        self.detail_vars['File'].set(f)
        self.detail_vars['Archive'].set(arc)
        self.detail_vars['Type'].set(typ)
        self.detail_vars['Size'].set(size)

    def _set_buttons(self, file=False, archive=None, is_dbx=False):
        self.btn_export.configure(state='normal' if file else 'disabled')
        self.btn_xml.configure(state='normal' if is_dbx else 'disabled')
        self.btn_edit.configure(state='normal' if (is_dbx and self.index) else 'disabled')
        self.btn_copies.configure(state='normal' if (file and self.index) else 'disabled')
        self.btn_replace.configure(state='normal' if (file and self.index) else 'disabled')
        self.btn_extract.configure(state='normal' if archive else 'disabled')
        self.btn_show.configure(state='normal' if archive else 'disabled')
        self._sel_archive = archive

    def _set_preview(self, text, xml=False):
        self.preview.configure(state='normal')
        self.preview.delete('1.0', 'end')
        self.preview.insert('1.0', text)
        if xml:
            self._highlight()
        self.preview.configure(state='disabled')

    def _highlight(self):
        idx = '1.0'
        count = tk.IntVar()
        while True:
            idx = self.preview.search(r'</?[A-Za-z]+', idx, 'end', regexp=True, count=count)
            if not idx:
                break
            end = '%s+%dc' % (idx, count.get())
            self.preview.tag_add('tag', idx, end)
            idx = end

    def select_file(self, arc, name, typ, size):
        self.current = (arc, name, typ, size)
        e = fbrb.Entry(name, typ, 0, 0, size)
        is_dbx = name.lower().endswith('.dbx')
        self._set_details(e.display_name, arc, friendly_type(name, typ), human_size(size))
        self._set_buttons(file=True, archive=arc, is_dbx=is_dbx)
        self._setup_media(arc, name, typ)
        if size > PREVIEW_LIMIT and not is_dbx:
            self._set_preview('%s is %s. No preview for large binary files; use Export File.' % (e.display_name, human_size(size)))
            return
        self._set_preview('Loading...')
        token = self.current

        def work():
            a = self._archive(self._abs_archive(arc))
            return a.read(a.find(name))

        def done(data):
            if self.current is not token:
                return
            self._show_preview(name, typ, data)
        self._run('Reading %s...' % e.display_name.split('/')[-1], work, done, exclusive=False)

    def select_loose(self, path):
        """A file that is not inside an archive (for example a movie): sounds and videos play in the preview."""
        try:
            size = os.path.getsize(path)
        except OSError:
            return
        self.current = (LOOSE, path, 'loose', size)
        self._set_details(path, LOOSE, 'file on disk', human_size(size))
        self._set_buttons(file=False)
        self._set_preview('%s\n\nA file on disk (not in an archive). Choose "Picture / 3D" above to play it.' % path)
        if self.preview_mode.get() != 'media':
            self.preview_mode.set('media')
            self._set_setting('preview_mode', 'media')
        self._setup_media(LOOSE, path, 'loose')

    def _media_bytes(self, arc, name):
        if arc == LOOSE:
            with open(name, 'rb') as fh:
                return fh.read()
        a = self._archive(self._abs_archive(arc))
        return a.read(a.find(name))

    def _av_dir(self):
        d = os.path.join(settings_dir(), 'media_cache')
        if not os.path.isdir(d):
            os.makedirs(d)
        return d

    def _av_stop(self):
        self._av.stop()
        if self._av_job:
            try:
                self.root.after_cancel(self._av_job)
            except tk.TclError:
                pass
            self._av_job = None
        if self._av_reader:
            self._av_reader.stop()
            self._av_reader = None

    def _get_tool(self, name, then):
        t = media.TOOLS[name]
        if not messagebox.askyesno(APP_NAME, 'Playing this needs %s.\n\nDownload it now (%s) from its official '
                                   'release page?\n%s\n\nIt is saved in Workbench\'s settings folder and only '
                                   'downloaded once.' % (t['what'], t['size'], t['url'])):
            self.media_note.set('Not downloaded. Choose Text above to see the file as text.')
            return

        def work():
            return media.download_tool(name, settings_dir(),
                                       lambda got, total: self.q.put(('status', 'Downloading %s... %d%%'
                                                                      % (name, got * 100 // total))))

        def done(path):
            self.status_var.set('Ready')
            self.log('Downloaded %s: %s' % (name, path))
            then()
        self._run('Downloading %s...' % name, work, done)

    # ---------------------------------------------------------------- pictures and models
    MESH_SET_TYPES = ('SkinnedMeshSet', 'RigidMeshSet', 'CompositeMeshSet', 'MeshSet')
    TEXTURE_TYPES = ('ITexture', 'XenonTexture')

    def _media_kind_of(self, typ):
        if typ in self.TEXTURE_TYPES:
            return 'texture'
        if typ == 'MeshData' or typ in self.MESH_SET_TYPES:
            return 'model'
        return None

    def _setup_media(self, arc, name, typ):
        """Called for every click: in Picture mode show the picture or model, else keep the text."""
        self._media_target = (arc, name, typ)
        self._hide_media()
        self.media_note.set('')
        if arc != LOOSE and typ == 'Wave':
            self.btn_media_wav.pack(side='right', padx=(4, 0))
        if self.preview_mode.get() == 'media':
            token = self.current        # wait a moment: quick clicking through files decodes only the last one
            self.root.after(150, lambda: self.current is token and self.show_media())

    def _preview_mode_changed(self):
        self._set_setting('preview_mode', self.preview_mode.get())
        if self.preview_mode.get() == 'media':
            self.show_media()
        else:
            self._hide_media()
            self.media_note.set('')

    def _hide_media(self):
        self._av_stop()
        self.media_view.pack_forget()
        self.btn_media_save.pack_forget()
        self.btn_media_wav.pack_forget()
        if not self.text_box.winfo_ismapped():
            self.text_box.pack(fill='both', expand=True)

    def _related_model(self, arc, name):
        """For a data file (a weapon's or vehicle's .dbx), the mesh set in the same folder, or None."""
        if self._mesh_folders is None or self._mesh_folders[0] is not self.index:
            folders = {}
            for rel, entries in self.index.archives.items():
                for n, t, _s in entries:
                    if t in self.MESH_SET_TYPES:
                        folders.setdefault(n.rsplit('/', 1)[0].lower(), []).append((rel, n, t))
            self._mesh_folders = (self.index, folders)
        folder = name.rsplit('/', 1)[0].lower() if '/' in name else ''
        cands = self._mesh_folders[1].get(folder, [])
        if not cands:
            return None

        def rank(c):
            low = c[1].lower()
            return (c[0] != arc,                                 # same archive first
                    0 if 'mesh3p' in low else 1 if '1p' not in low else 2,   # whole weapon before first-person
                    'wreck' in low or 'destroyed' in low or 'lod' in low,
                    len(low))
        return sorted(cands, key=rank)[0]

    def _mesh_data_for(self, arc, name, typ):
        """(archive, file name, bytes) of the mesh data to draw: the file itself, or a mesh set's lod0."""
        if typ == 'MeshData':
            a = self._archive(self._abs_archive(arc))
            return arc, name, a.read(a.find(name))
        wanted = [n.lower() for n in mesh.lod_names(name)]
        places = [arc] + [r for r in sorted(self.index.archives) if r != arc] if self.index else [arc]
        for want in wanted:
            for rel in places:
                for n, t, _s in (self.index.archives.get(rel, ()) if self.index else ()):
                    if n.lower() == want:
                        a = self._archive(self._abs_archive(rel))
                        return rel, n, a.read(a.find(n))
        raise mesh.MeshError('No mesh data found for this mesh set.')

    def show_media(self):
        if not self.current or not self._media_target or not self.index:
            return
        token = self.current
        arc, name, typ = self._media_target
        self.media_note.set('loading...')

        def work():
            avk = media.kind_of(name, typ) if typ not in self.TEXTURE_TYPES else None
            if avk or typ == 'loose':
                try:
                    data = self._media_bytes(arc, name)
                    avk = media.sniff(data) or avk
                    if avk == media.SOUND:
                        wav, info = media.decode_sound(data, name, settings_dir(), self._av_dir())
                        pk, secs = media.peaks(wav)
                        return ('sound', (wav, pk, secs, info, name))
                    if avk == media.VIDEO:
                        data = media.unwrap_video(data)
                        ext = os.path.splitext(name)[1].lower()
                        if ext not in media.VIDEO_EXT:
                            ext = {b'BIK': '.bik', b'KB2': '.bk2'}.get(bytes(data[:3]), '.bin')
                        if arc == LOOSE and os.path.splitext(name)[1].lower() in media.VIDEO_EXT:
                            path = name
                        else:
                            path = os.path.join(self._av_dir(), 'video' + ext)
                            with open(path, 'wb') as fh:
                                fh.write(data)
                        w, h, fps, secs = media.probe_video(path, settings_dir())
                        wav = media.video_sound(path, settings_dir(), self._av_dir())
                        return ('video', (path, w, h, fps, secs, wav, name))
                    if typ == 'loose':
                        return ('none', None)
                except media.MediaError as ex:
                    msg = str(ex)
                    if msg.startswith('need:'):
                        return ('need', msg[5:])
                    return ('error', msg)
            kind = self._media_kind_of(typ)
            src = (arc, name, typ)
            if kind is None:
                rel = self._related_model(arc, name)
                if not rel:
                    return ('none', None)
                src, kind = rel, 'model'
            sarc, sname, styp = src
            if kind == 'texture':
                a = self._archive(self._abs_archive(sarc))
                d = a.read(a.find(sname))
                w, h, rgba, info = texture.decode(d, 512)
                return ('texture', (w, h, rgba, info, d, sname))
            rel, n, d = self._mesh_data_for(sarc, sname, styp)
            m = mesh.load(d)
            if m['tris'] > 60000:                   # very heavy: try the next level of detail
                for alt in mesh.lod_names(n)[1:]:
                    try:
                        a = self._archive(self._abs_archive(rel))
                        m, n = mesh.load(a.read(a.find(alt))), alt
                        break
                    except Exception:
                        continue
            return ('model', (m, n, sname if sname != name else None))

        def done(res):
            if self.status_var.get().startswith('Decoding'):
                self.status_var.set('Ready')
            if self.current is not token or self.preview_mode.get() != 'media':
                return
            what, val = res
            if what == 'need':
                self.media_note.set('Needs %s to play.' % val)
                self._get_tool(val, self.show_media)
                return
            if what in ('sound', 'video'):
                self._show_av(what, val)
                return
            if what == 'none':
                self.media_note.set('No picture or model for this file - showing text.')
                return
            if what == 'error':
                self.media_note.set(val)
                return
            self.text_box.pack_forget()
            self.media_view.pack(fill='both', expand=True)
            if what == 'texture':
                w, h, rgba, info, raw, sname = val
                self._media_result = ('texture', raw, sname)
                self.btn_media_save.configure(text='Save as PNG...')
                self.media_view.show_image(w, h, texture.to_ppm(w, h, rgba), info)
                self.media_note.set('')
            else:
                m, n, via = val
                self._media_result = ('model', m, n)
                self.btn_media_save.configure(text='Export as OBJ...')
                self.media_view.show_model(m, '%d parts, %d triangles' % (len(m['parts']), m['tris']))
                self.media_note.set('Model: %s' % via.split('/')[-1] if via else '')
            self.btn_media_save.pack(side='right')

        def safe():
            try:
                return work()
            except (texture.TextureError, mesh.MeshError) as ex:
                return ('error', str(ex))
            except Exception as ex:
                self._write_error_log(traceback.format_exc())
                return ('error', 'Could not show this file: %s' % ex)
        self._run('Decoding %s...' % name.split('/')[-1], safe, done, exclusive=False)

    def _show_av(self, what, val):
        self.text_box.pack_forget()
        self.media_view.pack(fill='both', expand=True)
        if what == 'sound':
            wav, pk, secs, info, name = val
            self._media_result = ('sound', wav, name)
            self.btn_media_save.configure(text='Save as WAV...')
            if self.current and self.current[0] != LOOSE:
                self.btn_media_wav.pack(side='right', padx=(4, 0))

            def play():
                self._av_stop()
                self._av.play(wav, secs)
                tick()

            def tick():
                pos = self._av.position()
                self.media_view.set_cursor(pos)
                self._av_job = self.root.after(50, tick) if pos is not None else None
            self.media_view.show_sound(pk, secs, info, play, self._av_stop)
            self.media_note.set('')
            if self.settings.get('autoplay', True):
                play()
        else:
            path, w, h, fps, secs, wav, name = val
            self._media_result = ('video', path, name)
            self.btn_media_save.configure(text='Save Video...')
            info = '%dx%d, %.0f fps, %d:%02d%s' % (w, h, fps, secs // 60, secs % 60, '' if wav else ', no sound')

            def play():
                self._av_stop()
                try:
                    self._av_reader = media.FrameReader(path, settings_dir(), width=min(w, 640), fps=15)
                except media.MediaError as ex:
                    self.media_note.set(str(ex))
                    return
                if wav:
                    self._av.play(wav, secs)
                start = time.time()
                shown = [0]

                def frame():
                    r = self._av_reader
                    if r is None:
                        return
                    due = int((time.time() - start) * r.fps)
                    ppm = None
                    while shown[0] <= due:           # keep up with the sound: skip late frames
                        nxt = r.take()
                        if nxt is None:
                            break
                        ppm = nxt
                        shown[0] += 1
                    if ppm:
                        self.media_view.show_frame(ppm)
                    if r.done and not r.frames:
                        self._av_reader = None
                        return
                    self._av_job = self.root.after(15, frame)
                frame()
            self.media_view.show_video(info, play, self._av_stop)
            self.media_note.set('')
            if self.settings.get('autoplay', True):
                play()
        self.btn_media_save.pack(side='right')

    def replace_sound(self):
        """Replaces a sound effect's audio with a WAV, in every copy of it (recorded on the Mods tab)."""
        if not self.current or self.current[0] == LOOSE or not self.mods:
            return
        arc, name, typ, size = self.current
        try:
            data = self._media_bytes(arc, name)
            info = xas.check(data)
        except Exception as ex:
            messagebox.showinfo(APP_NAME, str(ex))
            return
        disp = fbrb.Entry(name, typ, 0, 0, size).display_name
        shown = disp.split('/')[-1]
        wav = filedialog.askopenfilename(title='WAV to use for %s' % shown, filetypes=[('WAV sound', '*.wav')],
                                         initialdir=self.settings.get('replace_dir') or None)
        if not wav:
            return
        self.settings['replace_dir'] = os.path.dirname(wav)
        lens = ', '.join('%.2f s' % (n / float(rate)) for _c, rate, n in info)
        copies = [h for h in self.index.copies_of(name) if h[2] == typ]
        if not messagebox.askyesno(APP_NAME, 'Replace the sound of %s with\n  %s?\n\nIt has %d variation%s (%s): '
                                   'each gets your sound, cut or padded with silence to that length. %d cop%s in '
                                   'the game change. This is recorded on the Mods tab as "Manual: %s", so you can '
                                   'uninstall it there.' % (shown, os.path.basename(wav), len(info),
                                                           '' if len(info) == 1 else 's', lens, len(copies),
                                                           'y' if len(copies) == 1 else 'ies', shown)):
            return
        tmpdir = os.path.join(settings_dir(), 'manual_sound_%d' % int(time.time()))

        def work():
            new = xas.replace_with_wav(data, wav)
            os.makedirs(tmpdir)
            out = os.path.join(tmpdir, shown)
            with open(out, 'wb') as fh:
                fh.write(new)
            pkg = os.path.join(settings_dir(), 'manual_%d.zip' % int(time.time()))
            mods.create_package(pkg, 'Manual: %s' % shown, [(disp, out)], version='')
            return pkg

        def done(pkg):
            self.status_var.set('Ready')
            shutil.rmtree(tmpdir, ignore_errors=True)
            self._install_package(pkg, remove_after=True)
        self._run('Encoding %s...' % os.path.basename(wav), work, done)

    def save_media(self):
        if not self._media_result:
            return
        kind, val, name = self._media_result
        if kind in ('sound', 'video'):
            base = name.replace('\\', '/').split('/')[-1].rsplit('.', 1)[0]
            ext = '.wav' if kind == 'sound' else os.path.splitext(val)[1]
            path = filedialog.asksaveasfilename(title='Save as', defaultextension=ext, initialfile=base + ext,
                                                initialdir=self.settings.get('export_dir') or None)
            if path:
                self.settings['export_dir'] = os.path.dirname(path)
                shutil.copyfile(val, path)
                self.log('Saved %s' % path)
            return
        base = name.split('/')[-1].rsplit('.', 1)[0]
        if kind == 'texture':
            path = filedialog.asksaveasfilename(title='Save the picture as', defaultextension='.png',
                                                initialfile=base + '.png', filetypes=[('PNG picture', '*.png')],
                                                initialdir=self.settings.get('export_dir') or None)
            if not path:
                return
            self.settings['export_dir'] = os.path.dirname(path)

            def work():
                w, h, rgba, _info = texture.decode(val, 4096)       # full size
                with open(path, 'wb') as fh:
                    fh.write(viewer.png_bytes(w, h, rgba))
                return path
        else:
            path = filedialog.asksaveasfilename(title='Export the model as', defaultextension='.obj',
                                                initialfile=base + '.obj', filetypes=[('Wavefront OBJ', '*.obj')],
                                                initialdir=self.settings.get('export_dir') or None)
            if not path:
                return
            self.settings['export_dir'] = os.path.dirname(path)

            def work():
                with open(path, 'w') as fh:
                    fh.write(viewer.obj_text(val, base))
                return path
        self._run('Saving %s...' % os.path.basename(path), work,
                  lambda p: (self.log('Saved %s' % p), self.status_var.set('Ready')), exclusive=False)

    def _set_setting(self, key, value):
        self.settings[key] = value
        self._save_settings()

    def _show_preview(self, name, typ, data):
        low = name.lower()
        if low.endswith('.dbx') and dbx.is_binary_dbx(data):
            try:
                self._set_preview(dbx.to_xml(data), xml=True)
            except Exception as ex:
                self._set_preview('Could not convert this dbx to XML: %s' % ex)
        elif low.endswith(TEXT_EXT) or (low.endswith('.dbx') and data[:5] == b'<?xml'):
            self._set_preview(data.decode('latin-1'), xml=low.endswith(('.xml', '.dbx')))
        else:
            self._set_preview(self._hex_view(data, typ))
        self.status_var.set('Ready')

    def _hex_view(self, data, typ):
        lines = ['%s, %d bytes. Binary file; showing the first 1 KB.' % (typ, len(data)), '']
        chunk = data[:1024]
        for off in range(0, len(chunk), 16):
            row = bytearray(chunk[off:off + 16])
            hexs = ' '.join('%02x' % b for b in row)
            asc = ''.join(chr(b) if 32 <= b < 127 else '.' for b in row)
            lines.append('%08x  %-48s  %s' % (off, hexs, asc))
        return '\n'.join(lines)

    def find_in_preview(self):
        text = self.find_var.get()
        if not text:
            return
        self.preview.tag_remove('found', '1.0', 'end')
        start = self.preview.index('insert +1c')
        idx = self.preview.search(text, start, 'end', nocase=True) or self.preview.search(text, '1.0', 'end', nocase=True)
        if idx:
            end = '%s+%dc' % (idx, len(text))
            self.preview.tag_add('found', idx, end)
            self.preview.mark_set('insert', idx)
            self.preview.see(idx)

    # ---------------------------------------------------------------- export
    def export_file(self):
        if not self.current:
            return
        arc, name, typ, size = self.current
        e = fbrb.Entry(name, typ, 0, 0, size)
        fn = e.display_name.split('/')[-1]
        path = filedialog.asksaveasfilename(title='Export file', initialfile=fn,
                                            initialdir=self.settings.get('export_dir') or None)
        if not path:
            return
        self.settings['export_dir'] = os.path.dirname(path)

        def work():
            a = self._archive(self._abs_archive(arc))
            data = a.read(a.find(name))
            fh = open(path, 'wb')
            fh.write(data)
            fh.close()
            return path

        self._run('Exporting...', work, lambda p: (self.log('Exported %s' % p), self.status_var.set('Ready')), exclusive=False)

    # ---------------------------------------------------------------- dbx editor
    def edit_dbx(self):
        if not self.current or not self.index:
            return
        arc, name, typ, size = self.current

        def work():
            a = self._archive(self._abs_archive(arc))
            data = a.read(a.find(name))
            return dbxedit.Doc(data)

        def done(doc):
            self.status_var.set('Ready')
            DbxEditor(self, arc, name, doc)
        self._run('Opening %s...' % name.split('/')[-1], work, done, exclusive=False)

    def export_xml(self):
        if not self.current:
            return
        arc, name, typ, size = self.current
        fn = os.path.splitext(name.split('/')[-1])[0] + '.xml'
        path = filedialog.asksaveasfilename(title='Export as XML', initialfile=fn, defaultextension='.xml',
                                            initialdir=self.settings.get('export_dir') or None,
                                            filetypes=[('XML', '*.xml')])
        if not path:
            return
        self.settings['export_dir'] = os.path.dirname(path)

        def work():
            a = self._archive(self._abs_archive(arc))
            text = dbx.to_xml(a.read(a.find(name)))
            fh = open(path, 'wb')
            fh.write(text.replace('\n', '\n').encode('latin-1'))
            fh.close()
            return path
        self._run('Exporting...', work, lambda p: (self.log('Exported %s' % p), self.status_var.set('Ready')), exclusive=False)

    def extract_archive(self):
        arc = getattr(self, '_sel_archive', None)
        if not arc:
            return
        full = self._abs_archive(arc)
        base = filedialog.askdirectory(title='Extract into which folder?',
                                       initialdir=self.settings.get('export_dir') or None)
        if not base:
            return
        self.settings['export_dir'] = base
        target = os.path.join(base, os.path.splitext(os.path.basename(full))[0] + ' FbRB')

        def work():
            a = fbrb.Archive(full)
            a.extract(target, progress=lambda i, n: self._progress(i, n, 'writing files'))
            return target
        self._run('Extracting...', work, lambda t: (self.log('Extracted to %s' % t), self.status_var.set('Ready'),
                                                    open_in_explorer(t)))

    # ---------------------------------------------------------------- replace everywhere
    def _backup_root(self):
        return self.mods.backup_root

    def replace_everywhere(self):
        if not self.current or not self.index:
            return
        arc, name, typ, size = self.current
        if typ == '*deleted*':
            messagebox.showinfo(APP_NAME, 'Select a real file, not a deleted marker.')
            return
        disp = fbrb.Entry(name, typ, 0, 0, size).display_name
        shown = disp.split('/')[-1]
        copies = [h for h in self.index.copies_of(name) if h[2] == typ]
        new_path = filedialog.askopenfilename(
            title='Replacement for %s' % shown, initialdir=self.settings.get('replace_dir') or None,
            filetypes=[('Same type (*%s)' % os.path.splitext(shown)[1], '*' + os.path.splitext(shown)[1]),
                       ('All files', '*.*')])
        if not new_path:
            return
        self.settings['replace_dir'] = os.path.dirname(new_path)
        if os.path.basename(new_path).lower() != shown.lower():
            if not messagebox.askyesno(APP_NAME, 'The file you picked is named\n  %s\nbut it will replace\n  %s\n\n'
                                       'Continue anyway?' % (os.path.basename(new_path), shown)):
                return
        listing = '\n'.join('  ' + c[0] for c in copies[:25]) + ('\n  ...' if len(copies) > 25 else '')
        if not messagebox.askyesno(APP_NAME,
                                   'Replace %s in %d archive%s with\n  %s?\n\n%s\n\n'
                                   'This is recorded on the Mods tab as "Manual: %s", so you can '
                                   'uninstall it there. Archives are backed up before their first change.'
                                   % (shown, len(copies), '' if len(copies) == 1 else 's', new_path,
                                      listing, shown)):
            return
        tmp = os.path.join(settings_dir(), 'manual_%d.zip' % int(time.time()))
        mods.create_package(tmp, 'Manual: %s' % shown, [(disp, new_path)], version='')
        self._install_package(tmp, remove_after=True)

    def restore_backups(self):
        if not self.index or not self.mods:
            messagebox.showinfo(APP_NAME, 'Open the game folder first.')
            return
        root = self.mods.backup_root
        files = []
        for d, dirs, fs in os.walk(root):
            for fn in fs:
                if fn.lower().endswith('.fbrb'):
                    files.append(os.path.relpath(os.path.join(d, fn), root).replace('\\', '/'))
        if not files:
            messagebox.showinfo(APP_NAME, 'There are no backups for this game folder. Nothing has been changed.')
            return
        files.sort()
        listing = '\n'.join('  ' + f for f in files[:25]) + ('\n  ...' if len(files) > 25 else '')
        if not messagebox.askyesno(APP_NAME, 'Put back the original version of %d archive%s?\n\n%s\n\n'
                                   'This removes every installed mod and manual change at once.'
                                   % (len(files), '' if len(files) == 1 else 's', listing)):
            return

        def work():
            for i, rel in enumerate(files):
                src = os.path.join(root, *rel.split('/'))
                dst = self.index.full_path(rel)
                try:
                    if os.path.exists(dst):
                        os.remove(dst)
                    os.rename(src, dst)           # instant on the same drive
                except OSError:
                    shutil.copy2(src, dst)
                    os.remove(src)
                self.archive_cache.pop(dst, None)
                self._progress(i + 1, len(files), rel)
                self.q.put(('log', 'Restored %s' % rel))
            self.mods.forget_all()
            return len(files)

        def finished(n):
            self.status_var.set('Ready')
            self.log('Restored %d archives; all mods removed. Rescanning...' % n)
            self.root.after(200, self.rescan)
        self._run('Restoring...', work, finished)

    # ---------------------------------------------------------------- mods
    def _game_tag(self):
        return '%08x' % (zlib.crc32(self.index.root.lower().encode('utf-8')) & 0xffffffff)

    def _choose_backup_dir(self, tag):
        """Backups live next to the game folder (same drive, so restoring an original is an instant
        move) when that folder can be written to; otherwise in Workbench's settings folder."""
        saved = self.settings.get('backup_dirs', {}).get(tag)
        if saved:
            return saved
        root = self.index.root.rstrip('/\\')
        parent = os.path.dirname(root)
        if parent and parent != root:
            cand = os.path.join(parent, os.path.basename(root) + BACKUP_SUFFIX)
        else:                                   # game at the top of a drive
            cand = os.path.join(root, 'Workbench Backups')
        try:
            if not os.path.isdir(cand):
                os.makedirs(cand)
            test = os.path.join(cand, '.write_test')
            fh = open(test, 'w')
            fh.write('ok')
            fh.close()
            os.remove(test)
            path = cand
        except (IOError, OSError):
            path = os.path.join(settings_dir(), 'backups', tag)
        self.settings.setdefault('backup_dirs', {})[tag] = path
        try:
            self._save_settings()
        except Exception:
            pass
        return path

    def _init_mods(self):
        tag = self._game_tag()
        old = os.path.join(settings_dir(), 'backups', tag)
        new = self._choose_backup_dir(tag)
        self.mods = mods.ModManager(self.index, os.path.join(settings_dir(), 'games', tag), new,
                                    log=lambda m: self.q.put(('log', m)))
        self._fill_mods()
        moves = []
        if os.path.normcase(os.path.abspath(old)) != os.path.normcase(os.path.abspath(new)):
            for src_root, dst_root in ((old, new), (old + '_segments', new + '_segments')):
                for d, _dirs, fs in os.walk(src_root):
                    for fn in fs:
                        src = os.path.join(d, fn)
                        moves.append((src, os.path.join(dst_root, os.path.relpath(src, src_root))))
        if moves:
            self._move_backups(moves, old, new)
        elif not self.mods.installed:
            n = sum(len(f) for _d, _s, f in os.walk(self.mods.backup_root))
            if n:
                self.log('Note: %d archive%s changed by an earlier Replace Everywhere (before 0.3). '
                         'Restore Backups undoes that.' % (n, '' if n == 1 else 's'))

    def _move_backups(self, moves, old, new):
        """One-time move of the backups (and the fast-rebuild cache) to the new folder. Runs before any
        mod change can start; if it's interrupted, the next start carries on where it stopped."""
        total = sum(os.path.getsize(s) for s, _d in moves if os.path.exists(s))
        self.log('Moving backups to %s (%s, one time only)...' % (new, human_size(total)))

        def work():
            done = 0
            for i, (src, dst) in enumerate(moves):
                if not os.path.isdir(os.path.dirname(dst)):
                    os.makedirs(os.path.dirname(dst))
                if os.path.exists(dst):
                    os.remove(dst)                # left half-copied by an interrupted move
                size = os.path.getsize(src)
                shutil.move(src, dst)             # keeps the file date, which the caches check
                done += size
                self._progress(i + 1, len(moves), '%s of %s' % (human_size(done), human_size(total)))
            for r in (old + '_segments', old):
                shutil.rmtree(r, ignore_errors=True)
            return len(moves)

        def finished(n):
            self.status_var.set('Ready')
            self.log('Backups moved to %s.' % new)
        self._run('Moving backups...', work, finished)

    def _fill_mods(self):
        self.mod_list.delete(*self.mod_list.get_children())
        if not self.mods:
            return
        self._row_pkg = {}
        conflicts = self._mod_conflicts()
        self._conflicts = conflicts
        for i, m in enumerate(self.mods.installed):
            self._row_pkg[str(i)] = m['package']
            on = mods.ModManager.is_enabled(m)
            mark = u'\u231b' if m['package'] in self.pending else (CHECK_ON if on else CHECK_OFF)
            nb = self._newer_build(m)
            warn = conflicts.get(m['package'])
            tags = (() if on else ('off',)) + (('upd',) if nb else ()) + (('warn',) if warn else ())
            self.mod_list.insert('', 'end', iid=str(i), image=self._trash_icon, tags=tags,
                                 values=(mark, (u'\u2b06 %s available' % nb['version']) if nb else '', i + 1,
                                         u'\u25b2  \u25bc',
                                         (u'\u26a0 ' + m['name']) if warn else m['name'], m.get('version', ''),
                                         m.get('author', ''), len(m['archives']), m.get('installed', '')))
        try:
            self.mod_list.tag_configure('upd', background='#fff2a8', foreground='#000000')
            self.mod_list.tag_configure('warn', background='#ffd2b3', foreground='#000000')
        except tk.TclError:
            pass
        self._fill_claude_mods()
        ups = [m for m in self.mods.installed if self._newer_build(m)]
        if hasattr(self, 'btn_update_all'):
            if ups:
                self.btn_update_all.configure(text='Update All (%d)' % len(ups), state='normal')
                self.btn_update_all.pack(side='left', padx=(8, 0))
            else:
                self.btn_update_all.pack_forget()
        if self.__dict__.get('_builds') is None and not self.__dict__.get('_builds_checking'):
            self.check_builds(quiet=True)
        n = len(self.mods.installed)
        on = sum(1 for m in self.mods.installed if mods.ModManager.is_enabled(m))
        self.mod_note.set('%d mod%s installed, %d turned on. Drag mod .zip files onto this list to install them. Click the box in the On column to turn a mod off or on: '
                          'off takes it out of the game files but keeps it on this list. When two mods replace the '
                          'same file, the higher # wins; edits (patches) to the same dbx are applied in # order.'
                          % (n, '' if n == 1 else 's', on))
        if hasattr(self, 'btn_fix_order'):
            if self.__dict__.get('_order_pairs'):
                self.btn_fix_order.configure(text=u'\u26a0 Auto Sort', style='Update.TButton')
            else:
                self.btn_fix_order.configure(text='Auto Sort', style='TButton')
        if conflicts:
            k = sum(len(v) for v in conflicts.values())
            self.mod_note.set(u'\u26a0 %d order problem%s found (rows marked \u26a0, click one to see what is wrong '
                              u'and how to fix it). ' % (k, '' if k == 1 else 's') + self.mod_note.get())
        self.btn_uninstall.configure(state='disabled')
        self.btn_toggle.configure(state='disabled', text='Disable')
        self.btn_update.configure(state='disabled')
        self.btn_up.configure(state='disabled')
        self.btn_down.configure(state='disabled')

    def _on_mod_select(self, _evt):
        sel = [x for x in self.mod_list.selection() if self.mods and x.isdigit() and int(x) < len(self.mods.installed)]
        self.btn_uninstall.configure(state='normal' if sel else 'disabled')
        self.btn_toggle.configure(state='normal' if sel else 'disabled')
        self.btn_update.configure(state='normal' if len(sel) == 1 else 'disabled')
        one = len(sel) == 1 and sel[0].isdigit()
        self.btn_up.configure(state='normal' if one and int(sel[0]) > 0 else 'disabled')
        self.btn_down.configure(state='normal' if one and int(sel[0]) < len(self.mods.installed) - 1 else 'disabled')
        m = self._row_mod(sel[0]) if sel else None
        if m:
            self.btn_toggle.configure(text='Disable' if mods.ModManager.is_enabled(m) else 'Enable')
            self._set_details(m['name'], '%d archives' % len(m['archives']), 'mod',
                              ('version %s' % m['version']) if m.get('version') else '')
            self._set_buttons(file=False)
            warn = (self.__dict__.get('_conflicts') or {}).get(m['package'])
            self._set_preview((u''.join(u'\u26a0 %s\n' % w for w in warn) + '\n' if warn else '') +
                              (m.get('summary') or '') + '\n\nArchives changed:\n' +
                              '\n'.join('  ' + a for a in m['archives']))

    def install_mod(self, path=None):
        if not self.mods:
            messagebox.showinfo(APP_NAME, 'Open the game folder first.')
            return
        if path is None:
            path = filedialog.askopenfilename(title='Choose a mod package (.zip)',
                                              initialdir=self.settings.get('mod_dir') or None,
                                              filetypes=[('Mod package', '*.zip'), ('All files', '*.*')])
        if not path:
            return
        self.settings['mod_dir'] = os.path.dirname(path)
        try:
            pkg = mods.Package(path)
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'This mod package cannot be used:\n%s' % ex)
            return
        # working out what the mod changes can take a while (patches read the original files), so it runs in
        # the background like any other job; the questions come when it's done
        box = {}

        def work():
            box['plan'] = self.mods.plan(pkg)
            return box['plan']

        def checked(res):
            self.status_var.set('Ready')
            self._confirm_install(path, pkg, res[0], res[1])
        self._run('Checking "%s"...' % pkg.name, work, checked)

    def _confirm_install(self, path, pkg, plan, missing):
        if not plan:
            messagebox.showerror(APP_NAME, 'None of the files in "%s" match anything in this game.' % pkg.name)
            return
        older = self.mods.find_older(pkg)
        if older is not None and self.pending.get(self.mods.installed[older]['package']) != 'delete':
            o = self.mods.installed[older]
            ans = messagebox.askyesnocancel(
                APP_NAME, '"%s" looks like a new version of the installed mod "%s"%s.\n\n'
                'Yes: update it - one quick rebuild, keeps its place in the list and its on/off state.\n'
                'No: install it as a separate mod.\nCancel: do nothing.'
                % (pkg.name, o['name'], ''))
            if ans is None:
                return
            if ans:
                self._update_mod(o['package'], path)
                return
        listing = '\n'.join('  ' + a for a in sorted(plan)[:20]) + ('\n  ...' if len(plan) > 20 else '')
        warn = ('\n\nNot found in this game (skipped):\n' + '\n'.join('  ' + m for m in missing[:10])) if missing else ''
        if not messagebox.askyesno(APP_NAME, 'Install "%s"%s%s?\n\nIt changes %d archive%s:\n%s%s\n\n'
                                   'Each archive is backed up first; Delete puts it back.'
                                   % (pkg.name, (' ' + pkg.info['version']) if pkg.info.get('version') else '',
                                      (' by ' + pkg.info['author']) if pkg.info.get('author') else '',
                                      len(plan), '' if len(plan) == 1 else 's', listing, warn)):
            return
        self._install_package(path)

    def _files_dropped(self, paths):
        """Mod .zip files or mod folders dropped onto the Mods list: install each (newer versions offer Update)."""
        self.left_tabs.select(self._mods_tab)
        ok = [p for p in paths if p.lower().endswith('.zip') or os.path.isdir(p)]
        for p in paths:
            if p not in ok:
                self.log('Not a mod package (.zip or folder), skipped: %s' % p)
        if ok:
            self.log('Dropped %d mod%s onto the list.' % (len(ok), '' if len(ok) == 1 else 's'))
        for p in ok:
            self.install_mod(p)

    def move_mod(self, step):
        """Moves the selected mod one place up (-1) or down (+1) in the order (the # column)."""
        sel = list(self.mod_list.selection()) if self.mods else []
        m = self._row_mod(sel[0]) if len(sel) == 1 else None
        if m is None:
            return
        pkg = m['package']
        if self.pending.get(pkg) == 'delete':
            return
        self.pending.setdefault(pkg, 'move')

        def work():
            i = self._mod_index(pkg)
            if i is None or not (0 <= i + step < len(self.mods.installed)):
                return None
            t0 = time.time()
            rels = self.mods.move(i, i + step, progress=lambda a, b, r: self._progress(a, b, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            return i, i + step, len(rels), self.mods.skipped, time.time() - t0

        def finished(res):
            if self.pending.get(pkg) == 'move':
                self.pending.pop(pkg, None)
            self.status_var.set('Ready')
            if res is not None:
                a, b, n, skipped, secs = res
                what = 'no shared archives, nothing to rebuild' if n == 0 else \
                    '%d archive%s rewritten%s' % (n - skipped, '' if n - skipped == 1 else 's',
                                                   ', %d already right' % skipped if skipped else '')
                self.log('Moved "%s" %s to #%d (%s%s).' % (m['name'], 'up' if step < 0 else 'down', b + 1, what,
                                                         ' in %.0f s' % secs if n else ''))
            self._fill_mods()
            j = self._mod_index(pkg)
            if j is not None and not self.job_queue:
                self.mod_list.selection_set(str(j))
                self.mod_list.see(str(j))
        self._run('Moving "%s" %s...' % (m['name'], 'up' if step < 0 else 'down'), work, finished)

    @staticmethod
    def _zip_modinfo(path):
        """(name, version) from a mod zip's ModInfo.ini, without reading the rest; None if it has none."""
        try:
            z = zipfile.ZipFile(path)
            try:
                names = [n for n in z.namelist() if n.split('/')[-1].lower() == 'modinfo.ini']
                if not names:
                    return None
                text = z.read(sorted(names, key=len)[0]).decode('utf-8', 'replace')
            finally:
                z.close()
        except Exception:
            return None
        info = {}
        for line in text.splitlines():
            if '=' in line:
                k, v = line.split('=', 1)
                info[k.strip().lower()] = v.strip()
        return (info.get('name') or os.path.splitext(os.path.basename(path))[0], info.get('version', ''))

    def _mod_versions(self, m):
        """Other versions of an installed mod found in the usual places: [(version, name, path, date)]."""
        want = mods.ModManager.base_name(m['name'])
        folders = [self.settings.get('mod_dir'), os.path.join(os.path.expanduser('~'), 'Downloads'),
                   getattr(self.mods, 'store', None)]
        seen, out = set(), []
        cache = self.__dict__.setdefault('_modinfo_cache', {})
        for d in folders:
            if not d or not os.path.isdir(d):
                continue
            try:
                files = [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith('.zip')]
            except OSError:
                continue
            for path in sorted(files, key=lambda p: -os.path.getmtime(p))[:400]:
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                key = (path, st.st_size, int(st.st_mtime))
                if key not in cache:
                    cache[key] = self._zip_modinfo(path)
                info = cache[key]
                if not info or mods.ModManager.base_name(info[0]) != want:
                    continue
                if os.path.abspath(path) == os.path.abspath(m.get('package', '')):
                    continue                                  # the copy that is installed now
                sig = (info[1], st.st_size)
                if sig in seen:
                    continue
                seen.add(sig)
                out.append((info[1], info[0], path, time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))))
        return out

    def update_mod_menu(self, row, x, y):
        """The Update cell: a drop-down of the other versions found; choosing one switches to it at once."""
        m = self._row_mod(row)
        if m is None or self.pending.get(m['package']) == 'delete':
            return
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label='Installed: %s %s' % (m['name'], m.get('version', '')), state='disabled')
        menu.add_separator()
        for b in self._builds_for(m):
            newer = library.Library.is_newer(b['version'], m.get('version', ''))
            menu.add_command(label=u'%s version %s   (research archive, %s)%s' % (
                'Update to' if newer else 'Switch to', b['version'] or '?', b.get('date', ''),
                u'  \u2b06 newer' if newer else ''), command=lambda e=b: self._update_from_build(m, e))
        found = self._mod_versions(m)
        lib = self._library()
        key, entry = lib.versions_of(m['name']) if lib else (None, None)
        seen = set(v[0] for v in found)
        for v in reversed((entry or {}).get('versions', [])):
            if v['version'] == m.get('version', '') or v['version'] in seen:
                continue
            seen.add(v['version'])
            menu.add_command(label=u'Switch to version %s   (Mod Library, %s)' % (v['version'] or '?', v['added']),
                             command=lambda k=key, sg=v['sig']: self._install_from_library(k, sg, m['package']))
        for ver, name, path, date in sorted(found, key=lambda v: v[3], reverse=True):
            label = u'Switch to version %s   (%s, %s)' % (ver or '?', os.path.basename(path), date)
            menu.add_command(label=label, command=lambda p=path: self._update_mod(m['package'], p))
        if not found:
            menu.add_command(label='No other versions found in your mod folder, Downloads or earlier installs',
                             state='disabled')
        menu.add_separator()
        menu.add_command(label='Choose a file...', command=self.update_mod_pick)
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    # ---------------------------------------------------------------- order and conflict check
    def _mod_files(self, path):
        """(files a package adds or replaces, dbx files it patches), lower-case display paths; cached."""
        cache = self.__dict__.setdefault('_modfiles_cache', {})
        try:
            st = os.stat(path)
        except OSError:
            return set(), set()
        key = (path, st.st_size, int(st.st_mtime))
        if key not in cache:
            adds, patches = set(), set()
            try:
                with zipfile.ZipFile(path) as z:
                    names = z.namelist()
            except Exception:
                names = []
            info = [n for n in names if n.split('/')[-1].lower() == 'modinfo.ini']
            pre = min(info, key=len)[:-len('ModInfo.ini')] if info else ''
            for n in names:
                if n.endswith('/') or not n.startswith(pre):
                    continue
                r = n[len(pre):]
                if r.startswith('Replace/'):
                    adds.add(r[8:].lower())
                elif r.startswith('Patch/') and r.endswith('.patch'):
                    patches.add(r[6:-6].lower())
                elif ' FbRB/' in r:
                    adds.add(r.split(' FbRB/', 1)[1].lower())
            cache[key] = (adds, patches)
        return cache[key]

    def _mod_conflicts(self):
        """{package: [problem, ...]} for the installed mods: a mod whose edits are lost because a mod below it
        replaces the same file, a mod that asks to be below another, one that asks for another to be removed,
        and one that needs a newer Workbench."""
        out = {}
        self._order_pairs = pairs = []          # (package that must be above, package that must be below)
        inst = self.mods.installed if self.mods else []
        on = [m for m in inst if mods.ModManager.is_enabled(m)]
        files = dict((m['package'], self._mod_files(m['package'])) for m in on)
        by_base = dict((mods.ModManager.base_name(m['name']), m) for m in on)
        pos = dict((m['package'], i) for i, m in enumerate(inst))
        for i, a in enumerate(on):
            adds_a, patches_a = files[a['package']]
            for b in on[i + 1:]:
                adds_b, _p = files[b['package']]
                lost = sorted(patches_a & adds_b)
                if lost:
                    pairs.append((b['package'], a['package']))
                    out.setdefault(a['package'], []).append(
                        '"%s" edits %d file%s that "%s" (lower in the list) replaces, so those edits are lost '
                        '(%s). Press Auto Sort, or move "%s" below "%s".' % (a['name'], len(lost), '' if len(lost) == 1 else 's',
                                                         b['name'], lost[0].split('/')[-1], a['name'], b['name']))
            summ = a.get('summary') or ''
            for mm in re.finditer(r'(?i)install (?:it )?below ([^.;,()]+)', summ):
                other = by_base.get(mods.ModManager.base_name(mm.group(1)))
                if other and any('"%s" (lower' % other['name'] in w for w in out.get(a['package'], [])):
                    continue                     # already said above
                if other and pos[other['package']] > pos[a['package']]:
                    pairs.append((other['package'], a['package']))
                    out.setdefault(a['package'], []).append('"%s" should be below "%s". Press Auto Sort, or use the '
                                                            'arrows to move it down.' % (a['name'], other['name']))
            for mm in re.finditer(r'(?i)\(?remove ([^.;,()]+)', summ):
                other = by_base.get(mods.ModManager.base_name(mm.group(1)))
                if other and other is not a:
                    out.setdefault(a['package'], []).append('"%s" says to remove "%s" (it already includes what '
                                                            'that mod does). Turn it off or delete it.'
                                                            % (a['name'], other['name']))
            mm = re.search(r'(?i)needs bad company workbench (\d+(?:\.\d+)*)', summ)
            if mm and library.Library.is_newer(mm.group(1), VERSION):
                out.setdefault(a['package'], []).append('"%s" needs Workbench %s or newer; this is %s. Use '
                                                        'Updates to get it.' % (a['name'], mm.group(1), VERSION))
        return out

    def fix_order(self):
        """Moves mods so every 'must be below' found by the order check holds, changing as little as possible."""
        pairs = self.__dict__.get('_order_pairs') or []
        if not self.mods or self.pending:
            return
        if not pairs:
            messagebox.showinfo(APP_NAME, 'The mod order has no problems: nothing to move.')
            return
        cur = [m['package'] for m in self.mods.installed]
        above = {}
        for a, b in pairs:
            above.setdefault(b, set()).add(a)
        target, placed, left = [], set(), list(cur)
        while left:
            for p in left:                       # the first one (in today's order) whose "above" mods are placed
                if above.get(p, set()) <= placed or not (above.get(p, set()) & set(left)):
                    break
            else:
                p = left[0]                      # a loop of demands: keep today's order for the rest
            target.append(p)
            placed.add(p)
            left.remove(p)
        if target == cur:
            return
        names = dict((m['package'], m['name']) for m in self.mods.installed)
        if not messagebox.askyesno(APP_NAME, 'Put the mods in this order?\n\n' + '\n'.join(
                '%d. %s' % (i + 1, names[p]) for i, p in enumerate(target)) + '\n\nThe game files the moved mods '
                'touch are rebuilt.'):
            return
        for p in cur:
            self.pending.setdefault(p, 'move')

        def work():
            t0, n = time.time(), 0
            for k, p in enumerate(target):
                i = self._mod_index(p)
                if i is not None and i != k:
                    while i > k:                 # one place at a time (only neighbours swap)
                        rels = self.mods.move(i, i - 1, progress=lambda a, b, r: self._progress(a, b, r))
                        for r in rels:
                            self.archive_cache.pop(self.index.full_path(r), None)
                        self.index.refresh(rels)
                        i -= 1
                    n += 1
            return n, time.time() - t0

        def finished(res):
            for p in cur:
                if self.pending.get(p) == 'move':
                    self.pending.pop(p, None)
            self.status_var.set('Ready')
            self.log('Fix Order: %d mod%s moved in %.0f s.' % (res[0], '' if res[0] == 1 else 's', res[1]))
            self._fill_mods()
        self._run('Fixing the mod order...', work, finished)

    # ---------------------------------------------------------------- builds in the research archive
    def _builds_for(self, m):
        want = mods.ModManager.base_name(m['name'])
        game = self._game_kind()
        out = [b for b in (self.__dict__.get('_builds') or [])
               if mods.ModManager.base_name(b['name']) == want and (not b.get('game') or not game or
                                                                    b['game'] == game)
               and b['version'] != m.get('version', '')]
        return sorted(out, key=lambda b: library._ver_key(b['version']), reverse=True)

    def _newer_build(self, m, ignore_pin=False):
        pins = self.settings.get('mod_pins') or {}
        if not ignore_pin and pins.get(mods.ModManager.base_name(m['name'])) == m.get('version', ''):
            return None                      # this older version was picked on purpose: no update reminder
        for b in self._builds_for(m):
            if library.Library.is_newer(b['version'], m.get('version', '')):
                return b
        return None

    def check_builds(self, quiet=False):
        """Looks in the research archive (builds/index.json) for newer versions of the installed mods."""
        self._builds_checking = True

        def work():
            c = research.Client(research.get_token())
            owner = c.login()
            return owner, research.builds_index(c, owner)

        def done(res):
            self._builds_checking = False
            self._builds_owner, self._builds = res
            self.status_var.set('Ready')
            if self.mods:
                self._fill_mods()
            self._fill_claude_mods()
            ups = [m for m in (self.mods.installed if self.mods else []) if self._newer_build(m)]
            if not quiet:
                messagebox.showinfo(APP_NAME, 'Updates available for: %s' % ', '.join(
                    '%s (%s)' % (m['name'], self._newer_build(m)['version']) for m in ups) if ups else
                    'Your mods are up to date with the research archive.')
            elif ups:
                self.log('Mod updates available in the research archive: %s' % ', '.join(
                    '%s %s' % (m['name'], self._newer_build(m)['version']) for m in ups))

        def failed(ex):
            self._builds_checking = False
            self._builds = []
            self.status_var.set('Ready')
            if not quiet:
                messagebox.showinfo(APP_NAME, 'Could not check the research archive: %s' % ex)
        if quiet:
            def safe():
                try:
                    return work()
                except Exception as ex:
                    return ex
            self._run('Checking for mod updates...', safe,
                      lambda r: failed(r) if isinstance(r, Exception) else done(r))
        else:
            self._run('Checking for mod updates...', work, done)

    def _cm_status(self, b):
        inst = [m for m in (self.mods.installed if self.mods else [])
                if mods.ModManager.base_name(m['name']) == mods.ModManager.base_name(b['name'])]
        if not inst:
            return 'new', 'Not installed'
        have = inst[0].get('version', '')
        if have == b['version']:
            return 'have', 'Installed'
        if library.Library.is_newer(b['version'], have):
            return 'upd', u'\u2b06 Update (you have %s)' % (have or '?')
        return 'older', 'Older (you have %s)' % have

    def _fill_claude_mods(self):
        if not hasattr(self, 'cm_list'):
            return
        self.cm_list.delete(*self.cm_list.get_children())
        self._cm_rows = {}
        builds = self.__dict__.get('_builds')
        if builds is None:
            self.cm_note.set('Checking the research archive...' if self.__dict__.get('_builds_checking') else
                             'Press Refresh List to see the mods I made for you.')
            return
        game = self._game_kind()
        shown = 0
        for b in sorted(builds, key=lambda b: b['name'].lower()):
            if game and b.get('game') and b['game'] != game:
                continue
            tag, status = self._cm_status(b)
            if tag in ('have', 'older') and not self.cm_show_all.get():
                continue
            iid = self.cm_list.insert('', 'end', text=b['name'], tags=(tag,),
                                      values=(status, b['version'], b.get('date', ''), human_size(b.get('size', 0))))
            self._cm_rows[iid] = b
            shown += 1
        total = len([b for b in builds if not game or not b.get('game') or b['game'] == game])
        fresh = sum(1 for b in builds if (not game or not b.get('game') or b['game'] == game)
                    and self._cm_status(b)[0] in ('new', 'upd'))
        try:
            self.mods_nb.tab(self._cm_frame, text="Claude's Mods (%d new)" % fresh if fresh else "Claude's Mods")
        except tk.TclError:
            pass
        self.cm_note.set('%d of my %d mods for this game shown%s. Select one to read what it does; Install (or '
                         'double-click) puts it in the game and on the Mods tab.' %
                         (shown, total, '' if self.cm_show_all.get() else ' (the ones you have are hidden)'))
        self.btn_cm_install.configure(state='disabled')

    def _on_cm_select(self, _e):
        sel = self.cm_list.selection()
        b = self._cm_rows.get(sel[0]) if sel else None
        if not b:
            return
        tag, status = self._cm_status(b)
        self.btn_cm_install.configure(state='normal' if self.mods else 'disabled',
                                      text='Update' if tag == 'upd' else ('Reinstall' if tag == 'have' else 'Install'))
        self._set_preview('%s %s\n%s\n\n%s' % (b['name'], b['version'], status, b.get('summary', '')))

    def download_mod_menu(self):
        """Download Mod: a drop-down of the mods in the research archive (new ones and updates first)."""
        builds = self.__dict__.get('_builds')
        if builds is None:
            self.check_builds(quiet=False)
            return
        game = self._game_kind()
        rows = []
        for b in builds:
            if game and b.get('game') and b['game'] != game:
                continue
            tag, status = self._cm_status(b)
            rows.append(({'new': 0, 'upd': 1, 'older': 2, 'have': 3}[tag], b['name'].lower(), b, status))
        menu = tk.Menu(self.root, tearoff=0)
        if not rows:
            menu.add_command(label='No mods for this game in the research archive yet', state='disabled')
        for k, _n, b, status in sorted(rows, key=lambda r: r[:2]):
            menu.add_command(label=u'%s %s   (%s)' % (b['name'], b['version'], status),
                             command=lambda e=b: self._get_build(e))
        menu.add_separator()
        menu.add_command(label="Show Claude's Mods (what each one does)",
                         command=lambda: (self.left_tabs.select(self._mods_tab), self.mods_nb.select(self._cm_frame)))
        menu.add_command(label='Refresh', command=lambda: self.check_builds(quiet=False))
        w = self.btn_get_mod
        try:
            menu.tk_popup(w.winfo_rootx(), w.winfo_rooty() + w.winfo_height())
        finally:
            menu.grab_release()

    def _get_build(self, b):
        if not self.mods:
            messagebox.showinfo(APP_NAME, 'Open the game folder first.')
            return
        inst = [m for m in self.mods.installed
                if mods.ModManager.base_name(m['name']) == mods.ModManager.base_name(b['name'])]

        def done(path):
            self.status_var.set('Ready')
            if inst:
                self._update_mod(inst[0]['package'], path)
            else:
                self._install_package(path)
        self._run('Downloading %s %s...' % (b['name'], b['version']), lambda: self._download_build(b), done)

    def install_claude_mod(self):
        sel = self.cm_list.selection()
        b = self._cm_rows.get(sel[0]) if sel else None
        if not b or not self.mods:
            return
        inst = [m for m in self.mods.installed
                if mods.ModManager.base_name(m['name']) == mods.ModManager.base_name(b['name'])]

        def done(path):
            self.status_var.set('Ready')
            if inst:
                self._update_mod(inst[0]['package'], path, then=self._fill_claude_mods)
            else:
                self._install_package(path)
        self._run('Downloading %s %s...' % (b['name'], b['version']), lambda: self._download_build(b), done)

    def _download_build(self, e):
        d = os.path.join(settings_dir(), 'builds')
        if not os.path.isdir(d):
            os.makedirs(d)
        out = os.path.join(d, os.path.basename(e['file']))
        c = research.Client(research.get_token())
        return research.fetch_build(c, self._builds_owner, e, out)

    def _update_from_build(self, m, e):
        self._run('Downloading %s %s...' % (e['name'], e['version']), lambda: self._download_build(e),
                  lambda path: (self.status_var.set('Ready'), self._update_mod(m['package'], path)))

    def update_all_builds(self):
        todo = [(m, self._newer_build(m)) for m in (self.mods.installed if self.mods else [])]
        todo = [(m, b) for m, b in todo if b]
        if not todo or not messagebox.askyesno(APP_NAME, 'Update these mods from the research archive?\n\n' +
                                               '\n'.join('%s %s  ->  %s' % (m['name'], m.get('version', ''),
                                                                            b['version']) for m, b in todo)):
            return

        def work():
            return [(m['package'], self._download_build(b)) for m, b in todo]

        def done(pairs):
            self.status_var.set('Ready')
            self._update_queue = list(pairs)
            self._next_queued_update()
        self._run('Downloading %d update%s...' % (len(todo), '' if len(todo) == 1 else 's'), work, done)

    def _next_queued_update(self):
        q = self.__dict__.get('_update_queue') or []
        if not q:
            return
        pkg, path = q.pop(0)
        self._update_mod(pkg, path, then=self._next_queued_update)

    # ---------------------------------------------------------------- Mod Library
    def _library(self):
        if getattr(self, '_lib', None) is None:
            try:
                self._lib = library.Library(os.path.join(settings_dir(), 'library'))
            except Exception as ex:
                self.log('Mod Library could not be opened: %s' % ex)
                self._lib = None
        return self._lib

    def _game_kind(self):
        try:
            return detect_game(self.index.root, list(self.index.archives)) or '' if self.index else ''
        except Exception:
            return ''

    def _library_keep(self, path):
        lib = self._library()
        if not lib or not path or not os.path.exists(path):
            return
        try:
            key, v, new = lib.add(path, self._game_kind())
            if new:
                self.log('Mod Library: kept "%s" %s.' % (v['name'], v['version']))
        except Exception as ex:
            self.log('Mod Library: could not keep %s (%s)' % (os.path.basename(path), ex))

    def _install_from_library(self, key, sig, replace_pkg=None):
        lib = self._library()
        v = lib.find(key, sig)
        out = os.path.join(self._av_dir() if hasattr(self, '_av_dir') else settings_dir(),
                           re.sub(r'[^A-Za-z0-9._-]+', '_', '%s %s' % (v['name'], v['version'])).strip('_') + '.zip')
        lib.build_zip(key, sig, out)
        if replace_pkg:
            self._update_mod(replace_pkg, out)
        else:
            self.install_mod(out)

    def library_window(self):
        lib = self._library()
        if lib is None:
            return
        d = tk.Toplevel(self.root)
        d.title('Mod Library')
        d.geometry('980x560')
        f = ttk.Frame(d, padding=10)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Every version of every mod you install is kept here, each file stored once. Install or '
                          'switch versions from here, and clear old downloads.', wraplength=940,
                  justify='left').pack(anchor='w')
        statv = tk.StringVar()
        ttk.Label(f, textvariable=statv, style='Hint.TLabel').pack(anchor='w', pady=(2, 6))
        box = self._scrolled_box(f)
        tv = ttk.Treeview(box, columns=('game', 'version', 'added', 'size', 'nexus'), selectmode='browse')
        for c, w, t in (('#0', 380, 'Mod'), ('game', 60, 'Game'), ('version', 80, 'Version'), ('added', 130, 'Added'),
                        ('size', 80, 'Size'), ('nexus', 200, 'Nexus')):
            tv.heading(c, text=t)
            tv.column(c, width=w, stretch=(c == '#0'))
        self._add_scrollbars(box, tv)
        box.pack(fill='both', expand=True)
        rows = {}

        def fill():
            sel = tv.selection()
            keep = rows.get(sel[0]) if sel else None
            tv.delete(*tv.get_children())
            rows.clear()
            for key in sorted(lib.data['mods'], key=lambda k: lib.data['mods'][k]['name'].lower()):
                mod = lib.data['mods'][key]
                vs = mod['versions']
                top = tv.insert('', 'end', text=mod['name'], open=False,
                                values=(mod.get('game', ''), '%d version%s' % (len(vs), '' if len(vs) == 1 else 's'),
                                        vs[-1]['added'] if vs else '', '', mod.get('nexus', '')))
                rows[top] = (key, None)
                for v in reversed(vs):
                    iid = tv.insert(top, 'end', text='%s %s' % (v['name'], v['version']),
                                    values=('', v['version'], v['added'], human_size(v.get('size', 0)), ''))
                    rows[iid] = (key, v['sig'])
                    if keep == (key, v['sig']):
                        tv.item(top, open=True)
                        tv.selection_set(iid)
            n, nv, logical, stored = lib.stats()
            statv.set('%d mods, %d versions: %s of mod files stored in %s.' % (n, nv, human_size(logical),
                                                                                human_size(stored)))
        fill()

        def picked():
            sel = tv.selection()
            return rows.get(sel[0]) if sel else None

        def install():
            p = picked()
            if not p:
                return
            key, sig = p
            mod = lib.data['mods'][key]
            sig = sig or mod['versions'][-1]['sig']
            inst = [m for m in (self.mods.installed if self.mods else [])
                    if library.base_name(m['name']) == key]
            if not self.mods:
                messagebox.showinfo(APP_NAME, 'Open the game folder first.', parent=d)
                return
            self._install_from_library(key, sig, inst[0]['package'] if inst else None)

        def save_zip():
            p = picked()
            if not p:
                return
            key, sig = p
            mod = lib.data['mods'][key]
            v = lib.find(key, sig or mod['versions'][-1]['sig'])
            out = filedialog.asksaveasfilename(parent=d, title='Save as', defaultextension='.zip',
                                               initialfile=re.sub(r'[^A-Za-z0-9 ._-]+', '', '%s %s' % (
                                                   v['name'], v['version'])).strip() + '.zip')
            if out:
                lib.build_zip(key, v['sig'], out)
                self.log('Mod Library: saved %s' % out)

        def delete():
            p = picked()
            if not p:
                return
            key, sig = p
            mod = lib.data['mods'][key]
            what = 'all %d versions of "%s"' % (len(mod['versions']), mod['name']) if sig is None else \
                '"%s" %s' % (mod['name'], lib.find(key, sig)['version'])
            if not messagebox.askyesno(APP_NAME, 'Remove %s from the Mod Library?\n\nInstalled mods are not '
                                       'affected.' % what, parent=d):
                return
            for v in (list(mod['versions']) if sig is None else [lib.find(key, sig)]):
                lib.remove_version(key, v['sig'])
            fill()

        def import_downloads():
            folders = [os.path.join(os.path.expanduser('~'), 'Downloads'), self.settings.get('mod_dir')]
            found = library.scan_for_packages(folders)
            if not found:
                messagebox.showinfo(APP_NAME, 'No mod packages (.zip with a ModInfo.ini) found in Downloads or '
                                    'your mod folder.', parent=d)
                return
            added, known = [], []
            for path in found:
                try:
                    _k, v, new = lib.add(path, self._game_kind())
                    (added if new else known).append(path)
                except Exception as ex:
                    self.log('Mod Library: skipped %s (%s)' % (path, ex))
            fill()
            gone = added + known
            msg = '%d new version%s added, %d already in the library.' % (len(added), '' if len(added) == 1 else 's',
                                                                          len(known))
            if gone and messagebox.askyesno(APP_NAME, msg + '\n\nAll %d of these .zip files are now safely in the '
                                            'library. Delete them from Downloads / your mod folder to free %s?'
                                            % (len(gone), human_size(sum(os.path.getsize(p) for p in gone))),
                                            parent=d):
                for p in gone:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
                self.log('Mod Library: deleted %d imported downloads.' % len(gone))
            else:
                self.log('Mod Library: ' + msg)

        def add_file():
            for path in filedialog.askopenfilenames(parent=d, title='Add mod packages',
                                                    filetypes=[('Mod package', '*.zip')]) or ():
                try:
                    lib.add(path, self._game_kind())
                except Exception as ex:
                    messagebox.showerror(APP_NAME, '%s:\n%s' % (os.path.basename(path), ex), parent=d)
            fill()

        def set_nexus():
            p = picked()
            if not p:
                return
            key = p[0]
            mod = lib.data['mods'][key]
            dd = tk.Toplevel(d)
            dd.title('Nexus page')
            ff = ttk.Frame(dd, padding=10)
            ff.pack(fill='both', expand=True)
            ttk.Label(ff, text='Nexus Mods page of "%s" (for example https://www.nexusmods.com/'
                               'battlefieldbadcompany2/mods/71):' % mod['name'], wraplength=520).pack(anchor='w')
            ev = tk.StringVar(value=mod.get('nexus', ''))
            ttk.Entry(ff, textvariable=ev, width=70).pack(fill='x', pady=6)

            def ok():
                url = ev.get().strip()
                if url and not library.NEXUS_RE.search(url):
                    messagebox.showerror(APP_NAME, 'That is not a Nexus Mods mod page link.', parent=dd)
                    return
                lib.set_nexus(key, url)
                dd.destroy()
                fill()
            ttk.Button(ff, text='Save', command=ok).pack(side='right')
            dd.transient(d)
            dd.grab_set()

        def open_nexus():
            p = picked()
            url = lib.data['mods'][p[0]].get('nexus') if p else ''
            if url:
                webbrowser.open(url)
            elif p:
                g = library.NEXUS_GAMES.get(lib.data['mods'][p[0]].get('game', ''), 'battlefieldbadcompany2')
                webbrowser.open('https://www.nexusmods.com/%s/search/?gsearch=%s' % (
                    g, lib.data['mods'][p[0]]['name'].replace(' ', '+')))

        def check_nexus():
            key_ = self.settings.get('nexus_api_key', '')
            if not key_:
                messagebox.showinfo(APP_NAME, 'Checking Nexus for new versions needs your personal API key: on '
                                    'nexusmods.com open your account settings, "API Keys", and copy the Personal '
                                    'API Key into App Settings... > Nexus API key. Without it, "Open Nexus Page" '
                                    'still works.', parent=d)
                return
            linked = [(k, m) for k, m in lib.data['mods'].items() if m.get('nexus')]

            def work():
                out = []
                for k, m in linked:
                    try:
                        ver, _n, _u = lib.nexus_latest(m['nexus'], key_)
                        out.append((m['name'], m['versions'][-1]['version'], ver))
                    except Exception as ex:
                        out.append((m['name'], m['versions'][-1]['version'], 'error: %s' % ex))
                return out

            def done(out):
                self.status_var.set('Ready')
                lines = ['%s: you have %s, Nexus has %s%s' % (n, have, new, '  <- newer' if
                         library.Library.is_newer(new, have) else '') for n, have, new in out]
                messagebox.showinfo(APP_NAME, '\n'.join(lines) or 'No mods are linked to a Nexus page yet.', parent=d)
            self._run('Checking Nexus...', work, done)

        b1 = ttk.Frame(f, padding=(0, 8, 0, 0))
        b1.pack(fill='x')
        for text, cmd in (('Install / Switch to This Version', install), ('Save as .zip...', save_zip),
                          ('Remove', delete)):
            ttk.Button(b1, text=text, command=cmd).pack(side='left', padx=(0, 4))
        for text, cmd in (('Import from Downloads...', import_downloads), ('Add Files...', add_file)):
            ttk.Button(b1, text=text, command=cmd).pack(side='right', padx=(4, 0))
        b2 = ttk.Frame(f, padding=(0, 6, 0, 0))
        b2.pack(fill='x')
        for text, cmd in (('Set Nexus Page...', set_nexus), ('Open Nexus Page', open_nexus),
                          ('Check Nexus for New Versions', check_nexus)):
            ttk.Button(b2, text=text, command=cmd).pack(side='left', padx=(0, 4))
        ttk.Button(b2, text='Close', command=d.destroy).pack(side='right')

    def update_mod_pick(self):
        """Update Mod... button: pick the new version for the selected mod."""
        sel = list(self.mod_list.selection()) if self.mods else []
        m = self._row_mod(sel[0]) if len(sel) == 1 else None
        if m is None:
            return
        if self.pending.get(m['package']) == 'delete':
            return
        path = filedialog.askopenfilename(title='New version of "%s"' % m['name'],
                                          initialdir=self.settings.get('mod_dir') or None,
                                          filetypes=[('Mod package', '*.zip'), ('All files', '*.*')])
        if not path:
            return
        self.settings['mod_dir'] = os.path.dirname(path)
        try:
            pkg = mods.Package(path)
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'This mod package cannot be used:\n%s' % ex)
            return
        if mods.ModManager.base_name(pkg.name) != mods.ModManager.base_name(m['name']):
            if not messagebox.askyesno(APP_NAME, 'Replace "%s" with "%s"?\n\nThe names don\'t look like two versions '
                                       'of the same mod.' % (m['name'], pkg.name)):
                return
        self._update_mod(m['package'], path)

    def _update_mod(self, old_pkg, path, then=None):
        name_before = [m['name'] for m in self.mods.installed if m['package'] == old_pkg][0]
        self.pending[old_pkg] = 'update'
        i = self._mod_index(old_pkg)
        try:
            self.mod_list.set(str(i), 'on', u'\u231b')
        except tk.TclError:
            pass
        box = {}

        def work():
            i = self._mod_index(old_pkg)
            if i is None:
                return None
            t0 = time.time()
            rels, missing = self.mods.update(i, path, progress=lambda a, b, r: self._progress(a, b, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            box['skipped'] = self.mods.skipped
            return self.mods.installed[i]['name'], len(rels), missing, time.time() - t0

        def finished(res):
            self.pending.pop(old_pkg, None)
            self.status_var.set('Ready')
            if res is None:
                self.log('"%s" was deleted before its update could run.' % name_before)
            else:
                name, n, missing, secs = res
                skipped = box.get('skipped', 0)
                now = [x for x in self.mods.installed if x['name'] == name]
                if now:                          # an older version picked on purpose stays quiet
                    pins = self.settings.setdefault('mod_pins', {})
                    base = mods.ModManager.base_name(name)
                    if self._newer_build(now[0], ignore_pin=True):
                        pins[base] = now[0].get('version', '')
                    else:
                        pins.pop(base, None)
                    self._save_settings()
                self._library_keep(path)
                self.log('Updated "%s" to "%s": %d archive%s rewritten%s in %.0f s.'
                         % (name_before, name, n - skipped, '' if n - skipped == 1 else 's',
                            ', %d already right' % skipped if skipped else '', secs))
                for m in missing:
                    self.log('  not found in this game, skipped: %s' % m)
            self._fill_mods()
            if then:
                self.root.after(100, then)
        self._run('Updating "%s"...' % name_before, work, finished)

    def _install_package(self, path, remove_after=False):
        def work():
            rels, missing = self.mods.install(path, progress=lambda i, n, r: self._progress(i, n, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            for note in list(self.mods.redirected):
                self.log('  ' + note)
            return rels, missing

        def finished(res):
            rels, missing = res
            if remove_after:
                try:
                    os.remove(path)
                except OSError:
                    pass
            self.status_var.set('Ready')
            self.log('Installed "%s": %d archives changed.' % (self.mods.installed[-1]['name'], len(rels)))
            self._library_keep(path)
            for m in missing:
                self.log('  not found in this game, skipped: %s' % m)
            self._fill_mods()
            self.left_tabs.select(self._mods_tab)
            self.status_var.set('%d archives, %d files' % (len(self.index.archives), self.index.file_count))
        self._run('Installing mod...', work, finished)

    def _on_mod_click(self, evt):
        row = self.mod_list.identify_row(evt.y)
        col = self.mod_list.identify_column(evt.x)
        if not row or not col:
            return
        name = '#0' if col == '#0' else self.mod_list.column(col, 'id')
        if name == '#0':                                   # trash can: delete this mod
            self.mod_list.selection_set(row)
            self.root.after(10, self.uninstall_mod)
            return 'break'
        if name == 'upd':                                  # Update: drop-down of other versions
            self.mod_list.selection_set(row)
            x, y = evt.x_root, evt.y_root
            self.root.after(10, lambda: self.update_mod_menu(row, x, y))
            return 'break'
        if name == 'on':
            self.mod_list.selection_set(row)
            self.root.after(10, self.toggle_mod)
            return 'break'
        if name == 'mv':                                   # Move: left arrow up, right arrow down
            self.mod_list.selection_set(row)
            box = self.mod_list.bbox(row, 'mv')
            step = -1 if not box or evt.x < box[0] + box[2] / 2 else 1
            self.root.after(10, lambda: self.move_mod(step))
            return 'break'

    def _wheel(self, widget):
        """Mouse wheel scrolling that also works while the widget is read-only (Windows, Mac and Linux)."""
        def on_wheel(evt):
            if getattr(evt, 'num', 0) == 4:
                step = -3
            elif getattr(evt, 'num', 0) == 5:
                step = 3
            else:
                step = -1 * (evt.delta // 120 if abs(evt.delta) >= 120 else (1 if evt.delta > 0 else -1)) * 3
            widget.yview_scroll(step, 'units')
            return 'break'
        widget.bind('<MouseWheel>', on_wheel)
        widget.bind('<Button-4>', on_wheel)
        widget.bind('<Button-5>', on_wheel)

    @staticmethod
    def _scrolled_box(parent):
        """A frame for a list/tree with scrollbars that can never be squeezed out."""
        box = ttk.Frame(parent)
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        return box

    @staticmethod
    def _add_scrollbars(box, widget):
        ys = ttk.Scrollbar(box, orient='vertical', command=widget.yview)
        xs = ttk.Scrollbar(box, orient='horizontal', command=widget.xview)
        widget.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        widget.grid(row=0, column=0, sticky='nsew')
        ys.grid(row=0, column=1, sticky='ns')
        xs.grid(row=1, column=0, sticky='ew')

    def _make_trash_icon(self):
        """A small trash can drawn in code (no image files, works on Tk 8.5)."""
        img = tk.PhotoImage(width=16, height=16)
        col = '#c0392b'
        rows = {2: (6, 9), 3: (2, 13), 4: (2, 13)}
        for y in range(5, 15):
            rows[y] = (4, 11)
        for y, (x0, x1) in rows.items():
            img.put(col, to=(x0, y, x1 + 1, y + 1))
        for y in range(7, 13):                 # ribs
            for x in (6, 9):
                img.put('#f5d0cc', to=(x, y, x + 1, y + 1))
        return img

    def _row_mod(self, iid):
        """The installed mod a list row shows (by identity, not position: a background job may have
        reordered or removed mods since the list was drawn)."""
        pkg = getattr(self, '_row_pkg', {}).get(iid)
        i = self._mod_index(pkg) if pkg else None
        return self.mods.installed[i] if i is not None else None

    def _mod_index(self, package):
        for i, m in enumerate(self.mods.installed):
            if m['package'] == package:
                return i
        return None

    def toggle_mod(self):
        sel = self.mod_list.selection()
        if not sel or not self.mods:
            return
        m = self._row_mod(sel[0])
        if m is None:
            return
        pkg = m['package']
        state = self.pending.get(pkg)
        if state == 'delete':
            self.log('"%s" is already waiting to be deleted.' % m['name'])
            return
        # the state it will have once the queue gets to it, so clicking twice flips it back
        now_on = (state == 'on') if state in ('on', 'off') else mods.ModManager.is_enabled(m)
        turn_on = not now_on
        self.pending[pkg] = 'on' if turn_on else 'off'
        try:
            self.mod_list.set(sel[0], 'on', u'\u231b')
        except tk.TclError:
            pass

        def work():
            i = self._mod_index(pkg)
            if i is None:
                return None
            t0 = time.time()
            rels = self.mods.set_enabled(i, turn_on, progress=lambda a, b, r: self._progress(a, b, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            return len(rels), time.time() - t0

        def finished(res):
            if self.pending.get(pkg) == ('on' if turn_on else 'off'):
                self.pending.pop(pkg, None)
            self.status_var.set('Ready')
            if res is not None:
                n, secs = res
                self.log('%s "%s" (%d archives updated in %.0f s).' % ('Enabled' if turn_on else 'Disabled',
                                                                    m['name'], n, secs))
            self._fill_mods()
            i = self._mod_index(pkg)
            if i is not None and not self.job_queue:
                self.mod_list.selection_set(str(i))
        self._run('%s "%s" (%d archives)...' % ('Turning on' if turn_on else 'Turning off', m['name'],
                                                len(m['archives'])), work, finished)

    def uninstall_mod(self):
        """Delete button / Delete key: removes the selected mods from the game and from the list."""
        sel = self.mod_list.selection()
        if not sel or not self.mods:
            return
        chosen = [m for m in (self._row_mod(x) for x in sorted(sel, key=lambda v: int(v) if v.isdigit() else 0))
                  if m is not None and self.pending.get(m['package']) != 'delete']
        if not chosen:
            return
        on = [m for m in chosen if mods.ModManager.is_enabled(m)]
        names = '\n'.join('  ' + m['name'] + ('' if mods.ModManager.is_enabled(m) else '   (off)') for m in chosen)
        extra = ('\n\nMods that are on are taken out of the game files first; anything they changed is put back, '
                 'keeping your other mods.' if on else '\n\nThese are already off, so the game files are not touched.')
        if not messagebox.askyesno(APP_NAME, 'Delete %s?\n\n%s%s' % ('this mod' if len(chosen) == 1 else
                                                                     '%d mods' % len(chosen), names, extra)):
            return

        pkgs = [m['package'] for m in chosen]
        for p_ in pkgs:
            self.pending[p_] = 'delete'
            i = self._mod_index(p_)
            try:
                self.mod_list.set(str(i), 'on', u'\u231b')
            except tk.TclError:
                pass

        def work():
            now = [self._mod_index(p_) for p_ in pkgs]
            now = [i for i in now if i is not None]
            if not now:
                return [], 0
            gone, rels = self.mods.uninstall_many(now, progress=lambda a, b, r: self._progress(a, b, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            return gone, len(rels)

        def finished(res):
            gone, n = res
            for p_ in pkgs:
                self.pending.pop(p_, None)
            self.status_var.set('Ready')
            for name in gone:
                self.log('Deleted "%s".' % name)
            if n:
                self.log('%d archives updated.' % n)
            self._fill_mods()
        self._run('Deleting %s...' % ('"%s"' % chosen[0]['name'] if len(chosen) == 1 else '%d mods' % len(chosen)),
                  work, finished)

    def export_modloader(self):
        """Saves the selected mod (or a mod .zip you pick) in BFBC2 Mod Loader's layout."""
        if not self.mods:
            messagebox.showinfo(APP_NAME, 'Open the game folder first: the export is worked out against your game files.')
            return
        sel = list(self.mod_list.selection())
        m = self._row_mod(sel[0]) if sel else None
        if m:
            src, name = m['package'], m['name']
        else:
            src = filedialog.askopenfilename(title='Mod to export for BFBC2 Mod Loader',
                                             initialdir=self.settings.get('mod_dir') or None,
                                             filetypes=[('Mod package', '*.zip'), ('All files', '*.*')])
            if not src:
                return
            try:
                name = mods.Package(src).name
            except Exception as ex:
                messagebox.showerror(APP_NAME, 'This mod package cannot be used:\n%s' % ex)
                return
        safe = re.sub(r'[^A-Za-z0-9 ._-]+', '', name).strip() or 'mod'
        out = filedialog.asksaveasfilename(title='Save the Mod Loader version as', defaultextension='.zip',
                                           initialfile='%s - Mod Loader.zip' % safe,
                                           initialdir=self.settings.get('export_dir') or None,
                                           filetypes=[('Mod Loader package', '*.zip')])
        if not out:
            return
        self.settings['export_dir'] = os.path.dirname(out)

        def work():
            return mods.export_modloader(self.mods, src, out, progress=lambda i, n, r: self._progress(i, n, r))

        def done(res):
            n, notes = res
            self.status_var.set('Ready')
            self.log('Exported "%s" for Mod Loader: %d files -> %s' % (name, n, out))
            for note in notes:
                self.log('  ' + note)
            messagebox.showinfo(APP_NAME, 'Saved "%s" for BFBC2 Mod Loader (%d files).%s\n\n%s'
                                % (name, n, '\n\nSee the log for %d note%s.' % (len(notes), '' if len(notes) == 1 else 's')
                                   if notes else '', out))
        self._run('Exporting "%s" for Mod Loader...' % name, work, done)

    def _open_path(self, path):
        try:
            os.startfile(path)
        except Exception:
            open_in_explorer(path)

    # ---------------------------------------------------------------- play
    GAME_EXES = ('bfbc2game.exe', 'bfbc2.exe', 'frost.game.main_win32_final.exe', 'frost.game.main_win32_retail.exe')

    def _find_game_exe(self):
        if not self.index:
            return []
        found = []
        root = self.index.root
        for d, dirs, files in os.walk(root):
            if d[len(root):].count(os.sep) >= 3:
                dirs[:] = []
            for fn in files:
                low = fn.lower()
                if low in self.GAME_EXES or (low.endswith('.exe') and 'bfbc2' in low and 'modloader' not in low
                                             and 'toolkit' not in low and 'server' not in low and 'setup' not in low):
                    found.append(os.path.join(d, fn))
        found.sort(key=lambda p: (self.GAME_EXES.index(os.path.basename(p).lower())
                                  if os.path.basename(p).lower() in self.GAME_EXES else 99, len(p)))
        return found

    def game_settings(self):
        exe = filedialog.askopenfilename(title='Choose the game program (.exe) that Play Game starts',
                                         initialdir=os.path.dirname(self.settings.get('game_exe', '')) or
                                         (self.index.root if self.index else None),
                                         filetypes=[('Programs', '*.exe')])
        if not exe:
            return False
        self.settings['game_exe'] = exe
        args = self._ask_text('Launch options', 'Extra command-line options for the game (usually leave empty):',
                              self.settings.get('game_args', ''))
        if args is not None:
            self.settings['game_args'] = args
        self._save_settings()
        self.log('Play Game will start %s %s' % (exe, self.settings.get('game_args', '')))
        return True

    # ------------------------------------------------------------ game settings (settings.ini)
    def _slider(self, parent, var, lo, hi, default=None):
        """A slider with the number shown live, tick labels under it, and a box for typing an exact value.
        var (a StringVar) always holds the whole number."""
        box = ttk.Frame(parent)
        try:
            start = int(float(var.get()))
        except ValueError:
            start = default if default is not None else lo
        sv = tk.DoubleVar(value=min(max(start, lo), hi))
        num = ttk.Label(box, text=str(start), width=4, anchor='e', font=('Segoe UI', 11, 'bold'))
        syncing = [False]

        def from_slider(_val):
            if syncing[0]:
                return
            n = int(round(float(sv.get())))
            syncing[0] = True
            sv.set(n)
            var.set(str(n))
            num.configure(text=str(n))
            syncing[0] = False

        def from_box(*_a):
            if syncing[0]:
                return
            try:
                n = int(str(var.get()).strip())
            except ValueError:
                return
            syncing[0] = True
            sv.set(min(max(n, lo), hi))
            num.configure(text=str(n))
            syncing[0] = False

        scale = ttk.Scale(box, from_=lo, to=hi, orient='horizontal', variable=sv, command=from_slider, length=240)
        scale.grid(row=0, column=0, sticky='ew')
        num.grid(row=0, column=1, padx=(8, 4))
        spin = ttk.Spinbox(box, from_=lo, to=hi, textvariable=var, width=5) if hasattr(ttk, 'Spinbox') \
            else tk.Spinbox(box, from_=lo, to=hi, textvariable=var, width=5)
        spin.grid(row=0, column=2, padx=(4, 0))
        ticks = ttk.Frame(box, height=18)
        ticks.grid(row=1, column=0, sticky='ew')
        step = 15 if hi - lo >= 30 else 5
        marks = list(range(lo, hi, step)) + [hi]
        if len(marks) > 2 and hi - marks[-2] < step / 2.0:
            marks.pop(-2)
        for i, mval in enumerate(marks):
            frac = float(mval - lo) / (hi - lo)
            ttk.Label(ticks, text='%d' % mval, style='Hint.TLabel').place(
                relx=frac, rely=0, anchor='nw' if i == 0 else ('ne' if i == len(marks) - 1 else 'n'))
        var.trace('w', from_box)
        var.set(str(start))
        return box

    def graphics_settings(self):
        path = self.settings.get('settings_ini') or gamecfg.default_path()
        if not os.path.isfile(path):
            messagebox.showinfo(APP_NAME, 'The game settings file was not found at\n  %s\n\nIt is created the first time '
                                'the game runs. Choose it yourself if it is somewhere else.' % path)
            path = filedialog.askopenfilename(title='Choose the BFBC2 settings.ini',
                                              filetypes=[('Settings', 'settings.ini'), ('All files', '*.*')])
            if not path:
                return
        try:
            cfg = gamecfg.SettingsFile(path)
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'Could not read %s:\n%s' % (path, ex))
            return
        self.settings['settings_ini'] = path
        self._save_settings()

        d = tk.Toplevel(self.root)
        d.title('Game Settings')
        d.transient(self.root)
        top = ttk.Frame(d, padding=(8, 8, 8, 0))
        top.pack(fill='x')
        ttk.Label(top, text='File: %s' % path, style='Hint.TLabel').pack(side='left')
        nb = ttk.Notebook(d)
        nb.pack(fill='both', expand=True, padx=8, pady=8)
        tabs = {}
        for name in ('Display', 'Quality', 'Sound', 'Performance', 'Settings File'):
            f = ttk.Frame(nb, padding=10)
            nb.add(f, text=name)
            tabs[name] = f
        vars_ = {}
        tip = ttk.Label(d, text='', style='Hint.TLabel', padding=(10, 0), wraplength=520)
        tip.pack(fill='x')

        def row(frame, r, label, widget, help_text):
            ttk.Label(frame, text=label).grid(row=r, column=0, sticky='w', pady=2, padx=(0, 12))
            widget.grid(row=r, column=1, sticky='w', pady=2)
            if help_text:
                widget.bind('<Enter>', lambda e: tip.config(text=help_text))
                widget.bind('<FocusIn>', lambda e: tip.config(text=help_text))

        # resolution
        modes = gamecfg.display_modes()
        sizes = []
        for w_, h_, _r in modes:
            if '%d x %d' % (w_, h_) not in sizes:
                sizes.append('%d x %d' % (w_, h_))
        res_var = tk.StringVar(value='%s x %s' % (cfg.get('WindowSettings', 'Width', '1280'),
                                                  cfg.get('WindowSettings', 'Height', '720')))
        res_box = ttk.Combobox(tabs['Display'], textvariable=res_var, values=sizes, width=14)
        row(tabs['Display'], 0, 'Resolution', res_box, 'Pick a size your monitor supports, or type one, e.g. 2560 x 1440.')
        hz_var = tk.StringVar(value=cfg.get('WindowSettings', 'RefreshRate', '60'))
        hz_box = ttk.Combobox(tabs['Display'], textvariable=hz_var, width=8)
        row(tabs['Display'], 1, 'Refresh rate (Hz)', hz_box, 'How many times a second the monitor redraws. Pick the '
                                                            'highest your monitor offers at this resolution.')

        def rates(*_):
            m = re.match(r'\s*(\d+)\s*[xX*]\s*(\d+)', res_var.get())
            got = sorted(set(r for w_, h_, r in modes if m and (w_, h_) == (int(m.group(1)), int(m.group(2)))),
                         reverse=True)
            hz_box.configure(values=[str(r) for r in got] or ['60', '75', '120', '144', '165', '240'])
            if got and hz_var.get() not in [str(r) for r in got]:
                hz_var.set(str(got[0]))
        res_box.bind('<<ComboboxSelected>>', rates)
        rates()

        rows = {'Display': 2, 'Quality': 0, 'Sound': 0}
        preset_var = [None]

        def on_quality_change(key):
            if key in gamecfg.PRESET_KEYS and preset_var[0] is not None and preset_var[0].get() != 'custom':
                preset_var[0].set('custom')

        def apply_preset(*_):
            p = preset_var[0].get()
            if p in gamecfg.QUALITY:
                for k in gamecfg.PRESET_KEYS:
                    vars_[('Graphics', k)].set(p)

        for section, key, label, kind, choices, help_text in gamecfg.FIELDS:
            tab = 'Sound' if section == 'Sound' else ('Display' if key in ('Fullscreen', 'VSync', 'Fov', 'DxVersion',
                                                                            'RenderAheadLimit') else 'Quality')
            frame = tabs[tab]
            value = cfg.get(section, key)
            if kind == 'bool':
                v = tk.BooleanVar(value=(str(value).lower() == 'true'))
                w = ttk.Checkbutton(frame, variable=v)
            elif kind == 'int':
                v = tk.StringVar(value=value if value is not None else '55')
                w = self._slider(frame, v, choices[0], choices[1], default=55 if key == 'Fov' else None)
            else:
                v = tk.StringVar(value=value if value is not None else choices[-1])
                w = ttk.Combobox(frame, textvariable=v, values=choices, width=10, state='readonly')
                if key == 'MainQuality':
                    preset_var[0] = v
                    w.bind('<<ComboboxSelected>>', apply_preset)
                else:
                    w.bind('<<ComboboxSelected>>', lambda e, k=key: on_quality_change(k))
            if kind == 'bool':
                v.trace('w', lambda _n, _i, _m, k=key: on_quality_change(k))
            vars_[(section, key)] = v
            row(frame, rows[tab], label, w, help_text)
            rows[tab] += 1

        pf = tabs['Performance']
        root_dir = self.index.root if self.index else None
        st = overlay.status(root_dir) if root_dir else None
        ov_on = tk.BooleanVar(value=st is not None and bool(st['hud']))
        ttk.Checkbutton(pf, text='Show the performance overlay in the game', variable=ov_on).grid(
            row=0, column=0, columnspan=2, sticky='w')
        ov_items = {}
        for i, (key, label) in enumerate(overlay.HUD_ITEMS):
            v = tk.BooleanVar(value=(key in st['hud']) if st else key in ('fps', 'frametimes'))
            ov_items[key] = v
            ttk.Checkbutton(pf, text=label, variable=v).grid(row=1 + i, column=0, sticky='w', padx=(22, 0))
        cap_var = tk.StringVar(value=str(st['fps_cap']) if st and st['fps_cap'] else '0')
        r0 = 2 + len(overlay.HUD_ITEMS)
        ttk.Label(pf, text='Frame-rate cap (0 = none)').grid(row=r0, column=0, sticky='w', pady=(10, 0))
        (ttk.Spinbox if hasattr(ttk, 'Spinbox') else tk.Spinbox)(pf, from_=0, to=500, increment=5, textvariable=cap_var, width=6).grid(row=r0, column=1,
                                                                                         sticky='w', pady=(10, 0))
        ttk.Label(pf, text='Bad Company 2 has no frame counter or frame-rate cap of its own. These use DXVK (free, '
                           'open source), which runs the game on Vulkan and draws a small overlay in the top-left '
                           'corner. It often runs smoother on new cards too, and needs a card with Vulkan 1.3 (most '
                           'from 2016 on). Workbench downloads it once and puts four DLLs and dxvk.conf next to '
                           'BFBC2Game.exe; untick everything and set the cap to 0 to take it all out again (DLLs '
                           'that were there before come back).', style='Hint.TLabel', wraplength=480,
                  justify='left').grid(row=r0 + 1, column=0, columnspan=2, sticky='w', pady=(10, 0))
        ttk.Label(pf, text='Now: %s' % ('installed (overlay %s, cap %s)' % (', '.join(st['hud']) or 'off',
                                                                           st['fps_cap'] or 'none')
                                         if st else 'not installed'),
                  style='Hint.TLabel').grid(row=r0 + 2, column=0, columnspan=2, sticky='w', pady=(6, 0))

        def apply_overlay():
            """After Save: put DXVK in, change its settings, or take it out."""
            if not root_dir:
                return
            hud = [k for k, v in ov_items.items() if v.get()] if ov_on.get() else []
            hud = [k for k, _l in overlay.HUD_ITEMS if k in hud]
            try:
                cap = max(0, int(str(cap_var.get()).strip() or '0'))
            except ValueError:
                cap = 0
            now = overlay.status(root_dir)
            if not hud and not cap:
                if now is not None:
                    overlay.remove(root_dir)
                    self.log('Performance overlay and frame-rate cap taken out (DXVK removed).')
                return
            if now is not None and now['hud'] == hud and now['fps_cap'] == cap:
                return

            def work():
                overlay.install(root_dir, os.path.join(settings_dir(), 'tools'), hud, cap)
                return hud, cap

            def done(res):
                self.status_var.set('Ready')
                self.log('Performance overlay: %s; frame-rate cap: %s (DXVK %s next to BFBC2Game.exe).'
                         % (', '.join(res[0]) or 'off', res[1] or 'none', overlay.VERSION))
            self._run('Setting up the performance overlay...', work, done)

        raw = tk.Text(tabs['Settings File'], width=70, height=22, font=('Consolas', 9))
        raw.pack(fill='both', expand=True)
        raw.insert('1.0', cfg.text())
        raw.config(state='disabled')
        ttk.Label(tabs['Settings File'], text='This is the file as it is now on disk. Every line Workbench does not '
                  'know about is kept as it is when you save.', foreground='#555').pack(anchor='w', pady=(4, 0))

        def collect():
            m = re.match(r'\s*(\d+)\s*[xX*]\s*(\d+)', res_var.get())
            if not m:
                raise ValueError('The resolution should look like 1920 x 1080.')
            cfg.set('WindowSettings', 'Width', m.group(1))
            cfg.set('WindowSettings', 'Height', m.group(2))
            hz = str(hz_var.get()).strip()
            if not hz.isdigit():
                raise ValueError('The refresh rate should be a number, like 144.')
            cfg.set('WindowSettings', 'RefreshRate', hz)
            for (section, key), v in vars_.items():
                kind = [f[3] for f in gamecfg.FIELDS if f[0] == section and f[1] == key][0]
                if kind == 'bool':
                    cfg.set(section, key, 'true' if v.get() else 'false')
                elif kind == 'int':
                    val = int(str(v.get()).strip())
                    cfg.set(section, key, str(val))
                else:
                    cfg.set(section, key, v.get())

        backup = path + '.workbench-backup'

        def save():
            if gamecfg.game_running() and not messagebox.askyesno(
                    APP_NAME, 'The game is running. It writes its own settings when it closes, which would undo '
                              'these changes.\n\nSave anyway?', parent=d):
                return
            try:
                collect()
                if not os.path.exists(backup):
                    shutil.copy2(path, backup)
                cfg.save()
            except Exception as ex:
                messagebox.showerror(APP_NAME, 'Settings were not saved:\n%s' % ex, parent=d)
                return
            self.log('Saved game settings to %s (first-time backup: %s)' % (path, backup))
            d.destroy()
            apply_overlay()

        def restore():
            if not os.path.exists(backup):
                messagebox.showinfo(APP_NAME, 'There is no backup yet. One is made the first time you save here.',
                                    parent=d)
                return
            if messagebox.askyesno(APP_NAME, 'Put back the settings file as it was before Workbench first changed '
                                             'it?', parent=d):
                shutil.copy2(backup, path)
                self.log('Restored game settings from %s' % backup)
                d.destroy()

        def open_file():
            try:
                os.startfile(path)
            except Exception:
                open_in_explorer(path)

        b = ttk.Frame(d, padding=8)
        b.pack(fill='x')
        ttk.Button(b, text='Restore Original', command=restore).pack(side='left')
        ttk.Button(b, text='Open in Notepad', command=open_file).pack(side='left', padx=(4, 0))
        ttk.Button(b, text='Save', command=save).pack(side='right')
        ttk.Button(b, text='Cancel', command=d.destroy).pack(side='right', padx=(0, 6))
        d.grab_set()

    def _ask_mod_info(self, parent, title, default_name, n_copies):
        """Name/version/author/summary, where it applies, and where to save. None when cancelled."""
        d = tk.Toplevel(parent)
        d.title(title)
        d.transient(parent)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        vals = {}
        for r, (key, label, default) in enumerate((('name', 'Mod name', default_name), ('version', 'Version', '1.00'),
                                                   ('author', 'Author', self.settings.get('author', '')),
                                                   ('summary', 'Summary', ''))):
            ttk.Label(f, text=label + ':').grid(row=r, column=0, sticky='w', pady=2)
            v = tk.StringVar(value=default)
            e = ttk.Entry(f, textvariable=v, width=60)
            e.grid(row=r, column=1, sticky='we', pady=2)
            self._add_edit_menu(e)
            vals[key] = v
        every = tk.BooleanVar(value=n_copies > 1)
        ttk.Checkbutton(f, text='Apply to every copy of this file (%d archive%s)' % (n_copies, '' if n_copies == 1 else 's'),
                        variable=every).grid(row=4, column=0, columnspan=2, sticky='w', pady=(8, 0))
        ttk.Label(f, text='Copies whose content differs from the one you edited are skipped and listed in the log.',
                  style='Hint.TLabel').grid(row=5, column=0, columnspan=2, sticky='w')
        res = []

        def ok():
            name = vals['name'].get().strip()
            if not name:
                return
            fn = re.sub(r'[^A-Za-z0-9 ._-]+', '', name).strip() or 'My mod'
            path = filedialog.asksaveasfilename(parent=d, title='Save mod package', initialfile=fn + '.zip',
                                                defaultextension='.zip', filetypes=[('Mod package', '*.zip')],
                                                initialdir=self.settings.get('mod_save_dir') or None)
            if not path:
                return
            self.settings['mod_save_dir'] = os.path.dirname(path)
            self.settings['author'] = vals['author'].get().strip()
            self._save_settings()
            res.append((name, vals['version'].get().strip() or '1.00', vals['author'].get().strip(),
                        vals['summary'].get().strip(), bool(every.get()), path))
            d.destroy()
        b = ttk.Frame(f, padding=(0, 10, 0, 0))
        b.grid(row=6, column=0, columnspan=2, sticky='we')
        ttk.Button(b, text='Save...', command=ok).pack(side='right')
        ttk.Button(b, text='Cancel', command=d.destroy).pack(side='right', padx=(0, 6))
        d.grab_set()
        parent.wait_window(d)
        return res[0] if res else None

    def _ask_text(self, title, prompt, value):
        d = tk.Toplevel(self.root)
        d.title(title)
        d.transient(self.root)
        ttk.Label(d, text=prompt, padding=8).pack(fill='x')
        v = tk.StringVar(value=value)
        e = ttk.Entry(d, textvariable=v, width=60)
        e.pack(padx=8, fill='x')
        self._add_edit_menu(e)
        res = []
        b = ttk.Frame(d, padding=8)
        b.pack(fill='x')
        ttk.Button(b, text='OK', command=lambda: (res.append(v.get().strip()), d.destroy())).pack(side='right')
        ttk.Button(b, text='Cancel', command=d.destroy).pack(side='right', padx=(0, 6))
        e.bind('<Return>', lambda ev: (res.append(v.get().strip()), d.destroy()))
        e.focus_set()
        d.grab_set()
        self.root.wait_window(d)
        return res[0] if res else None

    def play_game(self):
        exe = self.settings.get('game_exe')
        if not exe or not os.path.isfile(exe):
            found = self._find_game_exe()
            if len(found) >= 1 and messagebox.askyesno(APP_NAME, 'Start the game with\n  %s ?\n\n'
                                                       '(Use the "..." button next to Play Game to pick a different '
                                                       'program or add launch options.)' % found[0]):
                exe = found[0]
                self.settings['game_exe'] = exe
                self._save_settings()
            elif not self.game_settings():
                return
            exe = self.settings['game_exe']
        if self.busy:
            messagebox.showinfo(APP_NAME, 'Wait until the current job finishes before starting the game.')
            return
        args = self.settings.get('game_args', '').split()
        try:
            subprocess.Popen([exe] + args, cwd=os.path.dirname(exe))
            self.log('Started %s' % exe)
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'The game could not be started:\n%s' % ex)

    # ------------------------------------------------------------ Project Rome (experimental)
    def rome_window(self):
        if not self.index:
            messagebox.showinfo(APP_NAME, 'Open the Bad Company 2 game folder first.')
            return
        if getattr(self, '_rome_win', None) is not None and self._rome_win.winfo_exists():
            self._rome_win.lift()
            return
        root = self.index.root
        d = self._rome_win = tk.Toplevel(self.root)
        d.title('Project Rome (experimental)')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Project Rome is the Venice Unleashed service that keeps Bad Company 2 online. '
                          'It is one file, dinput8.dll, in the game folder.',
                  wraplength=460, justify='left').pack(anchor='w')
        info = ttk.Frame(f, padding=(0, 10))
        info.pack(fill='x')
        rows = {}
        for key, label in (('game', 'Game program:'), ('patch', 'Game patch:'), ('hook', 'Project Rome:'),
                           ('build', 'Installed build:'), ('latest', 'Newest build:'), ('mods', 'Your mods:'),
                           ('clash', 'Other add-ons:')):
            r = len(rows)
            ttk.Label(info, text=label).grid(row=r, column=0, sticky='nw', padx=(0, 8), pady=1)
            v = tk.StringVar()
            ttk.Label(info, textvariable=v, wraplength=360, justify='left').grid(row=r, column=1, sticky='w', pady=1)
            rows[key] = v
        rows['latest'].set('not checked')
        btns = ttk.Frame(f)
        btns.pack(fill='x', pady=(4, 0))
        toggle = ttk.Button(btns)
        toggle.pack(side='left')

        def refresh():
            st = rome.status(root)
            rows['game'].set(st['exe'] and ('%s  (version %s)' % (os.path.basename(st['exe']), st['exe_version'] or '?'))
                             or 'BFBC2Game.exe not found in %s' % root)
            if not st['exe']:
                rows['patch'].set('-')
            elif st['patched']:
                rows['patch'].set('build %s%s - Project Rome supports it' % (
                    st['patched'], ' (R11, the last patch)' if st['patched'] == '795745' else ''))
            else:
                rows['patch'].set('Could not confirm R11 (795745). If Project Rome says "Failed to initialize", '
                                  'the game needs the last patch.')
            if not st['hook']:
                rows['hook'].set('Not installed (no dinput8.dll). Download it from the Project Rome page, then '
                                 'use Install from File.')
                toggle.configure(text='Turn On', state='disabled')
            else:
                what = 'Project Rome' if st['is_rome'] else 'a dinput8.dll that may not be Project Rome'
                if st['is_rome'] and rome.old_domain(st['hook']):
                    what += ' - an older copy (checks emulatornexus.com); get the newest from the Download Page'
                rows['hook'].set('%s - %s' % ('ON' if st['hook_on'] else 'OFF (renamed to dinput8.dll.off)', what))
                toggle.configure(text='Turn Off' if st['hook_on'] else 'Turn On', state='normal')
            if st['hook']:
                import time as _t
                bits = []
                if st['hook_build']:
                    bits.append('build %s' % st['hook_build'])
                if st['hook_version'] and st['hook_version'] != '0.0.0.0':
                    bits.append('file version %s' % st['hook_version'])
                bits.append('%s, dated %s' % (human_size(st['hook_size'] or 0),
                                              _t.strftime('%Y-%m-%d', _t.localtime(st['hook_date'] or 0))))
                rows['build'].set(', '.join(bits))
            else:
                rows['build'].set('-')
            n = len(self.mods.installed) if self.mods else 0
            on = sum(1 for m in self.mods.installed if mods.ModManager.is_enabled(m)) if self.mods else 0
            rows['mods'].set('%d installed, %d turned on. Online servers can refuse or kick changed game files; '
                             'turn mods off on the Mods tab before playing online if unsure.' % (n, on)
                             if n else 'none installed')
            rows['clash'].set(', '.join(st['other_hooks']) + ' found. ReShade and Project Rome are known not to '
                              'work together.' if st['other_hooks'] else 'none found')
            d._st = st

        def do_toggle():
            st = getattr(d, '_st', None)
            if not st or not st['hook']:
                return
            try:
                p = rome.set_enabled(root, not st['hook_on'])
                self.log('Project Rome turned %s (%s)' % ('on' if not st['hook_on'] else 'off', os.path.basename(p)))
            except rome.RomeError as ex:
                messagebox.showerror(APP_NAME, str(ex), parent=d)
            refresh()

        def check():
            rows['latest'].set('checking...')
            res = []

            def work():
                try:
                    res.append(rome.latest_build())
                except rome.RomeError as ex:
                    res.append(ex)
            import threading

            def poll():
                if not res:
                    d.after(200, poll)
                    return
                if not d.winfo_exists():
                    return
                v = res[0]
                if isinstance(v, Exception):
                    rows['latest'].set(str(v))
                else:
                    mine = getattr(d, '_st', {}).get('hook_build')
                    note = ''
                    if mine:
                        note = ' (you have the newest)' if mine == v else ' (yours is %s: get the new one)' % mine
                    rows['latest'].set('build %s%s' % (v, note))
            t = threading.Thread(target=work)
            t.daemon = True
            t.start()
            poll()
        toggle.configure(command=do_toggle)

        def do_install():
            src = filedialog.askopenfilename(title='Choose the Project Rome dinput8.dll you downloaded',
                                             filetypes=[('Project Rome', 'dinput8.dll'), ('DLL files', '*.dll')],
                                             parent=d)
            if not src:
                return
            try:
                dst, backup = rome.install(root, src)
            except rome.RomeError as ex:
                messagebox.showerror(APP_NAME, str(ex), parent=d)
                return
            self.log('Project Rome installed: %s%s' % (dst, (' (the old one is kept as %s)' % os.path.basename(backup))
                                                       if backup else ''))
            if rome.old_domain(dst):
                messagebox.showinfo(APP_NAME, 'Installed. This copy is an older Project Rome release (it checks '
                                    'emulatornexus.com); if the game says it is out of date, get the newest from the '
                                    'Download Page.', parent=d)
            refresh()
        ttk.Button(btns, text='Install from File...', command=do_install).pack(side='left', padx=(6, 0))
        ttk.Button(btns, text='Check Newest Build', command=check).pack(side='left', padx=(6, 0))
        ttk.Button(btns, text='Download Page', command=lambda: webbrowser.open(rome.PAGE)).pack(side='left', padx=(6, 0))
        ttk.Button(btns, text='FAQ', command=lambda: webbrowser.open(rome.FAQ)).pack(side='left', padx=(6, 0))
        showbtn = tk.BooleanVar(value=bool(self.settings.get('rome_button')))

        def set_button():
            self._set_setting('rome_button', bool(showbtn.get()))
            if showbtn.get():
                self.btn_rome.pack(side='left', padx=(4, 0), after=self.btn_play_more)
            else:
                self.btn_rome.pack_forget()
        ttk.Checkbutton(f, text='Show a "Project Rome..." button next to Play Game', variable=showbtn,
                        command=set_button).pack(anchor='w', pady=(10, 0))
        ttk.Label(f, text='Experimental, not in the public notes yet. Open it from Ctrl+Shift+A (or Ctrl+Shift+R).',
                  style='Hint.TLabel').pack(anchor='w', pady=(4, 0))
        b = ttk.Frame(f, padding=(0, 10, 0, 0))
        b.pack(fill='x')
        ttk.Button(b, text='Close', command=d.destroy).pack(side='right')
        refresh()

    # ------------------------------------------------------------ Send to Claude (private research archive)
    def _game_folder_name(self):
        label = self.extra._game() if self.index else 'files'
        return re.sub(r'[^A-Za-z0-9 ._()-]+', '', label).strip() or 'game'

    def research_window(self):
        if getattr(self, '_res_win', None) is not None and self._res_win.winfo_exists():
            self._res_win.lift()
            return
        d = self._res_win = tk.Toplevel(self.root)
        d.title('Dev Window')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        gamev = tk.StringVar()
        ttk.Label(f, textvariable=gamev, font=('TkDefaultFont', 11, 'bold')).pack(anchor='w')
        notev = tk.StringVar()
        ttk.Label(f, textvariable=notev, wraplength=600, justify='left', foreground='#2a7a2a').pack(anchor='w')
        ttk.Label(f, text='Send to Claude: files go to a private GitHub repository on your account (%s), where '
                          'Claude can read them. Files already there with the same content are skipped. '
                          'Each game tab keeps its own list.' % research.REPO_NAME,
                  wraplength=600, justify='left').pack(anchor='w', pady=(4, 0))
        acct = tk.StringVar(value='GitHub: not checked yet')
        ttk.Label(f, textvariable=acct).pack(anchor='w', pady=(4, 0))
        top = ttk.Frame(f)
        top.pack(fill='x', pady=(4, 8))
        cols = ('size', 'dest')
        box = ttk.Frame(f)
        box.pack(fill='both', expand=True)
        tv = ttk.Treeview(box, columns=cols, height=10, selectmode='extended')
        tv.heading('#0', text='File')
        tv.heading('size', text='Size')
        tv.heading('dest', text='Goes to')
        tv.column('#0', width=260)
        tv.column('size', width=80, anchor='e')
        tv.column('dest', width=300)
        ys = ttk.Scrollbar(box, orient='vertical', command=tv.yview)
        xs = ttk.Scrollbar(box, orient='horizontal', command=tv.xview)
        tv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side='right', fill='y')
        xs.pack(side='bottom', fill='x')
        tv.pack(side='left', fill='both', expand=True)
        total = tk.StringVar()
        ttk.Label(f, textvariable=total, style='Hint.TLabel').pack(anchor='w', pady=(4, 0))
        items = {}          # iid -> (dest, size, kind, source), for the game tab shown
        upload_btn = {}
        lists = self.__dict__.setdefault('_dev_lists', {})     # game tag -> [(label, dest, size, kind, source)]
        cur = {'tag': None}

        def show_total():
            n = sum(v[1] for v in items.values())
            total.set('%d files, %s%s' % (len(items), human_size(n),
                                           '  (big: this can take a long time)' if n > 1024 ** 3 else '')
                      if items else '')
            btn = upload_btn.get('w')
            if btn is not None:
                game = self._game_folder_name() if self.index else ''
                btn.configure(text=('Upload %d file%s (%s) for %s' % (len(items), '' if len(items) == 1 else 's',
                                                                     human_size(n), game)) if items else 'Upload')

        dests = set()

        def add(label, dest, size, kind, source, refresh=True):
            dest = research.clean_path(dest)
            if dest in dests:
                return
            dests.add(dest)
            iid = tv.insert('', 'end', text=label, values=(human_size(size), dest))
            items[iid] = (dest, size, kind, source)
            if refresh:
                show_total()

        def switch(tag):
            if cur['tag'] is not None:
                lists[cur['tag']] = [(tv.item(i, 'text'),) + items[i] for i in tv.get_children('') if i in items]
            for i in tv.get_children(''):
                tv.delete(i)
            items.clear()
            dests.clear()
            cur['tag'] = tag
            for row in lists.get(tag, []):
                add(*row)
            show_total()
            try:
                show_ask()
            except NameError:
                pass

        def add_selected():
            if not self.current:
                messagebox.showinfo(APP_NAME, 'Select a file in the game first.', parent=d)
                return
            arc, name, typ, size = self.current
            add(name.split('/')[-1], 'files/%s/%s' % (self._game_folder_name(), name), size, 'entry', (arc, name))

        def add_archive():
            if not self.current:
                messagebox.showinfo(APP_NAME, 'Select a file in the game first: its whole archive is added.', parent=d)
                return
            path = self._abs_archive(self.current[0])
            rel = os.path.relpath(path, self.index.root) if self.index else os.path.basename(path)
            add(os.path.basename(path), 'archives/%s/%s' % (self._game_folder_name(), rel),
                os.path.getsize(path), 'file', path)

        def add_folder():
            folder = filedialog.askdirectory(title='Choose a folder to send (for example one level folder)',
                                             initialdir=self.index.root if self.index else None, parent=d)
            if not folder:
                return
            in_game = bool(self.index) and os.path.normcase(os.path.abspath(folder)).startswith(
                os.path.normcase(os.path.abspath(self.index.root)))
            if not in_game:                 # any other folder (an unpacked download...): same as dropping it here
                dropped([folder])
                return
            base = self.index.root
            for dp, _dn, fns in os.walk(folder):
                for fn in fns:
                    p = os.path.join(dp, fn)
                    add(fn, 'archives/%s/%s' % (self._game_folder_name(), os.path.relpath(p, base)),
                        os.path.getsize(p), 'file', p)

        def add_reports():
            sd = settings_dir()
            for sub in ('weaponlists', 'assetlists'):
                dd = os.path.join(sd, sub)
                if os.path.isdir(dd):
                    for fn in sorted(os.listdir(dd)):
                        p = os.path.join(dd, fn)
                        add('%s/%s' % (sub, fn), 'reports/%s/%s' % (sub, fn), os.path.getsize(p), 'file', p)
            p = os.path.join(sd, 'eventlog.txt')
            if os.path.isfile(p):
                add('eventlog.txt', 'reports/eventlog.txt', os.path.getsize(p), 'file', p)

        def add_files():
            for p in filedialog.askopenfilenames(title='Choose files to send', parent=d) or ():
                add(os.path.basename(p), 'uploads/%s' % os.path.basename(p), os.path.getsize(p), 'file', p)

        def remove():
            for iid in tv.selection():
                v = items.pop(iid, None)
                if v:
                    dests.discard(v[0])
                tv.delete(iid)

        def dropped(paths):                 # files or folders dragged here from Explorer
            res = []

            def work():
                rows = []
                for path in paths:
                    if os.path.isdir(path):
                        files_ = []
                        for dp, _dn, fns in os.walk(path):
                            for fn in fns:
                                files_.append(os.path.join(dp, fn))
                        size = 0
                        for f_ in files_:
                            try:
                                size += os.path.getsize(f_)
                            except OSError:
                                pass
                        name = os.path.basename(os.path.normpath(path))
                        if len(files_) > 200:       # a big folder is one row; its files are listed when uploading
                            rows.append(('%s  (folder, %d files)' % (name, len(files_)), 'uploads/' + name,
                                         size, 'folder', path))
                        else:
                            base = os.path.dirname(os.path.abspath(path))
                            for f_ in files_:
                                rel = os.path.relpath(f_, base).replace('\\', '/')
                                try:
                                    rows.append((os.path.basename(f_), 'uploads/' + rel, os.path.getsize(f_), 'file', f_))
                                except OSError:
                                    pass
                    elif os.path.isfile(path):
                        rows.append((os.path.basename(path), 'uploads/' + os.path.basename(path),
                                     os.path.getsize(path), 'file', path))
                res.append(rows)
            t_ = threading.Thread(target=work)
            t_.daemon = True
            t_.start()

            def poll():
                if not d.winfo_exists():
                    return
                if not res:
                    d.after(200, poll)
                    return
                rows = res[0]
                for r_ in rows:
                    add(*r_, refresh=False)
                show_total()
                self.log('Dev Window: %d dropped item%s added.' % (len(rows), '' if len(rows) == 1 else 's'))
                notev.set('')
            notev.set('Reading what you dropped...')
            poll()

        def read_ask():
            """Claude's current request for this game (requests.json in the research archive), or None."""
            try:
                c = research.Client(research.get_token())
                r = c.call('GET', '/repos/%s/%s/contents/requests.json' % (c.login(), research.REPO_NAME),
                           ok404=True)
                req = json.loads(base64.b64decode(r['content']).decode('utf-8')) if r else None
            except Exception:
                req = None
            kind = detect_game(self.index.root, list(self.index.archives)) if self.index else None
            ask = ((req or {}).get('games') or {}).get(kind or '')
            return ask if ask and any(ask.get(k) for k in ('archives', 'archives_with', 'files', 'mods')) else None

        def show_ask():
            """The ask button: yellow 'Claude asks: ...' when there is a request, else 'No new asks'."""
            box = []

            def got():
                if box:
                    if not d.winfo_exists():
                        return
                    ask = box[0]
                    if ask:
                        ask_btn.configure(text=u'Claude asks: %s' % (ask.get('title') or 'files'),
                                          style='Update.TButton', state='normal')
                        notev.set(ask.get('note') or '')
                    else:
                        ask_btn.configure(text='No new asks', style='TButton', state='disabled')
                elif d.winfo_exists():
                    d.after(300, got)
            t = threading.Thread(target=lambda: box.append(read_ask()))
            t.daemon = True
            t.start()
            got()

        def add_suggested():
            if not self.index:
                messagebox.showinfo(APP_NAME, 'Open a game first.', parent=d)
                return
            tag = cur['tag']
            notev.set('Reading what Claude asks for...')

            def work():
                ask = read_ask()
                if ask:
                    return ask.get('note') or '', self._request_picks(ask), 'Claude\'s request', ask.get('mods')
                return 'No new asks right now.', [], 'no request', None

            def done(res):
                if not d.winfo_exists() or cur['tag'] != tag:
                    return
                note, rels, why, mods_rx = res
                notev.set(note)
                before = len(items)
                if mods_rx and self.mods:        # installed mod packages Claude asks to see
                    try:
                        mrx = re.compile(mods_rx)
                    except re.error:
                        mrx = None
                    for m in (self.mods.installed if mrx else ()):
                        pkg = m.get('package') or ''
                        if mrx.search(m.get('name', '') or '') and os.path.isfile(pkg):
                            add('Mod: %s' % m.get('name'), 'mods/%s/%s' % (self._game_folder_name(),
                                                                         os.path.basename(pkg)),
                                os.path.getsize(pkg), 'file', pkg)
                for rel in rels:
                    path = self.index.full_path(rel)
                    if os.path.isfile(path):
                        add(os.path.basename(path), 'archives/%s/%s' % (self._game_folder_name(), rel),
                            os.path.getsize(path), 'file', path)
                add_reports()
                self.log('Send to Claude: suggested %d files for %s (%s)' % (len(items) - before,
                                                                             self._game_folder_name(), why))
            res = []
            t = threading.Thread(target=lambda: res.append(work()))
            t.daemon = True
            t.start()

            def poll():
                if res:
                    done(res[0])
                elif d.winfo_exists():
                    d.after(200, poll)
            poll()

        ask_btn = ttk.Button(top, text='Checking for asks...', command=add_suggested, state='disabled')
        ask_btn.pack(side='left', padx=(0, 8))
        d.after(200, show_ask)
        for text, cmd in (('Selected File', add_selected), ("Selected File's Archive", add_archive),
                          ('Folder...', add_folder), ('Reports and Log', add_reports), ('Files...', add_files)):
            ttk.Button(top, text=text, command=cmd).pack(side='left', padx=(0, 4))
        ttk.Button(top, text='Remove', command=remove).pack(side='right')
        hooks = []
        for w_ in (f, tv):                 # the window's content and its list (as on the Mods tab)
            try:
                h_ = filedrop.enable(w_, dropped)
                if h_:
                    hooks.append(h_)
            except Exception:
                pass
        if hooks:
            d._drop_hooks = hooks
            ttk.Label(f, text='Tip: drag files or folders here from Explorer (a video, screenshots...) to add them.',
                      style='Hint.TLabel').pack(anchor='w', before=box)
        bottom = ttk.Frame(f, padding=(0, 10, 0, 0))
        bottom.pack(fill='x')
        ttk.Button(bottom, text='Sign In to GitHub', command=lambda: self._research_sign_in(d)).pack(side='left')
        ttk.Button(bottom, text='Publish and Update...', command=self.publish_window).pack(side='left', padx=(6, 0))
        btn_rome = ttk.Button(bottom, text='Project Rome...', command=self.rome_window)
        btn_match = ttk.Button(bottom, text='Private Match...', command=self.private_match_window)

        def show_game():                     # follows the game tab you are on
            if not d.winfo_exists():
                return
            tag = self._game_tag() if self.index else None
            kind = detect_game(self.index.root, list(self.index.archives)) if self.index else None
            av = getattr(self, '_available', None)
            gamev.set('Dev Window - %s      (Workbench %s%s)' % (
                self._game_folder_name() if self.index else 'no game open', VERSION,
                (u' - update %s available!' % av['version']) if av and updater.is_newer(av['version'], VERSION)
                else ''))
            if tag != cur['tag']:
                switch(tag)
                for b_ in (btn_rome, btn_match):
                    b_.pack_forget()
                if kind == 'bc2':
                    btn_rome.pack(side='left', padx=(6, 0))
                elif kind == '1943':
                    btn_match.pack(side='left', padx=(6, 0))
            d.after(700, show_game)
        ttk.Button(bottom, text='Close', command=d.destroy).pack(side='right')
        send = ttk.Button(bottom, text='Upload')
        send.pack(side='right', padx=(0, 6))
        upload_btn['w'] = send

        def upload():
            if not items:
                messagebox.showinfo(APP_NAME, 'Add some files first.', parent=d)
                return
            todo = sorted([(iid,) + items[iid] for iid in tv.get_children('')], key=lambda x: x[2])  # small first
            send.configure(state='disabled')

            def work():
                client = research.Client(research.get_token())
                login = client.login()
                repo = client.ensure_repo(login)
                done = {'sent': 0, 'same': 0, 'pieces': 0}
                for i, (iid, dest, size, kind, source) in enumerate(todo):
                    self._progress(i, len(todo), dest)
                    if kind == 'folder':            # a dropped folder: every file in it, under its name
                        for dp, _dn, fns in os.walk(source):
                            for fn in fns:
                                p_ = os.path.join(dp, fn)
                                rel = os.path.relpath(p_, source).replace('\\', '/')
                                r = research.upload_item(client, repo, research.clean_path(dest + '/' + rel),
                                                         research.file_reader(p_), os.path.getsize(p_))
                                done[r] += 1
                                self.q.put(('log', '  %s %s/%s' % ('unchanged' if r == 'same' else 'sent', dest, rel)))
                        continue
                    if kind == 'entry':
                        arc, name = source
                        a = self._archive(self._abs_archive(arc))
                        reader = research.bytes_reader(a.read(a.find(name)))
                    else:
                        reader = research.file_reader(source)
                    r = research.upload_item(client, repo, dest, reader, size)
                    done[r] += 1
                    self.q.put(('log', '  %s %s' % ('unchanged' if r == 'same' else 'sent', dest)))
                # a note for Claude: what just arrived (uploads/latest.json in the research archive)
                note = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'workbench': VERSION,
                        'game': self._game_folder_name(), 'files': [t_[1] for t_ in todo],
                        'sent': done['sent'] + done['pieces'], 'unchanged': done['same']}
                try:
                    client.put(repo, 'uploads/latest.json', json.dumps(note, indent=1).encode('utf-8'),
                               'Upload finished: %d files' % len(todo))
                except Exception:
                    pass
                return repo, done

            def finished(res):
                self.status_var.set('Ready')
                if d.winfo_exists():                 # the Dev Window may have been closed during the upload
                    send.configure(state='normal')
                if isinstance(res, tuple) and res and res[0] == 'error':
                    acct.set('GitHub: %s' % res[1])
                    messagebox.showerror(APP_NAME, res[1], parent=d if d.winfo_exists() else None)
                    return
                repo, done = res
                n_sent = done['sent'] + done['pieces']
                chat = 'Upload finished: %d file%s for %s (%s).' % (
                    len(todo), '' if len(todo) == 1 else 's', self._game_folder_name(),
                    ', '.join(t_[1].split('/')[-1] for t_ in todo[:6]) + (' and %d more' % (len(todo) - 6)
                                                                         if len(todo) > 6 else ''))
                self._to_clipboard(chat)
                msg = ('Sent %d files%s to %s (%d already there).\n\nA note for Claude is copied: paste it in '
                       'the chat (Ctrl+V) and Claude knows the files are there.'
                       % (n_sent, ' (%d in pieces)' % done['pieces'] if done['pieces'] else '', repo, done['same']))
                self.log('Send to Claude: ' + msg.split('\n')[0])
                sent_dests = set(t_[1] for t_ in todo)
                for k_ in list(lists):
                    lists[k_] = [r_ for r_ in lists[k_] if r_[1] not in sent_dests]
                if d.winfo_exists():
                    acct.set('GitHub: %s (private)' % repo)
                    for iid in list(items):
                        if items[iid][0] in sent_dests:
                            items.pop(iid)
                            tv.delete(iid)
                    show_total()
                messagebox.showinfo(APP_NAME, msg, parent=d if d.winfo_exists() else None)

            def safe():
                try:
                    return work()
                except research.ResearchError as ex:
                    return ('error', str(ex))
                except Exception as ex:
                    self._write_error_log(traceback.format_exc())
                    return ('error', 'Upload failed: %s' % ex)
            self._run('Sending files to GitHub...', safe, finished, exclusive=False)
        send.configure(command=upload)
        show_game()

        def check():
            def work():
                try:
                    c = research.Client(research.get_token())
                    return 'GitHub: signed in as %s - files go to %s/%s (private)' % (
                        c.login(), c.login(), research.REPO_NAME)
                except research.ResearchError as ex:
                    return 'GitHub: %s' % ex
                except Exception as ex:
                    return 'GitHub: %s' % ex
            res = []
            t = threading.Thread(target=lambda: res.append(work()))
            t.daemon = True
            t.start()

            def poll():
                if res:
                    if d.winfo_exists():
                        acct.set(res[0])
                elif d.winfo_exists():
                    d.after(300, poll)
            poll()
        d._check = check
        check()

    def _request_picks(self, ask):
        """Files of the open game that match one of Claude's requests (from requests.json): rel paths."""
        idx = self.index
        rx = lambda k: re.compile(ask[k]) if ask.get(k) else None
        skip, with_, arcs, files = rx('skip'), rx('archives_with'), rx('archives'), rx('files')
        picks = []
        seen = set()

        def keep(rel):
            if rel not in seen and not (skip and skip.search(rel)):
                seen.add(rel)
                picks.append(rel)
        for rel, entries in idx.archives.items():
            if arcs and arcs.search(rel):
                keep(rel)
            elif with_ and any(with_.search(n) for n, _t, _s in entries):
                keep(rel)
        if files:
            for dp, dn, fns in os.walk(idx.root):
                rdir = os.path.relpath(dp, idx.root).replace('\\', '/')
                rdir = '' if rdir == '.' else rdir + '/'
                dn[:] = [x for x in dn if not (skip and skip.search(rdir + x + '/'))]
                for fn in fns:
                    rel = rdir + fn
                    if files.search(rel):
                        keep(rel)
        return picks

    WW2_WORDS = re.compile(r'(?i)(thompson|garand|m1911|m1903|type5|type_5|nambu|shingunto|k98|kar98|'
                           r'ww2|wwii|japan|jap_|_jap|imperial|usmc|1943|aurora|bayonet)')

    def _research_suggestions(self):
        """Archives worth sending for the WWII project: [(archive rel path, reason)], and a note."""
        idx = self.index
        kind = detect_game(idx.root, list(idx.archives))
        picks = {}
        def lang_ok(low):
            # voice/text packs: English only
            parts = low.split('/')
            for i, x in enumerate(parts[:-1]):
                if x in ('vo', 'loc', 'localization', 'voice') and i + 1 < len(parts):
                    nxt = parts[i + 1].split('-')[0].split('.')[0]
                    if nxt in ('de', 'es', 'fr', 'it', 'jp', 'ja', 'pl', 'ru', 'cz', 'nl', 'pt', 'kr', 'tw', 'ar'):
                        return False
            return True
        # every game: small config / text files next to the archives
        for dp, _dn, fns in os.walk(idx.root):
            for fn in fns:
                if fn.lower().endswith(('.cfg', '.ini', '.txt', '.xml', '.lua')) and len(picks) < 300:
                    p = os.path.join(dp, fn)
                    rel = os.path.relpath(p, idx.root).replace('\\', '/')
                    if os.path.getsize(p) < 2 * 1024 * 1024 and lang_ok(rel.lower()):
                        picks[rel] = 'config'
        if kind == 'bc1':
            for rel in idx.archives:
                low = rel.lower()
                if low.startswith('user/') or not lang_ok(low):
                    continue
                if '/levels/' not in '/' + low:
                    picks[rel] = 'shared data'
                elif '/sp_' in low and os.path.basename(low).startswith(('level-', 'reduced-level-')):
                    picks[rel] = 'single-player level'
            return sorted(picks.items()), 'shared data and each single-player level'
        ww2 = set()
        for rel, entries in idx.archives.items():
            for n, _t, _s in entries:
                if self.WW2_WORDS.search(n):
                    ww2.add(rel)
                    break
        for rel in ww2:
            picks[rel] = 'WWII files'
        if kind == '1943':
            for rel in idx.archives:
                low = rel.lower()
                if not low.startswith('user/') and lang_ok(low):
                    picks[rel] = 'game data'
            return sorted(picks.items()), 'all game archives (English voice only)'
        return sorted(picks.items()), 'archives with WWII files'

    # ------------------------------------------------------------ publish + update in one click (owner only)
    PUBLISH_REPO = 'BCWorkbench/bad-company-workbench'

    def _github_text(self, client, path):
        r = client.call('GET', '/repos/%s/contents/%s' % (self.PUBLISH_REPO, path))
        return base64.b64decode(r['content']).decode('utf-8')

    def publish_window(self):
        if getattr(self, '_pub_win', None) is not None and self._pub_win.winfo_exists():
            self._pub_win.lift()
            return
        d = self._pub_win = tk.Toplevel(self.root)
        d.title('Publish and Update')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        head = tk.StringVar(value='Checking GitHub...')
        ttk.Label(f, textvariable=head, wraplength=520, justify='left').pack(anchor='w')
        notes = tk.Text(f, width=72, height=14, wrap='word')
        notes.pack(fill='both', expand=True, pady=(8, 0))
        notes.configure(state='disabled')
        step = tk.StringVar()
        ttk.Label(f, textvariable=step, style='Hint.TLabel', wraplength=520, justify='left').pack(anchor='w', pady=(6, 0))
        b = ttk.Frame(f, padding=(0, 10, 0, 0))
        b.pack(fill='x')
        ttk.Button(b, text='Close', command=d.destroy).pack(side='right')
        go = ttk.Button(b, text='Publish and Update', state='disabled')
        go.pack(side='right', padx=(0, 6))
        ttk.Button(b, text='Sign In to GitHub', command=lambda: self._research_sign_in(d)).pack(side='left')
        info = {}

        def look():
            c = research.Client(research.get_token())
            m = re.search(r"VERSION = '([^']+)'", self._github_text(c, 'fbwb/app.py'))
            if not m:
                raise research.ResearchError('Could not read the version from GitHub.')
            ver = m.group(1)
            rel = c.call('GET', '/repos/%s/releases/tags/v%s' % (self.PUBLISH_REPO, ver), ok404=True)
            text = self._github_text(c, 'RELEASE_NOTES.md') if rel is None else (rel.get('body') or '')
            return ver, rel, text

        def shown(res):
            if not d.winfo_exists():
                return
            if res[0] == 'error':
                head.set('GitHub: %s' % res[1])
                return
            ver, rel, text = res[1]
            info.update(ver=ver, published=rel is not None)
            notes.configure(state='normal')
            notes.delete('1.0', 'end')
            notes.insert('1.0', text)
            notes.configure(state='disabled')
            newer = updater.is_newer(ver, VERSION)
            if rel is None:
                head.set('Version %s is on GitHub and not published yet (you are running %s).\n'
                         'Publish and Update: downloads its finished build, publishes it, then installs it here '
                         'and restarts Workbench.' % (ver, VERSION))
                go.configure(text='Publish and Update', state='normal')
            elif newer:
                head.set('Version %s is already published. You are running %s.' % (ver, VERSION))
                go.configure(text='Update Now', state='normal')
            else:
                head.set('Version %s is published and you are running it. Nothing to do.' % ver)
                go.configure(state='disabled')

        def checked():
            try:
                return ('ok', look())
            except research.ResearchError as ex:
                return ('error', str(ex))
            except Exception as ex:
                return ('error', str(ex))

        def bg(fn, then):
            res = []
            t = threading.Thread(target=lambda: res.append(fn()))
            t.daemon = True
            t.start()

            def poll():
                if res:
                    then(res[0])
                else:
                    self.root.after(300, poll)
            poll()

        def run():
            ver = info.get('ver')
            if not ver:
                return
            if not info.get('published') and not messagebox.askyesno(
                    APP_NAME, 'Publish Bad Company Workbench %s on GitHub now?\n\nEveryone using Workbench will be '
                    'offered this update.' % ver, parent=d):
                return
            go.configure(state='disabled')
            frozen = getattr(sys, 'frozen', False)
            body = notes.get('1.0', 'end').strip()          # read here: Tk only from the main thread

            def work():
                import tempfile
                c = research.Client(research.get_token())
                # 1. the finished test build of this version, if GitHub already has one (fast)
                path = None
                try:
                    self.q.put(('log', 'Looking for the finished build of %s...' % ver))
                    path = research.prebuilt_zip(c, self.PUBLISH_REPO, ver, frozen, tempfile.gettempdir(),
                                                 progress=lambda got, tot: self._progress(
                                                     got // 1024, max(tot // 1024, 1), 'Downloading the %s build' % ver))
                except research.ResearchError as ex:
                    self.q.put(('log', '  no ready build (%s); will wait for the release build' % ex))
                # 2. publish
                if not info.get('published'):
                    self.q.put(('log', 'Publishing %s on GitHub...' % ver))
                    c.call('POST', '/repos/%s/releases' % self.PUBLISH_REPO, {
                        'tag_name': 'v' + ver, 'target_commitish': 'main', 'name': 'Bad Company Workbench ' + ver,
                        'body': body})
                    self.q.put(('log', 'Published %s. GitHub attaches the downloads for everyone in about 5 '
                                       'minutes.' % ver))
                if path:
                    return ('zip', path)
                # 3. no ready build: wait for the release build
                start = time.time()
                while time.time() - start < 30 * 60:
                    rel = c.call('GET', '/repos/%s/releases/tags/v%s' % (self.PUBLISH_REPO, ver))
                    names = [a_['name'].lower() for a_ in rel.get('assets', [])]
                    want = [n for n in names if n.endswith('.zip') and (('windows' in n) == frozen)]
                    if want:
                        return ('release', ver)
                    runs = c.call('GET', '/repos/%s/actions/runs?event=release&per_page=1' % self.PUBLISH_REPO)
                    run_ = (runs.get('workflow_runs') or [{}])[0]
                    if run_.get('head_branch') in ('v' + ver, 'main') and run_.get('conclusion') == 'failure':
                        raise research.ResearchError('GitHub could not build %s. Look at the Actions page '
                                                     'on GitHub.' % ver)
                    self._progress(int(time.time() - start), 300, 'Waiting for GitHub to build %s (%d:%02d)'
                                   % (ver, (time.time() - start) // 60, (time.time() - start) % 60))
                    time.sleep(20)
                raise research.ResearchError('GitHub took more than 30 minutes to build %s. Try "Update Now" '
                                             'later.' % ver)

            def done(res):
                self.status_var.set('Ready')
                if res[0] == 'error':
                    if d.winfo_exists():
                        step.set(res[1])
                        go.configure(state='normal')
                    messagebox.showerror(APP_NAME, res[1])
                    return
                how, val = res[1]
                if d.winfo_exists():
                    d.destroy()
                if how == 'zip':
                    self.log('Installing %s...' % os.path.basename(val))
                    self.install_update_zip(val, confirm=False)
                    return
                self.log('%s is built. Downloading and installing...' % val)
                try:
                    rel = updater.latest_release(self._update_repo() or self.PUBLISH_REPO)
                except updater.UpdateError as ex:
                    messagebox.showerror(APP_NAME, str(ex))
                    return
                self._download_and_install(rel)

            def safe():
                try:
                    return ('ok', work())
                except research.ResearchError as ex:
                    return ('error', str(ex))
                except Exception as ex:
                    self._write_error_log(traceback.format_exc())
                    return ('error', 'Publishing failed: %s' % ex)
            step.set('Working... you can keep using Workbench; this window can be closed.')
            self._run('Publishing %s...' % ver, safe, done, exclusive=False)
        go.configure(command=run)
        bg(checked, shown)

    # ------------------------------------------------------------ BC2 Private Match (offline, with bots)
    def bc2_private_match_window(self):
        """Bad Company 2: an offline match on this PC with the master server emulator and a server folder."""
        if not self.index:
            messagebox.showinfo(APP_NAME, 'Open Bad Company 2 first.')
            return
        exe = self.settings.get('game_exe')
        if not exe or not os.path.isfile(exe) or os.path.basename(exe).lower() != privmatch.GAME_EXE.lower():
            found = [p for p in self._find_game_exe() if os.path.basename(p).lower() == privmatch.GAME_EXE.lower()]
            exe = found[0] if found else None
        if not exe:
            messagebox.showinfo(APP_NAME, '%s was not found in %s.' % (privmatch.GAME_EXE, self.index.root))
            return
        game_dir = os.path.dirname(exe)
        pm = self.settings.setdefault('private_match', {})
        if getattr(self, '_pm_window', None) is not None and self._pm_window.winfo_exists():
            self._pm_window.lift()
            return
        d = tk.Toplevel(self.root)
        self._pm_window = d
        d.title('Private Match - Bad Company 2')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Play an offline match on this PC, with bots.',
                  font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        ttk.Label(f, text='Uses the master server emulator (MASE by Zapeth) and a server folder you choose (for bots: '
                  'Napisal\'s or Diesel\'s bot server, or Project Phoenix on a normal one). While a match runs, the emulator\'s dinput8.dll and bfbc2.ini '
                  'replace Project Rome\'s next to the game; Workbench puts Project Rome back when you press Stop. '
                  'Bot maps by Napisal (and Diesel); Project Phoenix by sumemailadress-eng.', style='Hint.TLabel', wraplength=560, justify='left'
                  ).pack(anchor='w', pady=(2, 8))
        if privmatch.leftover(game_dir):
            box = ttk.Frame(f)
            box.pack(fill='x', pady=(0, 8))
            ttk.Label(box, text='The last match did not finish cleanly: the emulator\'s files are still next to the game.',
                      foreground='#e0a030').pack(side='left')

            def fix():
                privmatch.restore_all(game_dir, pm.get('server_dir'))
                self.log('Private Match: put the game folder\'s own dinput8.dll and bfbc2.ini back.')
                box.destroy()
            ttk.Button(box, text='Clean Up', command=fix).pack(side='right')

        grid = ttk.Frame(f)
        grid.pack(fill='x')
        grid.columnconfigure(1, weight=1)
        server_var = tk.StringVar(value=pm.get('server_dir', ''))
        mase_var = tk.StringVar(value=pm.get('mase', ''))
        prog_var = tk.StringVar(value=pm.get('program', ''))
        info_var = tk.StringVar(value='')
        state = {'server': None, 'maps': [], 'match': None}

        def pick_dir(var, title):
            p = filedialog.askdirectory(title=title, initialdir=var.get() or None, parent=d)
            if p:
                var.set(os.path.normpath(p))
                load()

        ttk.Label(grid, text='Server folder:').grid(row=0, column=0, sticky='w', pady=2)
        ttk.Entry(grid, textvariable=server_var).grid(row=0, column=1, sticky='ew', padx=4)
        ttk.Button(grid, text='Browse...', command=lambda: pick_dir(
            server_var, 'Choose the server folder (with Frost.Game.Main_Win32_Final.exe)')).grid(row=0, column=2)
        ttk.Label(grid, text='Emulator folder:').grid(row=1, column=0, sticky='w', pady=2)
        ttk.Entry(grid, textvariable=mase_var).grid(row=1, column=1, sticky='ew', padx=4)
        ttk.Button(grid, text='Browse...', command=lambda: pick_dir(
            mase_var, 'Choose the folder with mase_bc2.exe (Bc2emu, or the server folder)')).grid(row=1, column=2)
        ttk.Label(grid, text='Server program:').grid(row=2, column=0, sticky='w', pady=2)
        prog_box = ttk.Combobox(grid, textvariable=prog_var, state='readonly')
        prog_box.grid(row=2, column=1, sticky='ew', padx=4)

        def add_program():
            sv = state['server']
            if not sv:
                return
            p = filedialog.askopenfilename(title='Choose another server program (for example the R25 one)',
                                           filetypes=[('Programs', '*.exe')], parent=d)
            if not p:
                return
            ver = privmatch.server_version(p)
            name = 'Frost.Game.Main_Win32_Final_%s.exe' % (ver if ver != '?' else 'other')
            dst = os.path.join(sv['dir'], name)
            if os.path.normcase(os.path.abspath(p)) != os.path.normcase(dst):
                shutil.copy2(p, dst)            # it needs the folder's DLLs and data, so it runs from there
                self.log('Private Match: copied %s into the server folder as %s.' % (p, name))
            pm['program'] = name
            load()
        ttk.Button(grid, text='Add...', command=add_program).grid(row=2, column=2)

        mid = ttk.Frame(f)
        mid.pack(fill='both', expand=True, pady=(8, 0))
        box = self._scrolled_box(mid)
        tv = ttk.Treeview(box, columns=('mode', 'bots', 'level'), selectmode='browse', height=9)
        tv.heading('#0', text='Map')
        tv.heading('mode', text='Mode')
        tv.heading('bots', text='Bots')
        tv.heading('level', text='Level')
        tv.column('#0', width=260)
        tv.column('mode', width=90, stretch=False)
        tv.column('bots', width=50, stretch=False)
        tv.column('level', width=150, stretch=False)
        self._add_scrollbars(box, tv)
        box.pack(fill='both', expand=True)
        bots_only = tk.BooleanVar(value=pm.get('bots_only', False))
        opts = ttk.Frame(f)
        opts.pack(fill='x', pady=(6, 0))
        ttk.Checkbutton(opts, text='Only maps with bots', variable=bots_only, command=lambda: fill()).pack(side='left')
        unlock = tk.BooleanVar(value=pm.get('unlock_all', True))
        ttk.Checkbutton(opts, text='Unlock everything (M1 Garand, Vietnam, SPECACT)', variable=unlock
                        ).pack(side='left', padx=(12, 0))
        opts2 = ttk.Frame(f)
        opts2.pack(fill='x', pady=(4, 0))
        mode_var = tk.StringVar(value='')
        ttk.Label(opts2, text='Mode:').pack(side='left', padx=(0, 2))
        ttk.Combobox(opts2, textvariable=mode_var, values=privmatch.MODES, width=10, state='readonly'
                     ).pack(side='left')
        team_var = tk.StringVar(value=str(pm.get('bot_team', 2)))
        ttk.Label(opts2, text='Bot team:').pack(side='left', padx=(12, 2))
        ttk.Combobox(opts2, textvariable=team_var, values=('2', '1'), width=3, state='readonly').pack(side='left')
        ttk.Label(opts2, text='(set for each map; switch it if you still spawn with the bots)', style='Hint.TLabel'
                  ).pack(side='left', padx=(6, 0))
        # Project Phoenix: bots on both teams, for maps without their own
        tools = os.path.join(settings_dir(), 'tools')
        opts3 = ttk.Frame(f)
        opts3.pack(fill='x', pady=(4, 0))
        px_on = tk.BooleanVar(value=pm.get('phoenix', False))
        px_bots = tk.StringVar(value=str(pm.get('phoenix_bots', 15)))
        px_diff = tk.StringVar(value=phoenix.DIFFICULTY[pm.get('phoenix_difficulty', 2) - 1])
        px_note = tk.StringVar(value='')
        px_check = ttk.Checkbutton(opts3, text='Add bots to both teams (Project Phoenix)', variable=px_on,
                                   command=lambda: px_toggle())
        px_check.pack(side='left')
        ttk.Label(opts3, text='Per team:').pack(side='left', padx=(12, 2))
        ttk.Combobox(opts3, textvariable=px_bots, values=[str(n) for n in range(1, 16)], width=3, state='readonly'
                     ).pack(side='left')
        ttk.Label(opts3, text='Skill:').pack(side='left', padx=(12, 2))
        ttk.Combobox(opts3, textvariable=px_diff, values=phoenix.DIFFICULTY, width=8, state='readonly'
                     ).pack(side='left')
        ttk.Label(f, textvariable=px_note, style='Hint.TLabel', wraplength=560, justify='left').pack(anchor='w')

        def px_update(*_a):
            sel = tv.selection()
            m = ([x for x in state['maps'] if x['level'] == sel[0]] or [None])[0] if sel else None
            px_check.state(['disabled'] if m and m['bots'] else ['!disabled'])
            if m and m['bots']:
                px_note.set('This map has its own bots, so Project Phoenix stays off.')
            elif px_on.get() and mode_var.get() not in ('', 'CONQUEST'):
                px_note.set('Project Phoenix fully supports only Conquest so far; other modes are experimental.')
            elif px_on.get():
                px_note.set('Named bots on your team and the other one. The first round on a map starts slowly.')
            else:
                px_note.set('')
        mode_var.trace('w', px_update)

        def px_toggle():
            px_update()
            if not px_on.get() or phoenix.installed(tools):
                return
            if not messagebox.askyesno(
                    APP_NAME, 'Download Project Phoenix %s (about 2 MB) from its author\'s GitHub page?\n\n%s\n\n'
                    'It is a separate free program for noncommercial use. It adds bots by loading itself into the '
                    'running server, which some antivirus programs object to. Workbench only runs the version it '
                    'was made for.' % (phoenix.VERSION, phoenix.PAGE), parent=d):
                px_on.set(False)
                px_update()
                return

            def work():
                try:
                    return phoenix.install(tools, updater.download, lambda g, t: self._progress(g, t))
                except Exception as ex:
                    return ex

            def done(res):
                self.status_var.set('Ready')
                if isinstance(res, Exception):
                    px_on.set(False)
                    messagebox.showerror(APP_NAME, 'Project Phoenix could not be installed:\n%s' % res,
                                         parent=d if d.winfo_exists() else self.root)
                else:
                    self.log('Private Match: Project Phoenix %s is in %s.' % (phoenix.VERSION, res))
                if d.winfo_exists():
                    px_update()
            self._run('Downloading Project Phoenix...', work, done)

        ttk.Label(f, textvariable=info_var, style='Hint.TLabel', wraplength=560, justify='left'
                  ).pack(anchor='w', pady=(6, 0))

        def fill():
            last = (tv.selection() or [pm.get('level')])[0]      # keep the chosen map when the list is read again
            tv.delete(*tv.get_children())
            for m in state['maps']:
                if bots_only.get() and not m['bots']:
                    continue
                tv.insert('', 'end', iid=m['level'], text=m['name'],
                          values=(m['mode'], 'yes' if m['bots'] else '', m['level']))
            if last and tv.exists(last):
                tv.selection_set(last)
                tv.see(last)

        def on_select(_e=None):
            sel = tv.selection()
            if not sel:
                return
            m = [x for x in state['maps'] if x['level'] == sel[0]][0]
            mode_var.set(m['mode'])
            team_var.set(str(m['bot_team']))
            px_update()

        tv.bind('<<TreeviewSelect>>', on_select)

        def load():
            state['server'] = None
            state['maps'] = []
            msgs = []
            if server_var.get():
                try:
                    sv = privmatch.find_server(server_var.get())
                    state['server'] = sv
                    progs = sv['programs']
                    prog_box['values'] = ['%s  (%s)' % (n, privmatch.server_version(os.path.join(sv['dir'], n)))
                                          for n in progs]
                    want = pm.get('program')
                    pick = [v for v in prog_box['values'] if want and v.startswith(want + ' ')]
                    prog_var.set(pick[0] if pick else (prog_box['values'][0] if progs else ''))
                    state['maps'] = [privmatch.map_info(l, sv['ai']) for l in sv['levels']]
                    nb = sum(1 for m in state['maps'] if m['bots'])
                    msgs.append('%d maps in the server folder, %d with bots.' % (len(state['maps']), nb))
                    if not mase_var.get():
                        mp = privmatch.find_mase(sv['dir'], os.path.dirname(sv['dir']))
                        if mp:
                            mase_var.set(os.path.dirname(mp))
                except privmatch.MatchError as ex:
                    msgs.append(str(ex))
            if mase_var.get():
                if not privmatch.find_mase(mase_var.get()):
                    msgs.append('No mase_bc2.exe in the emulator folder.')
            else:
                msgs.append('Choose the emulator folder (Bc2emu from MASE V09, or a server folder that has '
                            '.MasterServerEmu inside).')
            if (mase_var.get() or server_var.get()) and not privmatch.find_zapeth_hook(
                    mase_var.get(), os.path.dirname(privmatch.find_mase(mase_var.get()) or mase_var.get() or '.'),
                    server_var.get()):
                msgs.append('The emulator\'s dinput8.dll (about 37 KB) was not found in either folder.')
            info_var.set(' '.join(msgs))
            fill()

        status_var = tk.StringVar(value='')
        bottom = ttk.Frame(f, padding=(0, 10, 0, 0))
        bottom.pack(fill='x')
        ttk.Label(bottom, textvariable=status_var).pack(side='left')

        def start():
            sv = state['server']
            mase = privmatch.find_mase(mase_var.get()) if mase_var.get() else None
            sel = tv.selection()
            if not sv or not mase or not sel:
                messagebox.showinfo(APP_NAME, 'Choose the server folder, the emulator folder and a map first.',
                                    parent=d)
                return
            hook = privmatch.find_zapeth_hook(mase_var.get(), os.path.dirname(os.path.dirname(mase)), sv['dir'])
            if not hook:
                messagebox.showinfo(APP_NAME, 'The emulator\'s dinput8.dll (about 37 KB, from MASE) was not found '
                                    'in the emulator or server folder.', parent=d)
                return
            m = [x for x in state['maps'] if x['level'] == sel[0]][0]
            program = prog_var.get().split('  (')[0] or privmatch.SERVER_EXE
            pm.update({'server_dir': sv['dir'], 'mase': mase_var.get(), 'program': program, 'level': m['level'],
                       'bots_only': bots_only.get(), 'unlock_all': unlock.get(), 'bot_team': int(team_var.get()),
                       'phoenix': px_on.get(), 'phoenix_bots': int(px_bots.get()),
                       'phoenix_difficulty': phoenix.DIFFICULTY.index(px_diff.get()) + 1})
            self._save_settings()
            use_px = px_on.get() and not m['bots']
            if use_px and not phoenix.installed(tools):
                px_toggle()                     # offers the download; press Start again when it is there
                return
            match = privmatch.Match(exe, sv, program, mase, hook, m['level'], mode_var.get() or m['mode'],
                                    m['bots'], bot_team=int(team_var.get()), unlock_all=unlock.get(),
                                    log=lambda t: self.q.put(('log', t)),
                                    phoenix={'dir': phoenix.folder(tools), 'bots': int(px_bots.get()),
                                             'difficulty': phoenix.DIFFICULTY.index(px_diff.get()) + 1}
                                    if use_px else None)
            try:
                match.start()
            except Exception as ex:
                try:
                    match.stop()
                except Exception:
                    pass
                messagebox.showerror(APP_NAME, 'The match could not start:\n%s' % ex, parent=d)
                return
            state['match'] = match
            btn_start.state(['disabled'])
            btn_stop.state(['!disabled'])
            status_var.set('Running: %s (%s)%s' % (m['name'], mode_var.get() or m['mode'],
                                                  ', bots' if m['bots'] else ''))
            watch()

        def watch():
            mt = state['match']
            if not mt or not d.winfo_exists():
                return
            if not mt.alive():
                stop()
                return
            moved = mt.guard.moved if mt.guard else 0
            if mt.phoenix:
                status_var.set(status_var.get().split(' - ')[0] + ' - ' + mt.phoenix_state)
            elif moved:
                status_var.set(status_var.get().split(' - ')[0] + ' - moved %d off the bot team' % moved)
            d.after(3000, watch)

        def stop():
            mt = state['match']
            if mt:
                try:
                    mt.stop()
                except Exception as ex:
                    self.log('Private Match: stopping: %s' % ex)
            state['match'] = None
            if d.winfo_exists():
                btn_start.state(['!disabled'])
                btn_stop.state(['disabled'])
                status_var.set('Stopped. The game folder is back as it was.')

        ttk.Button(bottom, text='File Library...', command=lambda: self._get_server_files(d, got_pack)
                   ).pack(side='right', padx=(6, 0))

        def got_pack(entry, folder):
            if d.winfo_exists():
                (mase_var if entry.get('kind') == 'emulator' else server_var).set(folder)
                load()

        btn_stop = ttk.Button(bottom, text='Stop', command=stop)
        btn_stop.pack(side='right')
        btn_stop.state(['disabled'])
        btn_start = ttk.Button(bottom, text='Start Match', command=start)
        btn_start.pack(side='right', padx=(0, 6))

        def close():
            if state['match']:
                if not messagebox.askyesno(APP_NAME, 'Stop the match (server, emulator and game) and close?', parent=d):
                    return
                stop()
            self._pm_window = None
            d.destroy()
        d.protocol('WM_DELETE_WINDOW', close)
        d.geometry('760x750')
        px_update()
        load()

    def _get_server_files(self, parent, got):
        """File library: the authors' own pages for everyone, and full copies from the user's own private research
        archive (packs/index.json) for whoever has one. Workbench itself holds none of these files."""
        w = tk.Toplevel(parent)
        w.title('File Library - Private Match')
        w.transient(parent)
        fr = ttk.Frame(w, padding=12)
        fr.pack(fill='both', expand=True)
        box = self._scrolled_box(fr)
        tv = ttk.Treeview(box, columns=('from', 'size'), selectmode='browse', height=11)
        tv.heading('#0', text='File')
        tv.heading('from', text='From')
        tv.heading('size', text='Size')
        tv.column('#0', width=330)
        tv.column('from', width=150, stretch=False)
        tv.column('size', width=80, stretch=False)
        self._add_scrollbars(box, tv)
        box.pack(fill='both', expand=True)
        note = tk.StringVar(value='Looking in your research archive...')
        about = tk.StringVar(value='Select a file to see what it is.')
        w.keep = (note, about)          # Tk blanks a label once its variable is gone
        ttk.Label(fr, textvariable=about, wraplength=570, justify='left').pack(anchor='w', pady=(8, 0))
        ttk.Label(fr, textvariable=note, style='Hint.TLabel', wraplength=570, justify='left').pack(anchor='w', pady=(6, 0))
        btn = ttk.Button(fr, text='Download...', command=lambda: go())
        btn.pack(anchor='e', pady=(8, 0))
        btn.state(['disabled'])
        rows = {}
        for x in privmatch.LINKS:
            rows[tv.insert('', 'end', text=x['name'], values=("Author's page", ''))] = x

        def on_select(_e=None):
            x = rows.get((tv.selection() or [None])[0])
            if x:
                about.set('%s\n%s' % (x.get('summary', ''), x.get('url') or ('By ' + x['credits'] if x.get('credits')
                                                                           else '')))
                btn.configure(text='Open Page' if x.get('url') else 'Download...')
                btn.state(['!disabled'])
        tv.bind('<<TreeviewSelect>>', on_select)
        tv.bind('<Double-1>', lambda e: go() if tv.identify_row(e.y) else None)

        def look():
            try:
                c = research.Client(research.get_token())
                owner = c.login()
                return owner, research.packs_index(c, owner)
            except Exception as ex:
                return ex

        def show(res):
            self.status_var.set('Ready')
            if not w.winfo_exists():
                return
            if isinstance(res, Exception) or not res[1]:
                note.set("The pages above belong to the files' authors; Workbench has not checked what is on them."
                         + (' (No research archive: %s)' % res if isinstance(res, Exception) else ''))
                return
            state['owner'] = res[0]
            for i, e in enumerate(res[1]):
                rows[tv.insert('', i, text=e['name'], values=('Your archive', human_size(e.get('size', 0))))] = e
            note.set('"Your archive" is your private copy on GitHub; every download is checked against its checksum. '
                     "The other pages belong to the files' authors; Workbench has not checked what is on them.")
        state = {'owner': None}

        def go():
            x = rows.get((tv.selection() or [None])[0])
            if not x:
                return
            if x.get('url'):
                webbrowser.open(x['url'])
                return
            name = os.path.basename(x['folder'])
            base = filedialog.askdirectory(title='Where should "%s" go?' % name, parent=w)
            if not base:
                return
            dest = os.path.join(os.path.normpath(base), name)
            if os.path.exists(dest):
                messagebox.showinfo(APP_NAME, '%s is already there. Nothing was changed.' % dest, parent=w)
                return

            def job():
                zp, tmp = dest + '.download', dest + '.new'
                try:
                    c = research.Client(research.get_token())
                    research.fetch_pack(c, state['owner'], x, zp, lambda i, n: self._progress(i, n))
                    if x.get('kind') == 'file':          # an original download, kept as it is
                        os.rename(zp, dest)
                    else:
                        shutil.rmtree(tmp, ignore_errors=True)
                        phoenix.unpack(zp, tmp)
                        os.rename(tmp, dest)
                    return dest
                except Exception as ex:
                    return ex
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                    if os.path.isfile(zp):
                        os.remove(zp)

            def done(out):
                self.status_var.set('Ready')
                if isinstance(out, Exception):
                    messagebox.showerror(APP_NAME, 'The download did not finish:\n%s' % out, parent=self.root)
                    return
                self.log('File Library: %s is in %s.' % (x['name'], out))
                if x.get('kind') in ('server', 'emulator'):
                    got(x, out)
            self._run('Downloading %s...' % x['name'], job, done)
        self._run('Looking in the research archive...', look, show)

    def private_match_window(self):
        """Battlefield 1943 recomp: its own multiplayer (private match) settings, read from its user folder."""
        if not self.index:
            return
        root = self.index.root
        base = os.path.join(root, 'user')
        d = tk.Toplevel(self.root)
        d.title('Battlefield 1943 - Private Match')
        d.transient(self.root)
        f = ttk.Frame(d, padding=12)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text="The 1943 recomp's own multiplayer: private matches with bots. These are its saved "
                          "settings (read only).", wraplength=460, justify='left').pack(anchor='w')
        g = ttk.Frame(f, padding=(0, 10))
        g.pack(fill='x')

        def read(*parts):
            p = os.path.join(base, *parts)
            try:
                with open(p) as fh:
                    return fh.read().strip()
            except (IOError, OSError):
                return None
        last = {}
        for line in (read('reports', 'last_match.txt') or '').splitlines():
            if '=' in line:
                k, v = line.split('=', 1)
                last[k.strip()] = v.strip()
        rows = [('Map:', read('private_match', 'user', 'current_map.txt') or '-'),
                ('Bots:', read('private_match', 'user', 'bots.txt') or '-'),
                ('Last match:', last.get('server', '-')),
                ('Last map:', last.get('map', '-')),
                ('Players:', '%s of %s' % (last.get('players', '?'), last.get('max', '?')) if last else '-'),
                ('Recomp version:', read('cache', 'shaders-version.txt') or '-'),
                ('Bot data:', (read('..', 'data', 'bots', 'version.txt') or '-').replace('\n', ', '))]
        for i, (k, v) in enumerate(rows):
            ttk.Label(g, text=k).grid(row=i, column=0, sticky='w', padx=(0, 10), pady=1)
            ttk.Label(g, text=v).grid(row=i, column=1, sticky='w', pady=1)
        if not os.path.isdir(base):
            ttk.Label(f, text='No "user" folder found next to the game files yet (start a private match once).',
                      style='Hint.TLabel').pack(anchor='w')
        b = ttk.Frame(f, padding=(0, 6, 0, 0))
        b.pack(fill='x')
        ttk.Button(b, text='Open Settings Folder', command=lambda: self._open_path(base if os.path.isdir(base) else root)
                   ).pack(side='left')
        ttk.Button(b, text='Close', command=d.destroy).pack(side='right')

    def _research_sign_in(self, parent):
        try:
            research.sign_in()
            messagebox.showinfo(APP_NAME, 'A window opened to sign in to GitHub in your browser. When it says you '
                                'are logged in, close it and reopen this window.', parent=parent)
        except research.ResearchError as ex:
            messagebox.showinfo(APP_NAME, str(ex), parent=parent)

    def import_dialog(self):
        if not self.mods:
            messagebox.showinfo(APP_NAME, 'Open the game folder first.')
            return
        guess = self.settings.get('modloader_dir')
        if not guess:
            for cand in (os.path.join(self.index.root, 'BFBC2ModLoader', 'Mods'),
                         os.path.join(os.path.dirname(self.index.root), 'BFBC2ModLoader', 'Mods')):
                if os.path.isdir(cand):
                    guess = cand
                    break
        folder = filedialog.askdirectory(title='Choose the BFBC2 Mod Loader "Mods" folder', initialdir=guess or None)
        if not folder:
            return
        self.settings['modloader_dir'] = folder
        self.log('Looking for mods in %s' % folder)
        try:
            found = mods.find_mods(folder)
        except Exception as ex:
            self.log('Could not read that folder: %s' % ex)
            self._write_error_log(traceback.format_exc())
            return
        for f in found:
            self.log('  found %s' % os.path.basename(f))
        if not found:
            try:
                listing = sorted(os.listdir(folder))
            except OSError:
                listing = []
            self.log('  no mods found. That folder contains: %s' % (', '.join(listing[:30]) or '(nothing)'))
            messagebox.showinfo(APP_NAME, 'No mods found in that folder.\n\nChoose the folder that holds one folder '
                                '(or .zip) per mod, each with a ModInfo.ini somewhere inside. What the folder '
                                'contains is listed in the Event Log.')
            return
        try:
            ImportDialog(self, found)
        except Exception as ex:
            self.log('Import window failed: %s' % ex)
            self._write_error_log(traceback.format_exc())

    def install_many(self, paths):
        def work():
            done = []
            for n, path in enumerate(paths):
                self.q.put(('log', 'Installing %s...' % os.path.basename(path)))
                rels, missing = self.mods.install(path, progress=lambda i, t, r: self._progress(i, t, '%s: %s' % (n + 1, r)))
                for r in rels:
                    self.archive_cache.pop(self.index.full_path(r), None)
                done.append((self.mods.installed[-1]['name'], len(rels), missing))
            return done

        def finished(done):
            self.status_var.set('Ready')
            for name, n, missing in done:
                self.log('Installed "%s": %d archives changed.' % (name, n))
                for m in missing:
                    self.log('  not found in this game, skipped: %s' % m)
            self._fill_mods()
            self.left_tabs.select(self._mods_tab)
            self.log('Import finished. Remove or untick these mods in the BFBC2 Mod Loader so they are not applied twice.')
            self.root.after(200, self.rescan)
        self._run('Installing mods...', work, finished)

    def create_mod_dialog(self):
        if not self.index:
            messagebox.showinfo(APP_NAME, 'Open the game folder first, so files can be matched to the game.')
            return
        CreateModDialog(self)

    def show_archive(self):
        arc = getattr(self, '_sel_archive', None)
        if arc:
            open_in_explorer(self._abs_archive(arc))


class DbxEditor(object):
    """Edit the values of a binary dbx as XML text, then save the change as a mod (one copy per archive)."""

    def __init__(self, app, arc, name, doc):
        self.app, self.arc, self.name, self.doc = app, arc, name, doc
        self.original = doc.xml()
        w = self.win = tk.Toplevel(app.root)
        w.title('Edit %s' % name.split('/')[-1])
        w.geometry('1000x720')
        top = ttk.Frame(w, padding=(8, 8, 8, 4))
        top.pack(fill='x')
        ttk.Label(top, text=name).pack(anchor='w')
        ttk.Label(top, text='Change values only: the text between tags, or attribute values such as ref="...". '
                  'Write decimals with a point (1.0), whole numbers without (1). To add an item to a list, copy an '
                  '<item ... /> line, paste it on its own line next to it and change its value.', style='Hint.TLabel', wraplength=960, justify='left').pack(anchor='w', pady=(2, 0))
        # bottom bar first, so it is never pushed off the window (Windows display scaling makes things bigger)
        self.status = tk.StringVar(value='No changes.')
        bar = ttk.Frame(w, padding=8)
        bar.pack(side='bottom', fill='x')
        ttk.Label(bar, textvariable=self.status, style='Hint.TLabel').pack(side='left')
        ttk.Button(bar, text='Save as Mod...', command=self.save_as_mod).pack(side='right')
        ttk.Button(bar, text='Save dbx File...', command=self.save_file).pack(side='right', padx=(0, 6))
        ttk.Button(bar, text='Check Changes', command=self.check).pack(side='right', padx=(0, 6))
        ttk.Button(bar, text='Undo All', command=self.undo_all).pack(side='right', padx=(0, 6))

        cf = ttk.LabelFrame(w, text='Changes in this file (double-click to jump to one)', padding=(6, 4))
        cf.pack(side='bottom', fill='x', padx=8)
        cbox = app._scrolled_box(cf)
        cbox.pack(fill='x')
        self.changes = tk.Listbox(cbox, height=5, font=('Consolas', 9), activestyle='none')
        app._add_scrollbars(cbox, self.changes)
        self.changes.bind('<Double-1>', self._jump_to_change)
        self._change_lines = []

        fr = ttk.LabelFrame(w, text='Find and replace', padding=(8, 4))
        fr.pack(fill='x', padx=8, pady=(0, 6))
        fr.columnconfigure(1, weight=1)
        ttk.Label(fr, text='Find').grid(row=0, column=0, sticky='w', padx=(0, 8))
        self.find_var = tk.StringVar()
        fe = ttk.Entry(fr, textvariable=self.find_var)
        fe.grid(row=0, column=1, sticky='we', pady=2)
        app._add_edit_menu(fe)
        self.count_var = tk.StringVar(value='')
        ttk.Label(fr, textvariable=self.count_var, width=14, style='Hint.TLabel').grid(row=0, column=2, padx=6)
        ttk.Button(fr, text=u'\u25c0 Previous', command=lambda: self.find(back=True)).grid(row=0, column=3, padx=(0, 4))
        ttk.Button(fr, text=u'Next \u25b6', command=self.find).grid(row=0, column=4)
        self.case_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(fr, text='Match case', variable=self.case_var,
                        command=self._highlight_all).grid(row=0, column=5, padx=(10, 0))
        ttk.Label(fr, text='Replace with').grid(row=1, column=0, sticky='w', padx=(0, 8))
        self.repl_var = tk.StringVar()
        re_ = ttk.Entry(fr, textvariable=self.repl_var)
        re_.grid(row=1, column=1, sticky='we', pady=2)
        app._add_edit_menu(re_)
        ttk.Button(fr, text='Replace', command=self.replace_one).grid(row=1, column=3, sticky='we', padx=(0, 4))
        ttk.Button(fr, text='Replace All', command=self.replace_all).grid(row=1, column=4, sticky='we')
        ttk.Label(fr, text='Enter = next match (or replace, in the Replace box). Ctrl+F / Ctrl+H jump here.',
                  style='Hint.TLabel').grid(row=2, column=0, columnspan=6, sticky='w')
        fe.bind('<Return>', lambda e: self.find())
        fe.bind('<Shift-Return>', lambda e: self.find(back=True))
        re_.bind('<Return>', lambda e: self.replace_one())
        self.find_var.trace('w', lambda *a: self.win.after(150, self._highlight_all))
        w.bind('<Control-f>', lambda e: (fe.focus_set(), fe.select_range(0, 'end'), 'break')[-1])
        w.bind('<Control-h>', lambda e: (re_.focus_set(), re_.select_range(0, 'end'), 'break')[-1])
        body = ttk.Frame(w, padding=(8, 0, 8, 0))
        body.pack(fill='both', expand=True)
        ys = ttk.Scrollbar(body, orient='vertical')
        xs = ttk.Scrollbar(body, orient='horizontal')
        self.text = tk.Text(body, wrap='none', undo=True, font=('Consolas', 10),
                            yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.configure(command=self.text.yview)
        xs.configure(command=self.text.xview)
        ys.pack(side='right', fill='y')
        xs.pack(side='bottom', fill='x')
        self.text.pack(fill='both', expand=True)
        self.text.insert('1.0', self.original)
        self.text.edit_reset()
        self.win.after(10, self._mark_changes)
        self.text.tag_configure('found', background='#806a1a' if getattr(app, 'dark', False) else '#ffe27a')
        self.text.tag_configure('changed', background='#2f4d2f' if getattr(app, 'dark', False) else '#d9f2d0')
        self.text.tag_configure('match', background='#4a4020' if getattr(app, 'dark', False) else '#fff3b8')
        self.text.tag_raise('match')
        self.text.tag_raise('found')
        self.text.bind('<<Modified>>', self._on_modified)
        app._add_edit_menu(self.text)
        app._wheel(self.text)
        w.protocol('WM_DELETE_WINDOW', self.close)

    # ------------------------------------------------------------------ helpers
    def _on_modified(self, _evt=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        self.app.root.after(300, self._mark_changes)

    def _mark_changes(self):
        try:
            cur = self.text.get('1.0', 'end-1c').splitlines()
        except tk.TclError:
            return
        old = self.original.splitlines()
        self.text.tag_remove('changed', '1.0', 'end')
        self.changes.delete(0, 'end')
        self._change_lines = []
        n = 0
        if len(cur) == len(old):
            for i, line in enumerate(cur):
                if line != old[i]:
                    self.text.tag_add('changed', '%d.0' % (i + 1), '%d.end' % (i + 1))
                    self._change_lines.append(i + 1)
                    self.changes.insert('end', self._describe(i + 1, old[i], line))
                    n += 1
        else:
            for tag, i1, i2, j1, j2 in dbxedit.line_ops(old, cur):
                if tag == 'equal':
                    continue
                k = min(i2 - i1, j2 - j1) if tag == 'replace' else 0
                for t in range(k):
                    self.text.tag_add('changed', '%d.0' % (j1 + t + 1), '%d.end' % (j1 + t + 1))
                    self._change_lines.append(j1 + t + 1)
                    self.changes.insert('end', self._describe(j1 + t + 1, old[i1 + t], cur[j1 + t]))
                    n += 1
                for t in range(j1 + k, j2):
                    self.text.tag_add('changed', '%d.0' % (t + 1), '%d.end' % (t + 1))
                    self._change_lines.append(t + 1)
                    self.changes.insert('end', 'line %-5d added     %s' % (t + 1, cur[t].strip()))
                    n += 1
                for t in range(i1 + k, i2):
                    self._change_lines.append(max(j1, 1))
                    self.changes.insert('end', 'line %-5d removed   %s' % (t + 1, old[t].strip()))
                    n += 1
        if not n:
            self.changes.insert('end', 'No changes yet.')
        self.status.set('%d change%s.' % (n, '' if n == 1 else 's') if n else 'No changes.')

    @staticmethod
    def _describe(lineno, old, new):
        """'line 22  Meshes1p item: ...kobra_mesh/f11b...  ->  ...acog_4x_mesh/6236...'"""
        po, pn = dbxedit._split_line(old.strip()), dbxedit._split_line(new.strip())
        label = ''
        if po:
            label = dict(po[1]).get('name') or po[0]
        def short(v):
            return v if len(v) <= 48 else '...' + v[-45:]
        if po and pn and po[0] == pn[0]:
            diffs = ['%s: %s -> %s' % (k, short(a), short(b)) for (k, a), (_k, b) in zip(po[1], pn[1]) if a != b]
            if po[2] != pn[2]:
                diffs.append('%s -> %s' % (short(po[2] or ''), short(pn[2] or '')))
            if diffs:
                return 'line %-5d %s   %s' % (lineno, label, '; '.join(diffs))
        return 'line %-5d %s   %s  ->  %s' % (lineno, label, short(old.strip()), short(new.strip()))

    def _jump_to_change(self, _evt=None):
        sel = self.changes.curselection()
        if not sel or sel[0] >= len(self._change_lines):
            return
        ln = self._change_lines[sel[0]]
        self.text.see('%d.0' % ln)
        self.text.mark_set('insert', '%d.0' % ln)
        self.text.tag_remove('found', '1.0', 'end')
        self.text.tag_add('found', '%d.0' % ln, '%d.end' % ln)
        self.text.focus_set()

    def _matches(self):
        t = self.find_var.get()
        if not t:
            return []
        nocase = not self.case_var.get()
        out, idx = [], '1.0'
        while True:
            idx = self.text.search(t, idx, 'end', nocase=nocase)
            if not idx:
                return out
            end = '%s+%dc' % (idx, len(t))
            out.append((idx, end))
            idx = end

    def _highlight_all(self):
        try:
            self.text.tag_remove('match', '1.0', 'end')
        except tk.TclError:
            return
        hits = self._matches()
        for a, b in hits:
            self.text.tag_add('match', a, b)
        if not self.find_var.get():
            self.count_var.set('')
        else:
            self.count_var.set('No matches' if not hits else '%d match%s' % (len(hits), '' if len(hits) == 1 else 'es'))

    def find(self, back=False):
        """Moves to the next (or previous) match and highlights it. Returns its start, or None."""
        t = self.find_var.get()
        if not t:
            return None
        nocase = not self.case_var.get()
        on_match = bool(self.text.tag_ranges('found'))
        self._highlight_all()
        self.text.tag_remove('found', '1.0', 'end')
        if back:
            start = self.text.index('insert-%dc' % (len(t) + 1)) if on_match else 'insert'
            idx = self.text.search(t, start, '1.0', nocase=nocase, backwards=True) or \
                self.text.search(t, 'end', '1.0', nocase=nocase, backwards=True)
        else:
            idx = self.text.search(t, 'insert', 'end', nocase=nocase) or self.text.search(t, '1.0', 'end', nocase=nocase)
        if not idx:
            return None
        end = '%s+%dc' % (idx, len(t))
        self.text.tag_add('found', idx, end)
        self.text.mark_set('insert', end)
        self.text.see(idx)
        hits = self._matches()
        pos = [h[0] for h in hits].index(self.text.index(idx)) + 1 if self.text.index(idx) in [h[0] for h in hits] else 0
        if pos:
            self.count_var.set('%d of %d' % (pos, len(hits)))
        return idx

    def _check_repl(self):
        r = self.repl_var.get()
        if '\n' in r or '"' in r and '"' not in self.find_var.get():
            messagebox.showerror(APP_NAME, 'The replacement cannot contain a line break, or a " unless the '
                                 'text you are finding has one too.', parent=self.win)
            return None
        return r

    def replace_one(self):
        """Replaces the highlighted match (or finds the next one first), then moves to the next."""
        t, r = self.find_var.get(), self._check_repl()
        if not t or r is None:
            return
        rng = self.text.tag_ranges('found')
        if not rng:
            if not self.find():
                self.status.set('"%s" not found.' % t)
            return
        self.text.edit_separator()
        self.text.delete(rng[0], rng[1])
        self.text.insert(rng[0], r)
        self.text.mark_set('insert', '%s+%dc' % (rng[0], len(r)))
        self.text.edit_separator()
        self._mark_changes()
        self.app.log('Edit %s: line %s replaced "%s" with "%s" (not saved yet)'
                     % (self.name.split('/')[-1], str(rng[0]).split('.')[0], t, r))
        self.text.tag_remove('found', '1.0', 'end')
        if not self.find():
            self._highlight_all()

    def replace_all(self):
        t, r = self.find_var.get(), self._check_repl()
        if not t or r is None:
            return
        nocase = not self.case_var.get()
        self.text.tag_remove('found', '1.0', 'end')
        self.text.edit_separator()
        n, idx = 0, '1.0'
        while True:
            idx = self.text.search(t, idx, 'end', nocase=nocase)
            if not idx:
                break
            self.text.delete(idx, '%s+%dc' % (idx, len(t)))
            self.text.insert(idx, r)
            idx = '%s+%dc' % (idx, len(r))
            n += 1
        self.text.edit_separator()
        self._mark_changes()
        self._highlight_all()
        self.count_var.set('Replaced %d' % n if n else 'No matches')
        if n:
            self.app.log('Edit %s: replaced %d x "%s" with "%s" (not saved yet)' % (self.name.split('/')[-1], n, t, r))
        if not n:
            self.status.set('"%s" not found.' % t)

    def undo_all(self):
        if messagebox.askyesno(APP_NAME, 'Throw away all changes in this window?', parent=self.win):
            self.text.delete('1.0', 'end')
            self.text.insert('1.0', self.original)
            self._mark_changes()

    def close(self):
        if self.text.get('1.0', 'end-1c') != self.original and not messagebox.askyesno(
                APP_NAME, 'Close without saving your changes?', parent=self.win):
            return
        self.win.destroy()

    def _has_changes(self):
        return self.text.get('1.0', 'end-1c').splitlines() != self.original.splitlines()

    def check(self):
        try:
            if not self._has_changes():
                messagebox.showinfo(APP_NAME, 'No changes yet.', parent=self.win)
                return
            doc = dbxedit.Doc(self.doc.to_bytes())
            notes = doc.apply_xml(self.text.get('1.0', 'end-1c'))
            doc2 = dbxedit.Doc(doc.to_bytes())              # the result must read back the same
            if doc2.xml() != doc.xml():
                raise dbxedit.DbxEditError('The edited file did not read back the same. Nothing was saved.')
        except dbxedit.DbxEditError as ex:
            messagebox.showerror(APP_NAME, str(ex), parent=self.win)
            return
        messagebox.showinfo(APP_NAME, 'These changes are valid:\n\n' + '\n'.join(notes[:30]) +
                            ('\n...' if len(notes) > 30 else ''), parent=self.win)

    # ------------------------------------------------------------------ save
    def _edited_bytes(self):
        doc = dbxedit.Doc(self.doc.to_bytes())
        doc.apply_xml(self.text.get('1.0', 'end-1c'))
        data = doc.to_bytes()
        if dbxedit.Doc(data).xml() != doc.xml():
            raise dbxedit.DbxEditError('The edited file did not read back the same. Nothing was saved.')
        return data

    def save_file(self):
        """Writes the edited binary .dbx to a file of your choice (for sharing, or the Toolkit / Mod Loader)."""
        try:
            if not self._has_changes():
                messagebox.showinfo(APP_NAME, 'No changes to save.', parent=self.win)
                return
            data = self._edited_bytes()
        except dbxedit.DbxEditError as ex:
            messagebox.showerror(APP_NAME, str(ex), parent=self.win)
            return
        app = self.app
        path = filedialog.asksaveasfilename(parent=self.win, title='Save edited dbx',
                                            initialfile=self.name.split('/')[-1], defaultextension='.dbx',
                                            filetypes=[('Binary dbx', '*.dbx')],
                                            initialdir=app.settings.get('dbx_save_dir') or None)
        if not path:
            return
        app.settings['dbx_save_dir'] = os.path.dirname(path)
        app._save_settings()
        fh = open(path, 'wb')
        fh.write(data)
        fh.close()
        app.log('Saved edited %s to %s (the game itself is unchanged; use Save as Mod to put it in the game)'
                % (self.name.split('/')[-1], path))
        for i in range(self.changes.size()):
            app.log('  ' + self.changes.get(i))
        self.status.set('Saved to %s' % path)

    def save_as_mod(self):
        if not self._has_changes():
            messagebox.showinfo(APP_NAME, 'No changes to save.', parent=self.win)
            return
        try:
            self._edited_bytes()            # validates the edit before asking anything
        except dbxedit.DbxEditError as ex:
            messagebox.showerror(APP_NAME, str(ex), parent=self.win)
            return
        app = self.app
        copies = [c for c in app.index.copies_of(self.name) if c[2] != '*deleted*']
        base = self.name.split('/')[-1].rsplit('.', 1)[0]
        info = app._ask_mod_info(self.win, 'Save changes as a mod', base + ' edit', len(copies))
        if not info:
            return
        mod_name, version, author, summary, every, path = info
        targets = [c[0] for c in copies] if every else [self.arc]
        orig_lines = dbxedit._body_lines(self.original)
        edited_body = dbxedit._body_lines(self.text.get('1.0', 'end-1c'))
        change_list = [self.changes.get(i) for i in range(self.changes.size())]
        win = self.win

        def work():
            files, skipped = [], []
            for rel in targets:
                a = app._archive(app._abs_archive(rel))
                doc = dbxedit.Doc(a.read(a.find(self.name)))
                lines = dbxedit.patch_lines(orig_lines, edited_body, dbxedit._body_lines(doc.xml()))
                if lines is None:
                    skipped.append(rel)
                    continue
                doc.apply_xml('\n'.join(lines))
                data = doc.to_bytes()
                if dbxedit._body_lines(dbxedit.Doc(data).xml()) != lines:
                    raise dbxedit.DbxEditError('%s did not read back the same after editing.' % rel)
                files.append((rel, data))
            if not files:
                raise dbxedit.DbxEditError('None of the copies matched the lines you edited.')
            z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED)
            try:
                z.writestr('ModInfo.ini', mods.modinfo_text(mod_name, author, version, summary))
                for rel, data in files:
                    z.writestr(rel[:-len('.fbrb')] + ' FbRB/' + self.name, data)
            finally:
                z.close()
            return files, skipped

        def done(res):
            files, skipped = res
            app.status_var.set('Ready')
            app.log('Saved "%s" (%d cop%s of %s) to %s' % (mod_name, len(files), 'y' if len(files) == 1 else 'ies',
                                                           self.name, path))
            for line in change_list:
                app.log('  ' + line)
            for rel, _d in files:
                app.log('  in %s' % rel)
            for rel in skipped:
                app.log('  skipped %s: that copy is different from the one you edited' % rel)
            self.original = self.text.get('1.0', 'end-1c')
            try:
                win.destroy()
            except tk.TclError:
                pass
            if messagebox.askyesno(APP_NAME, 'Saved %s.\n\nInstall it now?%s' % (
                    os.path.basename(path), ('\n\n%d cop%s skipped (different content); see the Event Log.'
                                             % (len(skipped), 'y was' if len(skipped) == 1 else 'ies were'))
                    if skipped else '')):
                app._install_package(path)

        def failed_wrap():
            try:
                return ('ok', work())
            except dbxedit.DbxEditError as ex:
                return ('err', str(ex))
        app._run('Saving mod...', failed_wrap,
                 lambda r: done(r[1]) if r[0] == 'ok' else messagebox.showerror(APP_NAME, r[1], parent=win))


class ImportDialog(object):
    """Lists the mods in a BFBC2 Mod Loader folder; tick the ones to install with Bad Company Workbench."""

    def __init__(self, app, paths):
        self.app = app
        w = self.win = tk.Toplevel(app.root)
        w.title('Import from Mod Loader')
        w.geometry('900x480')
        w.transient(app.root)
        frm = ttk.Frame(w, padding=10)
        frm.pack(fill='both', expand=True)
        ttk.Label(frm, text='Select the mods to install with Bad Company Workbench (Ctrl+click or Shift+click for several). '
                  'Mods marked "cannot import" stay with the Mod Loader.', wraplength=860).pack(fill='x')
        self.tv = ttk.Treeview(frm, columns=('kind', 'archives', 'note'), selectmode='extended')
        self.tv.heading('#0', text='Mod')
        for c, t, wd in (('kind', 'Type', 70), ('archives', 'Archives', 70), ('note', 'Notes', 420)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=wd, stretch=(c == 'note'))
        self.tv.column('#0', width=260)
        self.tv.tag_configure('bad', foreground='#999')
        self.tv.pack(fill='both', expand=True, pady=6)
        installed = set(m['name'].lower() for m in app.mods.installed)
        self.ok = {}
        for path in paths:
            label = os.path.basename(path)
            try:
                pkg = mods.Package(path)
                plan, missing = app.mods.plan(pkg)
                notes = []
                if pkg.name.lower() in installed:
                    notes.append('already installed in Bad Company Workbench')
                if missing:
                    notes.append('%d file(s) not found in this game' % len(missing))
                if pkg.skipped:
                    notes.append('%d file(s) skipped: %s' % (len(pkg.skipped), pkg.skipped[0][1]))
                if app.mods.redirected:
                    notes.append('%d file(s) applied to every copy' % len(app.mods.redirected))
                    for r in app.mods.redirected:
                        app.log('    %s: %s' % (pkg.name, r))
                if not plan:
                    for m in missing[:8]:
                        app.log('    not matched: %s' % m)
                    if len(missing) > 8:
                        app.log('    ... and %d more' % (len(missing) - 8))
                    raise mods.ModError('nothing in it matches this game')
                iid = self.tv.insert('', 'end', text=pkg.name, values=(pkg.info.get('type', 'mod') or 'mod',
                                                                        len(plan), '; '.join(notes) or 'ready'))
                self.ok[iid] = path
            except Exception as ex:
                self.tv.insert('', 'end', text=label, values=('', '', 'cannot import: %s' % ex), tags=('bad',))
                app.log('  %s: cannot import: %s' % (label, ex))
                if not isinstance(ex, mods.ModError):
                    app._write_error_log(traceback.format_exc())
        b = ttk.Frame(frm)
        b.pack(fill='x')
        ttk.Button(b, text='Select All Ready', command=self.select_ready).pack(side='left')
        ttk.Button(b, text='Install Selected', command=self.install).pack(side='right')
        ttk.Button(b, text='Cancel', command=w.destroy).pack(side='right', padx=(0, 6))
        self.select_ready()

    def select_ready(self):
        ready = [i for i in self.ok if 'already installed' not in self.tv.set(i, 'note')]
        if ready:   # an empty selection_set fails on the Tk that comes with Python 2.7
            self.tv.selection_set(ready)

    def install(self):
        chosen = [self.ok[i] for i in self.tv.selection() if i in self.ok]
        if not chosen:
            messagebox.showinfo(APP_NAME, 'Select at least one mod that can be imported.', parent=self.win)
            return
        if not messagebox.askyesno(APP_NAME, 'Install %d mod%s into the game files? Each changed archive is '
                                   'backed up first, and every mod can be disabled or uninstalled on the Mods tab.'
                                   % (len(chosen), '' if len(chosen) == 1 else 's'), parent=self.win):
            return
        self.win.destroy()
        self.app.install_many(chosen)


class CreateModDialog(object):
    """Pick your changed files, fill in name/author, save a mod package anyone can install."""

    def __init__(self, app):
        self.app = app
        self.files = []   # (display path inside archives, local path)
        w = self.win = tk.Toplevel(app.root)
        w.title('Create Mod Package')
        w.geometry('760x520')
        w.transient(app.root)
        frm = ttk.Frame(w, padding=10)
        frm.pack(fill='both', expand=True)
        self.vars = {}
        for r, (key, label, default) in enumerate((('name', 'Mod name', ''), ('author', 'Author', ''),
                                                   ('version', 'Version', '1.00'), ('summary', 'Summary', ''))):
            ttk.Label(frm, text=label + ':').grid(row=r, column=0, sticky='w', pady=2)
            v = tk.StringVar(value=default)
            e = ttk.Entry(frm, textvariable=v, width=70)
            e.grid(row=r, column=1, sticky='we', pady=2)
            app._add_edit_menu(e)
            self.vars[key] = v
        frm.columnconfigure(1, weight=1)
        ttk.Label(frm, text='Files (each replaces every copy of that file in the game):').grid(
            row=4, column=0, columnspan=2, sticky='w', pady=(10, 2))
        self.listbox = ttk.Treeview(frm, columns=('local',), show='headings', height=10)
        self.listbox.heading('local', text='Your file  ->  replaces in the game')
        self.listbox.grid(row=5, column=0, columnspan=2, sticky='nsew')
        frm.rowconfigure(5, weight=1)
        b = ttk.Frame(frm)
        b.grid(row=6, column=0, columnspan=2, sticky='we', pady=(6, 0))
        ttk.Button(b, text='Add Files...', command=self.add_files).pack(side='left')
        ttk.Button(b, text='Remove', command=self.remove).pack(side='left', padx=(4, 0))
        ttk.Button(b, text='Save Mod Package...', command=self.save).pack(side='right')
        ttk.Label(frm, text='Tip: use the same file names the game uses, e.g. RU_rgl_AEK971_Mesh.skinnedmeshset',
                  style='Hint.TLabel').grid(row=7, column=0, columnspan=2, sticky='w', pady=(6, 0))
        self.lookup = {}
        for files in app.index.archives.values():
            for n, t, s in files:
                if t != '*deleted*':
                    d = fbrb.Entry(n, t, 0, 0, s).display_name
                    self.lookup.setdefault(d.split('/')[-1].lower(), set()).add(d)

    def add_files(self):
        paths = filedialog.askopenfilenames(parent=self.win, title='Choose your changed files')
        if isinstance(paths, str) and paths:
            paths = self.win.tk.splitlist(paths)
        for p in paths or ():
            cands = sorted(self.lookup.get(os.path.basename(p).lower(), ()))
            if not cands:
                messagebox.showwarning(APP_NAME, '%s does not match any file in the game, so it was not added.\n\n'
                                       'Use the exact name the game uses (check with Find files in all archives).'
                                       % os.path.basename(p), parent=self.win)
                continue
            inner = cands[0] if len(cands) == 1 else self.choose(os.path.basename(p), cands)
            if inner:
                self.files.append((inner, p))
                self.listbox.insert('', 'end', values=('%s  ->  %s' % (p, inner),))

    def choose(self, fn, cands):
        d = tk.Toplevel(self.win)
        d.title('Which file?')
        d.transient(self.win)
        ttk.Label(d, text='%s exists in more than one place. Which one does it replace?' % fn,
                  padding=8).pack(fill='x')
        lb = tk.Listbox(d, width=90, height=min(12, len(cands)))
        for c in cands:
            lb.insert('end', c)
        lb.pack(fill='both', expand=True, padx=8)
        lb.selection_set(0)
        res = []
        ttk.Button(d, text='Use this one', command=lambda: (res.append(cands[int(lb.curselection()[0])]), d.destroy())).pack(pady=8)
        d.grab_set()
        self.win.wait_window(d)
        return res[0] if res else None

    def remove(self):
        for iid in self.listbox.selection():
            i = self.listbox.index(iid)
            self.listbox.delete(iid)
            del self.files[i]

    def save(self):
        name = self.vars['name'].get().strip()
        if not name or not self.files:
            messagebox.showinfo(APP_NAME, 'Give the mod a name and add at least one file.', parent=self.win)
            return
        safe = re.sub(r'[^A-Za-z0-9 ._-]+', '', name).strip() or 'mod'
        path = filedialog.asksaveasfilename(parent=self.win, title='Save mod package', initialfile=safe + '.zip',
                                            defaultextension='.zip', filetypes=[('Mod package', '*.zip')])
        if not path:
            return
        mods.create_package(path, name, self.files, self.vars['author'].get().strip(),
                            self.vars['version'].get().strip(), self.vars['summary'].get().strip())
        self.app.log('Saved mod package %s (%d files).' % (path, len(self.files)))
        messagebox.showinfo(APP_NAME, 'Saved:\n%s\n\nAnyone with Bad Company Workbench can install it from the Mods tab.' % path,
                            parent=self.win)
        self.win.destroy()


def _crash_file():
    try:
        d = settings_dir()
        if not os.path.isdir(d):
            os.makedirs(d)
        return os.path.join(d, 'crash.txt')
    except Exception:
        return None


def _note_crash(text):
    """Appends an error report to crash.txt in the settings folder (sent with Send Log to Claude)."""
    p = _crash_file()
    if not p:
        return
    try:
        with open(p, 'a') as fh:
            fh.write('\n==== %s  Workbench %s\n%s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), VERSION, text))
    except Exception:
        pass


def main():
    p = _crash_file()
    keep = []
    try:                                    # a hard crash (Windows closes the program) still leaves a trace
        import faulthandler
        if p:
            fh = open(p, 'a')
            fh.write('\n==== %s  Workbench %s started\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), VERSION))
            fh.flush()
            faulthandler.enable(fh, all_threads=True)
            keep.append(fh)
    except Exception:
        pass
    sys.excepthook = lambda t, v, tb: _note_crash(''.join(traceback.format_exception(t, v, tb)))
    root = tk.Tk()
    app = App(root)

    def report(t, v, tb):
        txt = ''.join(traceback.format_exception(t, v, tb))
        _note_crash(txt)
        try:
            app.log('Error (saved to crash.txt): %s' % txt.strip().splitlines()[-1])
        except Exception:
            pass
    root.report_callback_exception = report
    root.mainloop()
