## Bad Company Workbench 0.19.1

- **Mods**: a file aimed at one archive now replaces that archive's own copy even when the game spells its folder differently there (for example `Shaders` in the Package copy and `shaders` in Dist), instead of adding a second copy.

- **Mods can move files**: a mod package may hold `Remove/<archive path>.txt` (for example `Remove/levels/sp_01/level-00.txt`) listing files to take out of that archive, in both the Dist and Package copies. Together with a `... FbRB` folder this moves files from one archive to another. Uninstalling puts everything back as it was.

**Download:** `Bad_Company_Workbench_0.19.1_Windows.zip` (the .exe, no Python needed) or `Bad_Company_Workbench_0.19.1.zip` (Python version). Both appear here a few minutes after publishing.
