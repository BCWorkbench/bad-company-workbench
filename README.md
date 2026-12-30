# Bad Company Workbench

One app to browse, mod and play **Battlefield: Bad Company 2** (PC). It replaces the BFBC2 Toolkit and the BFBC2 Mod Loader in a single window.

![Bad Company Workbench in dark mode](docs/screenshot.png)

**Website:** https://bcworkbench.github.io/bad-company-workbench/  
**Download:** [latest release](https://github.com/BCWorkbench/bad-company-workbench/releases/latest)

## Features
- **Browse** every archive in the game, search all 700,000 files at once, preview binary `.dbx` files as XML, view textures and 3D models (weapons, vehicles, soldiers), save them as PNG or OBJ, export and extract.
- **Mods** reach every copy of a file, including the async weapon bundles the Mod Loader can't, so weapon swaps survive deaths and checkpoints.
- **Turn mods on and off** with a checkbox, delete with the trash can; originals are always backed up and come back byte for byte.
- **Import** mods from the BFBC2 Mod Loader, and install Nexus mods (map mods coming).
- **Edit dbx files** in place: find and replace, a list of your changes, save as a file or as a mod.
- **Patch mods**: small line edits to dbx files (`Patch/...dbx.patch`) instead of whole files, applied to every copy of the game's own version.
- **Fast**: big level archives are rebuilt in seconds, archives that would come out the same are skipped, and clicks while busy are **queued**.
- **Update Mod** swaps an installed mod for its new version in one quick step, keeping its place and on/off state.
- **Tabs for Weapons, Vehicles, Assets, Campaign, Multiplayer and Unused content**, next to Game Files, Search and Mods.
- **Weapon List**: every weapon with its name, class, unlock and levels, compared across Bad Company 1, Bad Company 2 and 1943.
- **Find Unused Content**: a report of files nothing refers to and references to files that aren't there, for hunting cut content in Bad Company 2 and the Bad Company 1 PC recomp.
- **Create** shareable mod packages, and **Export for Mod Loader** so people who use Heico's Mod Loader can install them too.
- **Check a Map**: which objects on a map have no files, are switched off there, and where the game has them.
- **Game Settings**: resolution, VSync, FOV, DirectX version and every graphics option, with a backup of `settings.ini`.
- **Play Game**, Light/Dark/Match Windows themes, and **updates itself** from this page's releases.

## Install
**Easiest:** download `Bad_Company_Workbench_x_Windows.zip` from [Releases](https://github.com/BCWorkbench/bad-company-workbench/releases/latest), unzip it anywhere and run `Bad Company Workbench.exe`. No Python needed.

> **Windows Defender may flag version 0.51.3** (`Trojan:Script/Wacatac.B!ml`). We believe this is a false alarm: the `!ml` means it is a guess by machine learning, and small unsigned Python programs get it often. We reported it to Microsoft on December 30, 2026 and are waiting for their answer.
>
> You don't have to take our word for it:
> - VirusTotal, December 30, 2026: [0 of 55 engines](https://www.virustotal.com/gui/file/3aded3749621859989c2cda12c2fad9937d8271dc60e17bce7beb09a067d5249) flagged the Windows zip (a few others ran out of time). The program file on its own, `Bad Company Workbench.exe`, is flagged by [4 of 70](https://www.virustotal.com/gui/file/3c95d8028c6b30a892d39ab55f4ab688662c217c717ce61a2849b7b13b5db4cf): Microsoft, Skyhigh, SecureAge and Arctic Wolf. The names they give are general ones, none names a known piece of malware.
> - GitHub builds the program from the source on this page. `Bad Company Workbench.exe` 0.51.3 has the SHA-256 `3c95d8028c6b30a892d39ab55f4ab688662c217c717ce61a2849b7b13b5db4cf`; a file with another checksum is not ours.
>
> Not comfortable with it? Wait for Microsoft's answer, or read the source and use the Python version below. Please don't turn your antivirus off for Workbench.

**Or with Python:**
1. Python 2.7 (the one the BFBC2 Toolkit uses) or Python 3. Online updates work on any 2.7 build (older ones use Windows' own curl).
2. Download `Bad_Company_Workbench_x.zip` from [Releases](https://github.com/BCWorkbench/bad-company-workbench/releases/latest) and unzip it anywhere.
3. Double-click `BCWorkbench.pyw`, then **Open Game Folder**.

**New here?** [Step by step: eight short lessons](docs/HOW_TO.md)

See [README.txt](README.txt) for the full guide and [CHANGELOG.md](CHANGELOG.md) for what changed.

## Credits and license
GNU GPL v3. Archive and dbx formats as documented by Frankelstner; feature set modeled on the BFBC2 Toolkit and BFBC2 Mod Loader by Heico.

**Offline matches with bots are a work in progress.** Expect rough edges, and please report problems [here](https://github.com/BCWorkbench/bad-company-workbench/issues), not to the people whose work it builds on. If you made something it uses and want it changed or taken out, open an issue and it will be done.

Private Match works with programs and maps by others, downloaded from their own pages: the MASE emulator by Zapeth, bot maps by Napisal, Diesel and nemo, and [Project Phoenix](https://github.com/sumemailadress-eng/Battlefield-Bad-Company-2-bot-mod---Project-Phoenix) by sumemailadress-eng (PolyForm Noncommercial license). The folder `fbwb/arizona` holds Arizona, our changed copy of one Project Phoenix file; it stays under that license (noncommercial use only), not the GPL. So does the bots' map data in `packs`.

A fan project, not affiliated with or endorsed by Electronic Arts or DICE. Battlefield and Bad Company are trademarks of Electronic Arts Inc.
