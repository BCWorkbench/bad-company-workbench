# -*- coding: utf-8 -*-
"""Bad Company Workbench - archive browser window (Tkinter). Python 2.7 and 3.x."""
from __future__ import print_function

import json
import os
import subprocess
import sys
import threading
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

from . import fbrb, dbx, game, mods, gamecfg, updater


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
VERSION = '0.7'
TEXT_EXT = ('.ini', '.txt', '.xml', '.lua', '.cfg', '.dbmanifest')
PREVIEW_LIMIT = 4 * 1024 * 1024


def settings_dir():
    base = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), '.config')
    d = os.path.join(base, 'BCWorkbench')
    if not os.path.isdir(d):
        try:
            os.makedirs(d)
        except OSError:
            pass
    return d


def friendly_type(name, typ):
    if typ == '<non-resource>':
        return 'data (%s)' % (os.path.splitext(name)[1] or 'no extension')
    if typ == '*deleted*':
        return 'deleted marker'
    return typ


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


class App(object):
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self._ui_thread = threading.current_thread()
        self.index = None
        self.archive_cache = {}
        self.node_info = {}         # tree item -> dict
        self.busy = False
        self.settings_path = os.path.join(settings_dir(), 'settings.json')
        self.settings = self._load_settings()
        self.current = None         # selected file: (archive rel/abs, entry name)

        root.title('%s %s' % (APP_NAME, VERSION))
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
        if self.settings.get('check_updates', True):
            self.root.after(3000, self.check_for_updates)
        last = self.settings.get('game_folder')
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

        # row 1: play + game/archive actions; row 2: search. Two rows so nothing gets cut off on narrow windows.
        bar = ttk.Frame(self.root, padding=(6, 6, 6, 2))
        bar.pack(fill='x')
        self.btn_play = ttk.Button(bar, text='Play Game', command=self.play_game)
        self.btn_play.pack(side='left')
        ttk.Button(bar, text='...', width=3, command=self.game_settings).pack(side='left', padx=(2, 0))
        ttk.Button(bar, text='Game Settings...', command=self.graphics_settings).pack(side='left', padx=(4, 0))
        ttk.Separator(bar, orient='vertical').pack(side='left', fill='y', padx=10)
        ttk.Button(bar, text='Open Game Folder...', command=self.ask_game_folder).pack(side='left')
        ttk.Button(bar, text='Open Archive File...', command=self.ask_archive_file).pack(side='left', padx=(4, 0))
        ttk.Button(bar, text='Rescan', command=self.rescan).pack(side='left', padx=(4, 0))
        ttk.Button(bar, text='Updates...', command=self.updates_dialog).pack(side='right')
        ttk.Button(bar, text='App Settings...', command=self.app_settings).pack(side='right', padx=(0, 4))
        bar2 = ttk.Frame(self.root, padding=(6, 2, 6, 2))
        bar2.pack(fill='x')
        ttk.Label(bar2, text='Find files in all archives:').pack(side='left')
        self.search_var = tk.StringVar()
        ent = ttk.Entry(bar2, textvariable=self.search_var)
        ent.pack(side='left', padx=4, fill='x', expand=True)
        ent.bind('<Return>', lambda e: self.do_search())
        self._add_edit_menu(ent)
        ttk.Button(bar2, text='Search', command=self.do_search).pack(side='left')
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
        left = ttk.Notebook(top)
        top.add(left, weight=1)
        self.left_tabs = left
        bf = ttk.Frame(left)
        left.add(bf, text='Game Files')
        self.tree = ttk.Treeview(bf, columns=('type', 'size'), selectmode='browse')
        self.tree.heading('#0', text='Name')
        self.tree.heading('type', text='Type')
        self.tree.heading('size', text='Size')
        self.tree.column('#0', width=330)
        self.tree.column('type', width=160, stretch=False)
        self.tree.column('size', width=80, anchor='e', stretch=False)
        ys = ttk.Scrollbar(bf, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.pack(side='left', fill='both', expand=True)
        ys.pack(side='right', fill='y')
        self.tree.bind('<<TreeviewOpen>>', self._on_open)
        self.tree.bind('<<TreeviewSelect>>', self._on_select)

        sf = ttk.Frame(left)
        left.add(sf, text='Search Results')
        self.results = ttk.Treeview(sf, columns=('file', 'archive', 'type', 'size'), show='headings', selectmode='browse')
        for c, t, w, st in (('file', 'File', 260, True), ('archive', 'Archive', 300, True),
                            ('type', 'Type', 110, False), ('size', 'Size', 80, False)):
            self.results.heading(c, text=t)
            self.results.column(c, width=w, stretch=st, anchor='e' if c == 'size' else 'w')
        self._result_rows = {}
        rs = ttk.Scrollbar(sf, orient='vertical', command=self.results.yview)
        self.results.configure(yscrollcommand=rs.set)
        self.results.pack(side='left', fill='both', expand=True)
        rs.pack(side='right', fill='y')
        self.results.bind('<<TreeviewSelect>>', self._on_result_select)
        self.results.bind('<Double-1>', self._on_result_double)
        rbar = ttk.Frame(sf)
        rbar.pack(side='bottom', fill='x', before=self.results)
        ttk.Button(rbar, text='Save List...', command=self.save_results).pack(side='left', pady=(4, 0))
        ttk.Button(rbar, text='Copy List', command=self.copy_results).pack(side='left', padx=(4, 0), pady=(4, 0))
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

        mf = ttk.Frame(left)
        left.add(mf, text='Mods')
        mbar = ttk.Frame(mf)
        mbar.pack(fill='x', pady=(4, 4))
        ttk.Button(mbar, text='Install Mod...', command=self.install_mod).pack(side='left')
        self.btn_toggle = ttk.Button(mbar, text='Disable', command=self.toggle_mod, state='disabled', width=9)
        self._trash_icon = self._make_trash_icon()
        self.btn_uninstall = ttk.Button(mbar, text='Delete', image=self._trash_icon, compound='left',
                                        command=self.uninstall_mod, state='disabled')   # not shown: trash can per row
        ttk.Button(mbar, text='Import from Mod Loader...', command=self.import_dialog).pack(side='left', padx=(12, 0))
        ttk.Button(mbar, text='Create Mod Package...', command=self.create_mod_dialog).pack(side='left', padx=(4, 0))
        self.mod_list = ttk.Treeview(mf, columns=('on', 'name', 'version', 'author', 'archives', 'when'),
                                     show='tree headings', selectmode='extended')
        self.mod_list.tag_configure('off', foreground='#999')
        # the tree column (#0) holds each row's trash can
        self.mod_list.heading('#0', text='')
        self.mod_list.column('#0', width=34, minwidth=34, stretch=False, anchor='center')
        for c, t, w, st in (('on', 'On', 40, False), ('name', 'Mod', 220, True), ('version', 'Version', 60, False),
                            ('author', 'Author', 100, False), ('archives', 'Archives', 70, False),
                            ('when', 'Installed', 120, False)):
            self.mod_list.heading(c, text=t)
            self.mod_list.column(c, width=w, stretch=st, anchor='center' if c == 'on' else 'w')
        self.mod_list.pack(fill='both', expand=True)
        self.mod_list.bind('<<TreeviewSelect>>', self._on_mod_select)
        self.mod_list.bind('<Button-1>', self._on_mod_click, add='+')
        self.mod_list.bind('<space>', lambda e: (self.toggle_mod(), 'break')[1])
        self.mod_list.bind('<Delete>', lambda e: (self.uninstall_mod(), 'break')[1])
        self.mod_note = tk.StringVar(value='Open a game folder to manage mods.')
        ttk.Label(mf, textvariable=self.mod_note, style='Hint.TLabel', wraplength=520, justify='left').pack(fill='x', pady=(4, 0))
        self.mods = None

        # right: details + actions + preview
        right = ttk.Frame(top)
        top.add(right, weight=1)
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
        self.preview = tk.Text(pv, wrap='none', font=('Consolas', 10), undo=False)
        pys = ttk.Scrollbar(pv, orient='vertical', command=self.preview.yview)
        pxs = ttk.Scrollbar(pv, orient='horizontal', command=self.preview.xview)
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
        lf = ttk.LabelFrame(main, text='Event Log', padding=2)
        main.add(lf, weight=1)
        self.logbox = tk.Text(lf, height=6, wrap='word', font=('Consolas', 9), state='disabled')
        ls = ttk.Scrollbar(lf, orient='vertical', command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=ls.set)
        lbtn = ttk.Frame(lf)
        lbtn.pack(side='bottom', fill='x')
        ttk.Button(lbtn, text='Save Log...', command=self.save_log).pack(side='left', pady=(2, 0))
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

        def ok():
            new = mode.get()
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
                self.log('Please wait, still busy.')
                return
            self.busy = True
        self.status_var.set(label)

        def target():
            try:
                res = work()
                self.q.put(('done', done, res, exclusive))
            except Exception as ex:
                self.q.put(('error', label, '%s\n%s' % (ex, traceback.format_exc()), exclusive))
        t = threading.Thread(target=target)
        t.daemon = True
        t.start()

    def _progress(self, i, n, text=''):
        self.q.put(('progress', i, n, text))

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == 'progress':
                    _, i, n, text = item
                    self.progress['maximum'] = max(n, 1)
                    self.progress['value'] = i
                    if text:
                        self.status_var.set('%d / %d  %s' % (i, n, text))
                elif item[0] == 'done':
                    if item[3]:
                        self.busy = False
                    self.progress['value'] = 0
                    if item[1]:
                        item[1](item[2])
                elif item[0] == 'error':
                    if item[3]:
                        self.busy = False
                    self.progress['value'] = 0
                    self.status_var.set('Error')
                    self.log('Problem during "%s": %s' % (item[1], item[2].splitlines()[0]))
                    self._write_error_log(item[2])
                elif item[0] == 'log':
                    self.log(item[1])
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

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

    def _on_close(self):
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
            if self.mods and self.mods.index.root == idx.root:
                self.mods.index = idx
                self._fill_mods()
            else:
                self._init_mods()
            self.archive_cache.clear()
            self._fill_tree()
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
    def _fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        self.node_info.clear()
        folders = {'': ''}
        for rel in sorted(self.index.archives, key=lambda p: (p.count('/') > 0, p.lower())):
            parts = rel.split('/')
            parent = ''
            for i in range(len(parts) - 1):
                key = '/'.join(parts[:i + 1])
                if key not in folders:
                    folders[key] = self.tree.insert(folders['/'.join(parts[:i])], 'end', text=parts[i],
                                                    values=('folder', ''), open=(i == 0))
                    self.node_info[folders[key]] = {'kind': 'folder'}
                parent = folders[key]
            files = self.index.archives[rel]
            size = os.path.getsize(self.index.full_path(rel))
            node = self.tree.insert(parent, 'end', text=parts[-1][:-5] if parts[-1].endswith('.fbrb') else parts[-1],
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
        for name, typ, size in sorted(info['files'], key=lambda x: x[0].lower()):
            parts = name.split('/')
            for i in range(len(parts) - 1):
                key = '/'.join(parts[:i + 1])
                if key not in dirs:
                    dirs[key] = self.tree.insert(dirs['/'.join(parts[:i])], 'end', text=parts[i], values=('folder', ''))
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
        self.left_tabs.select(1)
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
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            z = zipfile.ZipFile(path)
            names = z.namelist()
            app_entry = [n for n in names if n.replace('\\', '/').endswith('fbwb/app.py')]
            if not app_entry:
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

    def restart(self):
        """Starts a fresh copy of Workbench and closes this one (also works for a future .exe build)."""
        self._save_settings()
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
        repo = self._update_repo()
        msg = tk.StringVar(value=('Updates come from github.com/%s.' % repo) if repo else
                           'Online updates are not set up yet. Use Install from File for a .zip you downloaded.')
        ttk.Label(f, textvariable=msg, style='Hint.TLabel', wraplength=420, justify='left').pack(anchor='w', pady=(2, 8))
        d._keep = msg   # Tk variables vanish when their Python object is garbage-collected
        auto = tk.BooleanVar(value=self.settings.get('check_updates', True))

        def save_auto():
            self.settings['check_updates'] = bool(auto.get())
            self._save_settings()
        ttk.Checkbutton(f, text='Check for updates when Workbench starts', variable=auto,
                        command=save_auto).pack(anchor='w')
        b = ttk.Frame(f, padding=(0, 12, 0, 0))
        b.pack(fill='x')
        ttk.Button(b, text='Check Now', state='normal' if repo else 'disabled',
                   command=lambda: (d.destroy(), self.check_for_updates(quiet=False))).pack(side='left')
        ttk.Button(b, text='Install from File...',
                   command=lambda: (d.destroy(), self.install_update())).pack(side='left', padx=(6, 0))
        ttk.Button(b, text='Close', command=d.destroy).pack(side='right')
        d.grab_set()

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
            self.log('Bad Company Workbench %s is available (you have %s).' % (rel['version'], VERSION))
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
            fh.write(text.replace('\n', '\r\n').encode('latin-1'))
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
        tag = '%08x' % (zlib.crc32(self.index.root.lower().encode('utf-8')) & 0xffffffff)
        return os.path.join(settings_dir(), 'backups', tag)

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

    def _init_mods(self):
        tag = self._game_tag()
        self.mods = mods.ModManager(self.index, os.path.join(settings_dir(), 'games', tag),
                                    os.path.join(settings_dir(), 'backups', tag),
                                    log=lambda m: self.q.put(('log', m)))
        self._fill_mods()
        if not self.mods.installed:
            n = sum(len(f) for _d, _s, f in os.walk(self.mods.backup_root))
            if n:
                self.log('Note: %d archive%s changed by an earlier Replace Everywhere (before 0.3). '
                         'Restore Backups undoes that.' % (n, '' if n == 1 else 's'))

    def _fill_mods(self):
        self.mod_list.delete(*self.mod_list.get_children())
        if not self.mods:
            return
        for i, m in enumerate(self.mods.installed):
            on = mods.ModManager.is_enabled(m)
            self.mod_list.insert('', 'end', iid=str(i), image=self._trash_icon, tags=() if on else ('off',),
                                 values=(CHECK_ON if on else CHECK_OFF, m['name'], m.get('version', ''),
                                         m.get('author', ''), len(m['archives']), m.get('installed', '')))
        n = len(self.mods.installed)
        on = sum(1 for m in self.mods.installed if mods.ModManager.is_enabled(m))
        self.mod_note.set('%d mod%s installed, %d turned on. Click the box in the On column to turn a mod off or on: '
                          'off takes it out of the game files but keeps it on this list. When two mods change the '
                          'same file, the one lower in the list wins.' % (n, '' if n == 1 else 's', on))
        self.btn_uninstall.configure(state='disabled')
        self.btn_toggle.configure(state='disabled', text='Disable')

    def _on_mod_select(self, _evt):
        sel = [x for x in self.mod_list.selection() if self.mods and x.isdigit() and int(x) < len(self.mods.installed)]
        self.btn_uninstall.configure(state='normal' if sel else 'disabled')
        self.btn_toggle.configure(state='normal' if sel else 'disabled')
        if sel:
            m = self.mods.installed[int(sel[0])]
            self.btn_toggle.configure(text='Disable' if mods.ModManager.is_enabled(m) else 'Enable')
            self._set_details(m['name'], '%d archives' % len(m['archives']), 'mod',
                              ('version %s' % m['version']) if m.get('version') else '')
            self._set_buttons(file=False)
            self._set_preview((m.get('summary') or '') + '\n\nArchives changed:\n' +
                              '\n'.join('  ' + a for a in m['archives']))

    def install_mod(self):
        if not self.mods:
            messagebox.showinfo(APP_NAME, 'Open the game folder first.')
            return
        path = filedialog.askopenfilename(title='Choose a mod package (.zip)',
                                          initialdir=self.settings.get('mod_dir') or None,
                                          filetypes=[('Mod package', '*.zip'), ('All files', '*.*')])
        if not path:
            return
        self.settings['mod_dir'] = os.path.dirname(path)
        try:
            pkg = mods.Package(path)
            plan, missing = self.mods.plan(pkg)
        except Exception as ex:
            messagebox.showerror(APP_NAME, 'This mod package cannot be used:\n%s' % ex)
            return
        if not plan:
            messagebox.showerror(APP_NAME, 'None of the files in "%s" match anything in this game.' % pkg.name)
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

    def _install_package(self, path, remove_after=False):
        def work():
            rels, missing = self.mods.install(path, progress=lambda i, n, r: self._progress(i, n, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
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
            for m in missing:
                self.log('  not found in this game, skipped: %s' % m)
            self._fill_mods()
            self.left_tabs.select(2)
            self.status_var.set('%d archives, %d files' % (len(self.index.archives), self.index.file_count))
        self._run('Installing mod...', work, finished)

    def _on_mod_click(self, evt):
        if self.busy:
            return
        row = self.mod_list.identify_row(evt.y)
        if row and self.mod_list.identify_column(evt.x) == '#0':     # trash can: delete this mod
            self.mod_list.selection_set(row)
            self.root.after(10, self.uninstall_mod)
            return 'break'
        if row and self.mod_list.identify_column(evt.x) == '#1':
            self.mod_list.selection_set(row)
            self.root.after(10, self.toggle_mod)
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

    def toggle_mod(self):
        sel = self.mod_list.selection()
        if not sel or not self.mods:
            return
        i = int(sel[0])
        m = self.mods.installed[i]
        turn_on = not mods.ModManager.is_enabled(m)

        def work():
            t0 = time.time()
            rels = self.mods.set_enabled(i, turn_on, progress=lambda a, b, r: self._progress(a, b, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            return len(rels), time.time() - t0

        def finished(res):
            n, secs = res
            self.status_var.set('Ready')
            self.log('%s "%s" (%d archives updated in %.0f s).' % ('Enabled' if turn_on else 'Disabled', m['name'],
                                                                n, secs))
            self._fill_mods()
            self.mod_list.selection_set(str(i))
        self._run('Enabling mod...' if turn_on else 'Disabling mod...', work, finished)

    def uninstall_mod(self):
        """Delete button / Delete key: removes the selected mods from the game and from the list."""
        sel = self.mod_list.selection()
        if not sel or not self.mods or self.busy:
            return
        idxs = sorted(int(x) for x in sel)
        chosen = [self.mods.installed[i] for i in idxs]
        on = [m for m in chosen if mods.ModManager.is_enabled(m)]
        names = '\n'.join('  ' + m['name'] + ('' if mods.ModManager.is_enabled(m) else '   (off)') for m in chosen)
        extra = ('\n\nMods that are on are taken out of the game files first; anything they changed is put back, '
                 'keeping your other mods.' if on else '\n\nThese are already off, so the game files are not touched.')
        if not messagebox.askyesno(APP_NAME, 'Delete %s?\n\n%s%s' % ('this mod' if len(chosen) == 1 else
                                                                     '%d mods' % len(chosen), names, extra)):
            return

        def work():
            gone, rels = self.mods.uninstall_many(idxs, progress=lambda a, b, r: self._progress(a, b, r))
            for r in rels:
                self.archive_cache.pop(self.index.full_path(r), None)
            self.index.refresh(rels)
            return gone, len(rels)

        def finished(res):
            gone, n = res
            self.status_var.set('Ready')
            for name in gone:
                self.log('Deleted "%s".' % name)
            if n:
                self.log('%d archives updated.' % n)
            self._fill_mods()
        self._run('Deleting mods...', work, finished)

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
        for name in ('Display', 'Quality', 'Sound', 'Settings File'):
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
        mode_txt = ['%d x %d @ %d Hz' % m for m in modes]
        cur = '%s x %s @ %s Hz' % (cfg.get('WindowSettings', 'Width', '1280'), cfg.get('WindowSettings', 'Height', '720'),
                                   cfg.get('WindowSettings', 'RefreshRate', '60'))
        res_var = tk.StringVar(value=cur)
        res_box = ttk.Combobox(tabs['Display'], textvariable=res_var, values=mode_txt, width=24)
        row(tabs['Display'], 0, 'Resolution', res_box, 'Pick a mode your monitor supports, or type one, e.g. 2560 x 1440 @ 144 Hz.')

        rows = {'Display': 1, 'Quality': 0, 'Sound': 0}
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
                w = ttk.Spinbox(frame, from_=choices[0], to=choices[1], textvariable=v, width=6) \
                    if hasattr(ttk, 'Spinbox') else tk.Spinbox(frame, from_=choices[0], to=choices[1], textvariable=v, width=6)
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

        raw = tk.Text(tabs['Settings File'], width=70, height=22, font=('Consolas', 9))
        raw.pack(fill='both', expand=True)
        raw.insert('1.0', cfg.text())
        raw.config(state='disabled')
        ttk.Label(tabs['Settings File'], text='This is the file as it is now on disk. Every line Workbench does not '
                  'know about is kept as it is when you save.', foreground='#555').pack(anchor='w', pady=(4, 0))

        def collect():
            m = re.match(r'\s*(\d+)\s*[xX*]\s*(\d+)(?:\s*@\s*(\d+))?', res_var.get())
            if not m:
                raise ValueError('The resolution should look like 1920 x 1080 @ 60 Hz.')
            cfg.set('WindowSettings', 'Width', m.group(1))
            cfg.set('WindowSettings', 'Height', m.group(2))
            if m.group(3):
                cfg.set('WindowSettings', 'RefreshRate', m.group(3))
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
            self.left_tabs.select(2)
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


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
