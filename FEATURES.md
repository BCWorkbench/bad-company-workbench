# Feature checklist

Goal: keep every feature of Heico's BFBC2 Toolkit 1.0.3 and BFBC2 Mod Loader, add what is missing,
and support Battlefield: Bad Company 1 in a later version.

## From BFBC2 Toolkit 1.0.3 (must keep)

| Area | Feature | Status |
|---|---|---|
| Games | Game profiles for BFBC2 PC, PS3, Xbox 360, BFBC2 Server; BFBC PS3/Xbox; BF1943 PS3/Xbox | v0.1: BFBC2 PC folder (no extraction needed) |
| Explorer | Data Explorer (all archives) | v0.1 (now also async/ and levels/) |
| Explorer | Mod Explorer | planned v0.2 |
| Archives | Extract fbrb / Archive fbrb | v0.1 extract; archive planned v0.2 |
| Mods | Create Mod (ModInfo.ini), Open Mod, Extract Mod (zip), Archive Mod (zip) | v0.3: Create Mod Package; open/extract of loose mod folders planned |
| Files | Export / Import / Open File Location / Restore original / Delete | v0.1 export + open location; rest v0.2 |
| Preview | Text editor for dbx (as XML), ini, txt; syntax highlight, line numbers, find & replace, font size | v0.1 read-only XML/text view with find; editing v0.3 |
| Preview | Texture preview (itexture/dds; DXT1/3/5, ARGB8888, mipmaps, resolution) | planned v0.3 |
| Preview | Heightmap preview (terrainheightfield <-> raw) | planned v0.3 |
| Preview | Video preview (binkmemory <-> bik) | planned v0.3 |
| Convert | itexture <-> dds, terrainheightfield <-> raw, binkmemory <-> bik, swfmovie, dbx <-> xml | dbx -> xml v0.1; rest v0.3 |
| Tools | File Converter window | planned v0.3 |
| Tools | File Porter (console ps3texture/xenontexture, terrain, water -> PC) | planned v0.4 |
| UI | Properties panel, Event Log | v0.1 |
| Settings | Python path, update check, editor options, show/hide panels, confirm before modifying archives | v0.1 partial |

## From BFBC2 Mod Loader (must keep)

- Install mods without modifying original game files (loads extra archives from package\mods)
- Loose and zipped mods with ModInfo.ini (name, summary, author, version, type mod/map, MapID, image, link)
- Map mods, mod packs, enable/disable, client and server
Status: v0.3 installs mod packages and BFBC2 Mod Loader-style folders by patching archives with backups; enable/disable added in v0.3.1; import from the Mod Loader's Mods folder and Play Game added in v0.4 (mod packs are ordinary mods and work). Map mods, load order and server support still to come.

## New (missing from both)

- Browse async\weapon, async\levels and levels\* archives (Heico's Data Explorer shows only Win32 root)
- Mesh files (skinnedmeshset, meshdata, ...) visible and exportable
- Search across every archive at once ("which archives contain RU_rgl_AEK971_Mesh?")
- Asset swap helper: replace a file in every archive that carries a copy, with automatic backups (done in v0.2: Replace Everywhere / Restore Backups)
- Mod install that covers async bundles, one-click uninstall (done in v0.3: Mods tab)
- Clearer UI wording
- Battlefield: Bad Company 1 support (later)
