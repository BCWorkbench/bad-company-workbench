Bad Company Workbench 0.23.0 - mod tool for Battlefield: Bad Company 2 (PC)
and the Bad Company 1 / 1943 PC recomps
======================================================================

Windows .exe version (Bad_Company_Workbench_x_Windows.zip):
       unzip anywhere and double-click "Bad Company Workbench.exe".
       Nothing else to install.

Python version (Bad_Company_Workbench_x.zip):
Start: double-click BCWorkbench.pyw
Needs: Python 2.7 (the one BFBC2 Toolkit uses) or Python 3, with Tkinter
       (Tkinter is included in the standard Windows Python installers).

If double-clicking opens it in a text editor instead, right-click it,
choose "Open with" and pick pythonw.exe (usually C:\Python27\pythonw.exe).

What it does in this version
----------------------------
- Open Game Folder: loads every .fbrb archive under the folder you choose,
  including async\weapon, async\levels and levels\*, which BFBC2 Toolkit
  does not show. Point it at the folder that holds the archives (for
  example ...\Dist\Win32) or any folder above it.
  The first scan reads only each archive's file list, so it is quick;
  later scans reuse a saved index for archives that have not changed.
- Game Files: browse folders > archives > the files inside them. Mesh
  files (.skinnedmeshset, .meshdata, ...) are listed like everything else.
- Find files in all archives: type part of a file name, press Search.
- Find All Copies: select a file, then list every archive that holds a
  file with exactly the same name (e.g. all 9 copies of the AEK mesh).
- Preview: dbx files shown as XML (same output as the toolkit's converter),
  text files as text, other files as a short hex view. "Find in preview"
  searches inside it.
- Show Picture / Show 3D Model: textures and meshes (weapons, vehicles,
  soldiers) open on click; drag to turn a model, wheel to zoom. Save as
  PNG or export as OBJ. "Show automatically" opens them without a click.
  Bad Company 1 (and 1943) Xbox-format textures show too.
- Export File / Export as XML / Extract Whole Archive / Show Archive in Folder.
  Extracted archives use the same "<name> FbRB" folder and file names as
  BFBC2 Toolkit, so they drop straight into mod folders.

- Search: Save List / Copy List, and right-click a row to copy
  its file name or archive path.
- Search boxes: right-click for Cut/Copy/Paste/Select All. Ctrl+V and
  Shift+Insert paste, even with Caps Lock on.
- Install from File: choose a Bad Company Workbench update .zip and it replaces its
  own files (the old ones are kept in the "backup" folder), then restarts.

- Mods tab (changes game files):
  * Install Mod: choose a mod package (.zip). It is applied straight to the
    game archives, async\weapon included, after backing up each original.
  * On checkbox: click it (or press Space) to turn a mod off or on. Off takes
    the mod out of the game files but keeps it on the list.
  * Uninstall: puts the originals back and keeps any other installed mod
    that uses the same archives.
  * Move Up / Move Down (or Ctrl+Up / Ctrl+Down) moves the selected mod in the
    order; only archives both swapped mods change are rebuilt.
  * The # column shows the order. When two mods replace the same file, the higher
    # wins; edits (patches) to the same dbx file are applied in # order.
  * Import from Mod Loader: choose the BFBC2 Mod Loader "Mods" folder, tick
    the mods to bring over, and they are installed here with the same
    Enable/Disable/Uninstall controls. Then remove them from the Mod Loader
    so they are not applied twice.
  * Create Mod Package: add your changed files (named like the game's
    files), fill in name/author/version, save a .zip anyone can install.
- Play Game: starts the game. The first time it finds the game program in
  your game folder and asks to confirm; the "..." button next to it picks
  a different program and sets launch options.
- Edit dbx: select a .dbx and press Edit dbx... to change its values in the
  XML view (text between tags, or attribute values such as ref="...").
  Find / Replace / Replace All help with long ref paths. Check Changes validates; Save as Mod writes a mod package - applied to every
  copy of the file (copies with different content are skipped and logged) -
  and offers to install it. To add an item to a list, copy an <item .../> line
  next to itself and change its value; single item lines can also be removed.
- Updates: Check Now looks for a newer version online and installs it (with old
  Python 2.7 builds it uses Windows' curl.exe for the connection); Install from File takes a downloaded .zip. Workbench
  also checks quietly at start-up (can be turned off).
- App Settings: Appearance - Match Windows (default; uses Windows' light/dark
  app setting each time Workbench starts), Light, or Dark. Changing it
  restarts Workbench so every control picks up the new look.
- Mods: tick the On box to turn a mod off/on. Rebuilds now merge every mod into
  each archive in one pass, several archives at once, and only re-read the
  archives that changed (no full rescan). Big level archives keep a cache of
  their content in independent compressed blocks (in the
  "<game folder> - Workbench Backups_segments" folder), so after the first change only the blocks with
  changed files are recompressed: seconds instead of tens of seconds. Delete (the trash can on each row,
  or the Delete
  key, several mods at once with Ctrl/Shift+click) removes mods for good; mods
  that are already off are deleted instantly.
- Game Settings: edits Documents\BFBC2\settings.ini - resolution (from the
  modes your monitor supports), fullscreen, VSync, field of view, DirectX
  version, frames rendered ahead, every graphics quality option, and sound.
  The file is backed up the first time you save (settings.ini.workbench-backup;
  Restore Original puts it back). Lines Workbench doesn't know are kept.
  BC2 has no frame-rate limit setting: VSync caps it at the refresh rate.
- Nexus mods of type "mod" (skins, weapons, mod packs) install with Install
  Mod. Map mods (Type = map) are not supported yet; keep the BFBC2 Mod Loader
  for those for now.
- Replace Everywhere: select a file, pick your replacement, and it is
  swapped into every archive that holds a copy. It shows up on the Mods
  tab as "Manual: <file>" so it can be uninstalled the same way.
- Patches stack: when two mods patch the same dbx, both sets of edits are
  applied (in list order) instead of the lower mod's version replacing the other.
- Drag and drop: drag mod .zip files (or loose mod folders) from Explorer onto
  the Mods list to install them; several at once are queued.
- Update Mod (Mods tab): click Update on a mod's row (next to its On box), or
  select it and click Update Mod..., and pick its new version. Installing a mod whose name looks like a new version of one you
  have (e.g. "MA37 v3.5" with "MA37 v3.4" installed) offers the same update.
  An update is one rebuild instead of two (delete + install), keeps the mod's
  place in the list and its on/off state, and skips every archive that comes
  out the same, so usually only a few archives are rewritten.
- Export for Mod Loader (Mods tab): saves the selected mod, or a mod .zip you
  pick, in BFBC2 Mod Loader's layout (ModInfo.ini + "<archive> FbRB" folders),
  so people who use Mod Loader can install it. Workbench-only parts are worked
  out against your game: files meant for every copy get a folder for each
  archive that holds them, and patches become finished dbx files. Mod Loader
  knows archives only by file name; when same-named archives (level-00) hold
  different versions of a file, the Package version is kept and the log says so.
- Game tabs: each game folder you open (Bad Company 2, the Bad Company 1
  PC recomp, Battlefield 1943 PC recomp, ...) gets a tab at the top named
  after the game. Click a tab to switch; + Add Game... opens another folder;
  right-click a tab to open its folder or remove it from the tabs. Each
  game keeps its own mods and backups.
- Tabs: Game Files, Search, Mods, Weapons, Vehicles, Assets, Campaign,
  Multiplayer and Unused. Clicking a file in any of them shows it on the
  right, the same as in Game Files.
- Weapon List (Weapons tab): every weapon of the open game with its in-game
  name, class, unlock entry and where it is (campaign levels, multiplayer
  levels, weapon bundles), plus unlock entries no weapon uses. Make one on
  each game tab and every list compares the games: only in this game, only
  in the other, in both.
- Find Unused Content (Unused tab): scans every archive of the open game
  (Bad Company 2, or Bad Company 1 PC recomp's assets\dist\xenon folder) and
  saves a text report of
    * files nothing else refers to: candidates for cut or leftover content,
    * references to files that are in none of the archives: often cut
      content (a removed weapon, sound or level) or a file in an archive
      that isn't there,
    * textures nothing names (BC2 keeps material settings in shader files
      outside the archives, so these are weak leads) and files the engine
      loads by convention (shaders, terrain, water, AI paths).
  A level's own copies of shared effects and a model's detail levels and
  soot meshes count as used. These are leads to look into, not proof: the
  game loads some files by name in code. The first scan reads every dbx
  once; later scans reuse what hasn't changed and take seconds.
- Job queue: you don't have to wait for one change to finish. Clicks while
  Workbench is busy (ticking, unticking, deleting, installing) are queued and
  run in order; waiting mods show an hourglass and the status bar says how
  many jobs are waiting. Clicking a mod's box twice flips it back. Closing
  the window while jobs are running or waiting asks first.
- Restore Backups: puts every changed archive back at once and clears the
  Mods list. Backups live in a folder next to the game folder, for example
  "D:\Games\Battlefield Bad Company 2 - Workbench Backups" (same drive, so
  putting an original back is an instant move). If that folder can't be
  written to, they go in %APPDATA%\BCWorkbench\backups instead. Older
  backups in %APPDATA% are moved there once, automatically.

Mod Loader mods made for a game with a top-level level-00.fbrb also work on
installs that split it into levels\*\level-00 (Dist/Package layout): a file
aimed at an archive this game does not have goes into every archive that
holds a copy of it. The Event Log lists each file this happens to.

Mod package format (.zip):
  ModInfo.ini                    same fields as BFBC2 Mod Loader
  Replace\<path in archives>     replaces that file in EVERY archive with a copy
  <archive path> FbRB\<path>     replaces or adds the file in that archive only
                                 (BFBC2 Mod Loader folder layout also works)
  Patch\<path>.dbx.patch         edits applied to every copy of that dbx when the
                                 mod is installed, so the mod works with any version
                                 of the file. Lines:
                                   replace: <text>     / with: <new text>
                                   add after: <text>   / line: <new line>
                                   set: <field name>   / to: <value>
  add after block: <text>   followed by several "line:" lines: adds a whole new
                            list entry (for example a <complex> ... </complex> block)
                            after the last entry containing <text>. It must have the
                            same shape as that entry. {index} and {index-1} in a line
                            become the new entry's position in its list.
                                 (# starts a comment)

- Event Log: Save Log / Copy Log, right-click to copy. Every line is also
  written to %APPDATA%\BCWorkbench\eventlog.txt.

Only installing/uninstalling mods, Replace Everywhere and Restore Backups change game files.

Settings, the search index and error.log are kept in
%APPDATA%\BCWorkbench

Planned next: mod install that also covers async bundles, editing and
saving dbx files, heightmap/video previews, texture import, and
testing Battlefield 1943 recomp support. See FEATURES.md.

License: GNU GPL v3. Archive and dbx formats as documented by Frankelstner;
feature set modeled on BFBC2 Toolkit and BFBC2 Mod Loader by Heico (GPL v3).
