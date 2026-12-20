Bad Company Workbench 0.7 - mod tool for Battlefield: Bad Company 2 (PC)
======================================================================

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
- Export File / Export as XML / Extract Whole Archive / Show Archive in Folder.
  Extracted archives use the same "<name> FbRB" folder and file names as
  BFBC2 Toolkit, so they drop straight into mod folders.

- Search Results: Save List / Copy List, and right-click a row to copy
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
  * When two mods change the same file, the one lower in the list wins.
  * Import from Mod Loader: choose the BFBC2 Mod Loader "Mods" folder, tick
    the mods to bring over, and they are installed here with the same
    Enable/Disable/Uninstall controls. Then remove them from the Mod Loader
    so they are not applied twice.
  * Create Mod Package: add your changed files (named like the game's
    files), fill in name/author/version, save a .zip anyone can install.
- Play Game: starts the game. The first time it finds the game program in
  your game folder and asks to confirm; the "..." button next to it picks
  a different program and sets launch options.
- Updates: Check Now looks for a newer version online and installs it (needs
  Python 2.7.9+ or 3); Install from File takes a downloaded .zip. Workbench
  also checks quietly at start-up (can be turned off).
- App Settings: Appearance - Match Windows (default; uses Windows' light/dark
  app setting each time Workbench starts), Light, or Dark. Changing it
  restarts Workbench so every control picks up the new look.
- Mods: tick the On box to turn a mod off/on. Rebuilds now merge every mod into
  each archive in one pass, several archives at once, and only re-read the
  archives that changed (no full rescan). Delete (the trash can on each row,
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
- Restore Backups: puts every changed archive back at once and clears the
  Mods list. Backups live in %APPDATA%\BCWorkbench\backups.

Mod Loader mods made for a game with a top-level level-00.fbrb also work on
installs that split it into levels\*\level-00 (Dist/Package layout): a file
aimed at an archive this game does not have goes into every archive that
holds a copy of it. The Event Log lists each file this happens to.

Mod package format (.zip):
  ModInfo.ini                    same fields as BFBC2 Mod Loader
  Replace\<path in archives>     replaces that file in EVERY archive with a copy
  <archive path> FbRB\<path>     replaces or adds the file in that archive only
                                 (BFBC2 Mod Loader folder layout also works)

- Event Log: Save Log / Copy Log, right-click to copy. Every line is also
  written to %APPDATA%\BCWorkbench\eventlog.txt.

Only installing/uninstalling mods, Replace Everywhere and Restore Backups change game files.

Settings, the search index and error.log are kept in
%APPDATA%\BCWorkbench

Planned next: mod install that also covers async bundles, editing and
saving dbx files, texture/heightmap/video previews and converters, and
Battlefield: Bad Company 1 support. See FEATURES.md.

License: GNU GPL v3. Archive and dbx formats as documented by Frankelstner;
feature set modeled on BFBC2 Toolkit and BFBC2 Mod Loader by Heico (GPL v3).
