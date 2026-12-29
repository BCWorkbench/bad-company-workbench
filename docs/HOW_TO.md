# Bad Company Workbench: step by step

Eight short lessons, one thing each. Every lesson also works as the script for a short video: **Do** is what you click, **Say** is what to explain while you do it.

You need your own copy of Battlefield: Bad Company 2 on PC. Buttons are written in **bold**.

## 1. Your first mod
**Do**
1. Download the newest `..._Windows.zip` from [Releases](https://github.com/BCWorkbench/bad-company-workbench/releases/latest) and unzip it into a folder of its own.
2. Start `Bad Company Workbench.exe`.
3. **Open Game Folder...** and pick the folder with `BFBC2Game.exe` in it. The first scan takes a moment.
4. On the **Mods** tab: **Install Mod...** and pick a mod's .zip. You can also drag the .zip onto the list.
5. **Play Game**.

**Say:** A mod swaps files inside the game's archives. Workbench keeps the original of every archive before it changes it.

## 2. Undo anything
**Do**
1. Untick a mod's box in the list: it is off, but stays in the list.
2. Select it and press **Delete** (the trash can): it is gone, and the original files come back.
3. **Restore Backups...** puts every changed archive back at once.

**Say:** Try things. You can always go back. The backups are in a folder next to your game folder, so do not delete that one.

## 3. Play offline with bots
**Do**
1. Open the **Multiplayer** tab, then **Private Match...**.
2. **Bots...**, and get the bots.
3. Choose a map, **Skill** and how many bots **Per team**.
4. **Play**, and in the game pick the server in the list.

**Say:** This is a server on your own PC, for playing at home. The bots are a work in progress and build on other people's work: the names are in the README.

## 4. Show the bots the way
**Do**
1. In Private Match, press **Bot Paths...** and choose the map.
2. Pick what to **Draw** (walking path, driving path, no-go area, sniper spot) and draw it on the map.
3. Tick **Where they got stuck** to see where help is needed.
4. Play. The bots read it within seconds, also during a match.

**Say:** Everything is saved at once, and **Undo** takes the last line back.

## 5. Change a number in a weapon
**Do**
1. Open the **Weapons** tab and find a weapon.
2. Select its `.dbx` file and press **Edit dbx...**.
3. Change one value, for example the size of the magazine. **Check Changes** tells you if something is wrong.
4. **Save as Mod...**, and install it when Workbench asks.

**Say:** Change one thing at a time, then test it in the campaign. Mods are for the campaign and your own offline server, not for online servers.

## 6. Swap a picture or a sound
**Do**
1. Type a name into **Find files** and press **Search**.
2. Select a picture and press **Save as PNG...** to look at it or paint on it.
3. Put a finished file of the same type in with **Replace Everywhere...**. For a sound there is **Replace with WAV...**.

**Say:** The game has many copies of the same file. Replace Everywhere changes all of them, and shows up in the Mods list so you can delete it again.

## 7. Share your mod
**Do**
1. **Create Mod Package...**, add your files, fill in name, author and version.
2. Install your own .zip once, as somebody else would.
3. **Export for Mod Loader...** if friends use the BFBC2 Mod Loader.

**Say:** Share only what you made. Ask before you use somebody's work, and say whose it is.

## 8. A map of your own
**Do**
1. A map package is a .zip that goes in with **Install Mod...**, like any mod. It becomes a new map and replaces none of the game's.
2. Before you move objects from one map to another, press **Check a Map...**. Choose whose objects, and on which map's archives.
3. Everything under "No files here" needs its files brought along. Everything under "Switched off on this map" is in a shared archive, but this map leaves it out. **Save List...** writes it down.

**Say:** A campaign mission loads `levels/sp_common`, a multiplayer map loads `levels/mp_common`. On top of that, every map leaves out shared files it does not need: its own archive has an empty entry of the type `*deleted*` for each of them. An object without its files has nothing to show, and the game may close. Example: Snowblind (`sp_04`) places 188 kinds of objects. On `mp_002`, 69 of them have no files and another 73 are switched off. The check does not look at shaders or inside the objects, so test in the game, too.
