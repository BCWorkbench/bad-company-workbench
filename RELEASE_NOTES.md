## Bad Company Workbench 0.51.8

New in 0.51.8: while a match gets ready, a small tank drives to a flag in the Private Match window, so you can see how far it is. Play cannot be pressed twice any more.

New in 0.51.7: a mod can bring whole new guns to matches against bots, not only changed values. Mod makers get three new tools for it (see the changelog).

New in 0.51.6: right-click the maps you play to put them on My Maps, one short list for the game's server browser. Up to 20 bots per team as an experiment.

New in 0.51.5: after you change mods, Private Match only looks again at what changed, so a match starts much faster, and the status line shows how far it is. A new tick in Advanced leaves Napisal's maps out of the game's list.

New in 0.51.4: Bad Company 2 is no longer taken for Battlefield 1943 when an added map has a name like Wake Island. Safer too: archives cannot put files outside the folder you extract to, and updates are checked against GitHub's checksum.

New in 0.51.3: newer map packages in your Downloads are offered above the Mods list, and Private Match shows a map's version.

New in 0.51.2: a map package can bring its own loading picture, and the map gets a real entry in the game's texts.

New in 0.51.1: a map package can bring the bots' survey of the ground along, so they know the map from the first minute. Drivers go round burning wrecks, and a bot that gets stuck next to a teammate's vehicle takes a free seat (Arizona 52; MrMagoo saw both).

Private Match, Advanced has a box for the tickets a match starts with (MrMagoo's idea).

New maps get a place of their own: a map package (.zip) goes in with Install Mod like any other mod, and no map of the game has to make way for it. Private Match lists it and gives it to your servers. A map can bring walking and driving paths for the bots along.

- **Check a Map...**: lists every object that stands on a map without its files. Some are in none of the archives the map loads; others are switched off, because every map leaves out shared files it does not need. Pick a second map to see how it would go there: of Snowblind's 188 kinds of objects, Valparaiso (mp_002) has 69 nowhere and switches off another 73. It only reads.
- **How to**: eight short step-by-step lessons for new users (MrMagoo's idea): https://github.com/BCWorkbench/bad-company-workbench/blob/main/docs/HOW_TO.md

Several maps can come in one package, and go in with one click (MrMagoo's idea).

Better bots for Rush: Arizona 52 (in the GitHub download). Attackers come in with a boat near the crate, Claude arms the crate while you man the boat's gun, Hard has normal numbers for both teams, and defenders hunt the tank or boat that keeps shelling their crate.

- **Quad bikes** are driven again after a helicopter was wrecked. The bots tried to fly them.
- **Attackers hold the crate** (MrMagoo's way to do it): once a crate is armed, three of them watch it from corners or upstairs, and grenades, mortars, rockets, tanks and boats all fire at it. Bots used to stop shooting at a crate the moment it was armed.
- **Mines** (MrMagoo's idea): in Rush half of the defending engineers lay anti-tank mines on the roads that tanks take, yours too, and leave the Carl Gustav at home.
- **The mounted grenade launcher is for Hard** (MrMagoo's idea): on Easy and Normal the bots leave it alone. You can always use it.

- **Two crates at once** (MrMagoo's idea): while one crate ticks, the attackers who don't guard it go for the other one.
- **Pistols and darts** (MrMagoo's ideas): with an empty gun and you in front of them, attackers draw the pistol instead of reloading; on Hard the defenders do too. Whoever was killed by a tank or a mounted gun comes back with a tracer dart until it is gone.
- **More to throw** (MrMagoo's idea): more grenades at an armed crate, and some medics and assaults bring an automatic shotgun to a crate inside a house.
- **Your sniper spots**: stand 20 seconds in a good place, in attack or in defense, and the bots remember it. They also know what you taught them on a map in every match now. It was missing in every other one.
- **The game's server list** (MrMagoo's idea) runs from A to Z, has shorter names, shows how many bots play, and leaves the squad modes out unless Workbench shows all modes.
- **The loading screen** shows the whole text. It stopped in the middle of the first line.
- **Kenny** joins the other team when it is not Christmas. He is not a good shot, and he is not lucky.
- **Winter on top** (MrMagoo's idea): the Christmas tank is packed up until next December. Until spring a tank in winter paint drives through the White Pass and fires supply crates. Click them. The x hides it all, as before.

In our tests without a human (on Easy) about one charge in three now blows up the crate, up from one in eight.

### Also in 0.50.0
Attackers have a real chance in Rush now, and the bots fly the UAV (the bot parts are in Arizona 42, so the GitHub download).

- **Attackers push harder** (MrMagoo's ideas): they come in waves of up to five, all go for the crate that is weaker, and wear body armor. Their tanks, helicopter and drone take more hits too.
- **Fairer defenders** (MrMagoo's ideas): defending bots fire the mounted grenade launcher half as often and come back a little later. They spread out by class: snipers on roofs and towers, assault and medics in houses, engineers at guns and vehicles.
- **Tanks get used**: bots far away used to reserve a tank they never reached, and it stood empty at the base for minutes. Tanks at a good spot now shell the crate, and drive the roads you drove.
- **The UAV has a pilot** (MrMagoo's idea): an attacking bot flies it, goes for what a tracer dart sticks to, then aircraft, anti-aircraft guns and vehicles. Walk up to its station and he leaves it to you.
- **C4 and knives** (MrMagoo's ideas): some recons carry C4 for parked tanks and as a trap near their crate, and bots use the knife up close.
- **LilTankTaker** joins your squad together with Mr. Magoo: she takes the nearest free tank, and with the last tickets she steals one from the enemy.
- **Rockets land where they should**: launchers use the game's own speeds, and engineers wait for the lock on a tracer dart.
- **More tickets, by difficulty**: the attackers' extra tickets are 50 on Easy, 25 on Normal and none on Hard. Any other number in the Bot Tuner is used as it is.
- **The bots box shows which Arizona you play with**, and the loading screen says "Bots by Workbench" with news and a tip.

The bots are still a work in progress. In our tests on Oasis without a human the attackers now take two or three of the eight crates in half an hour (on Easy); a good player makes the difference.

### Also in 0.49.0
Tanks, boats, helicopters and mounted guns: almost all of this comes from MrMagoo's notes while he played Oasis (the bot parts are in Arizona 33, so the GitHub download).

- **More time to attack** (MrMagoo's idea): attackers in Rush get 25 more tickets at every base. The Bot Tuner has the number; 0 is the game's own count.
- **Mounted guns are no longer the end of every attack**: they made more than half of the defenders' kills in one of our tests. Snipers, mortars, rockets, tanks and boats go for them first, gunners aim less perfectly, and a badly hurt gunner leaves his gun for cover.
- **Tanks hit, and tanks are used**: every T-90 fired 20 degrees beside its target. Gunners now watch where their shell lands and correct. An empty tank at a base gets the next free man, on both sides, and crews drive on to the next base.
- **Boats** know how deep the water is: they follow the channel, slow down for bends, park near the crate, and their grenade gun shells it. They remember where they ran aground.
- **Helicopters** attack instead of hovering at the edge of the map, go for anti-aircraft guns first, land when they are hurt, get repaired and take off again. They still do not live long.
- **Engineers repair**, up close and on the side away from the enemy. Ask for repairs, a medic or ammo in the game's chat menu, and somebody close comes.
- **Claude with rockets** (MrMagoo's idea): carry the tracer dart, and he comes as an engineer and fires at what you tag, crates too. He gets out to repair your tank when you stop.
- **They learn from you**: places where you get kills or damage a crate are remembered, and bots use them.
- **Houses come down on their crate**: rockets and tanks bring its building down. Hand grenades and reloaded rockets really get fired now.
- **Choose your bots** (MrMagoo's idea): "Bots..." on the Multiplayer window lists the last versions of Arizona, and gets new ones by itself if you tick the box.
- **The loading screen** has a tip or some news about the bots in its empty spot (MrMagoo's idea).
- **Presents**: one of them goes off.

### Also in 0.48.0
Crates can now be shot down, and the bots get their own updates (the bot parts are in Arizona, so the GitHub download).

- **Blasts hurt M-COMs** (MrMagoo's idea): the game's damage table has a zero there. Rockets, grenades, mortars, tank shells and C4 now count like on a player: more the closer they land, a third behind a wall, nothing from the crate's own side. It is 35% of what a player would take; the Bot Tuner has it from 0 (as in the original game) to 100.
- **Finishing a crate** (MrMagoo's idea): when the attackers run out of tickets, or a crate has little health left, bots with rockets and tanks fire at it from farther away.
- **No shots wasted** on steel containers, concrete and stone, which nothing breaks.
- **New bots without a new Workbench** (MrMagoo's idea): "Bots..." on the Multiplayer window gets a newer Arizona by itself. The button says "New Bots!" when there is one. Test versions are there too if you tick the box.
- **A crash fixed**: in rare cases the bots read a wrong address and the server closed.

### Also in 0.47.0
This one is about crates, tanks and the first half minute (the bot parts are in Arizona, so the GitHub download).

- **What hurts an M-COM, measured**: no rocket, grenade or mortar blast does, at any distance, only a direct hit, C4, or its building coming down. So rockets and tanks now all shoot at **the same piece of wall** until it is gone, then at the next one, and mortars are kept for defenders in the open.
- **Fast ones first** (MrMagoo's idea): at the start of a round quads leave first, then cars, then tanks, so nobody blocks the tanks' way.
- **The Bot Tuner works during a match**: Save, and the bots change within seconds.
- **Mods and Multiplayer are the first two tabs**, and Workbench opens on Mods (MrMagoo's idea).
- **Mods in your Downloads**: a downloaded mod that is not installed yet shows up in a bar on the Mods tab, with Install It. "Install Mod..." opens in Downloads.

### Also in 0.46.0
Almost all of this comes from MrMagoo's notes while he played (Arizona, so the GitHub download). In our last test on Harvest Day the attacking bots blew up both crates of the first base without a human, in seven minutes.

- **Attackers come from more sides**: nobody runs up the middle in a base's first minute, and flanks are used on short distances too (at Harvest Day's last base everybody came through one gap). Some take **the back door**, along the edge of the combat zone and in behind the crate, more of them the longer a base holds.
- **A second wave**: one group waits up to 50 seconds for a tank in position or a hidden sniper, and deploys then.
- **Your camp is their spawn point**: stay 45 seconds on foot in one place 40 to 170 meters from a crate, and the bots remember it and the way you took. Snipers go there, shoot from there, and their squad deploys there. MrMagoo's hill on Harvest Day is included. At the start the quads are for the snipers.
- **Safe squad spawns first**: attackers always deploy with a squadmate who has no enemy near him and saves them 90 meters.
- **Defenders use the machine guns and rocket launchers** near their crates, up to three men, and **their tanks stand in front of the crate**, not beside it.
- **Tanks think again**: 25 seconds of shelling without a kill, and they move. A tank that stands for no reason forgets its plan after 40 seconds; its driver leaves it after 80.
- **The second man takes the tank**: when two attackers are at a base, one takes an empty tank nearby to cover the other. Only tanks are stolen, no quads.
- **Engineers ride along** in a tank and get out to repair it. Riders jump off a quad as soon as they see an enemy.
- **Mr. Magoo always drives**: he could end up on the gun with Claude at the wheel, each waiting for the other. He also gets in faster.
- **New presents** in the snow.

### Also in 0.45.0
- **A bot that plays like you** (MrMagoo's idea; Arizona, so the GitHub download): switch "A bot that plays like you" on in the Bot Tuner, and Mr. Magoo takes John Hargelid's place in your squad. He starts in a tank, drives to your tank posts, takes the ways you took to a crate (every run on which you arm one is remembered) and arms it himself. While you are dead or stand still for 40 seconds, Claude follows him, so you can watch the squad.
- **Tanks stay crewed between two bases**: for the 40 seconds in which the next base opens, every bot got out of his tank.
- **Drawn roads only when they lead there**: tanks drove short pieces of saved roads to and fro behind Harvest Day's first base. In our tests they now reach the post across the river without a detour.
- **Tanks at a post find more to shoot at**: any wall of the base, not only those next to the crate. A post with nothing in view is left alone for 90 seconds.
- **The game's server list is short again**: one line for each Rush map. "Your side in Rush" under Advanced goes for the list too, and "Ask in the list" brings back the two lines (attack) and (defend).
- The log's "squad:" lines say what a driver is doing.

### Also in 0.44.0
- **Harvest Day: bots play every base now** (Arizona, so the GitHub download): once the first base had fallen, both teams went for the LAST one. The game leaves two switches on there that look like an armed crate, and nobody gets into a tank for an armed crate. In MrMagoo's match no bot drove one for ten minutes. Now they follow stage by stage and take the tanks at the new base.
- **Tank posts** (MrMagoo's idea): tanks drive to a good firing position and shell the base from there. Harvest Day comes with his six, across the river and along both sides. Bots learn new ones on any Rush map from you: stand still in a tank for 20 seconds with a crate 40 to 200 meters away.
- **Real clan tags** (MrMagoo's idea): [DICE], [MEDIC] and the others stand before the name, where the game puts clan tags. Yours said "Invalid"; type your own under Advanced, or leave it empty.
- **Two regular squadmates**: John Hargelid (engineer) and Paige Turret (assault) are always in your squad, beside Claude. The log notes every ten seconds where the three are and what they do.
- **Unlimited ammo is for your side**: enemy bots carry five rockets or 40 mm grenades and two hand grenades, and get one more every 40 seconds. Before, they had no end of them too.
- **Bots come back after 10 to 12 seconds**, not 6 to 8 (Bot Tuner, "Seconds until they come back"). If you changed that setting, yours stays.
- **The right map for the mode**: Harvest Day as Conquest with the mode set to Rush started some other map, because Rush is a map file of its own. Workbench picks that one now.
- "Go straight into the match" is gone: the game's launch option for it did nothing.

### Also in 0.43.0
- **Attack or defend: you choose** (MrMagoo's idea): in the game's own server list, every Rush map now has two lines, "(attack)" and "(defend)". Pick one, and the server puts you on that side when you come in, and again when a new round starts. In between you can still change sides in the game. For a single map, the choice is in Private Match under Advanced: "Your side in Rush". Maps with their own bots have one line as before.

### Also in 0.42.0
- **Rush attackers finish the job** (Arizona, so the GitHub download): in one test match they came within 18 meters of a crate 27 times, stayed 20 seconds on average, and never armed it. Some stood right beside the crate that was not "theirs", the others were busy shooting. Now the nearest one takes the crate in front of him and goes through with it, while the rest cover him. In five test matches on three maps they armed six times and five crates were destroyed, on Isla Inocentes both of the first stage.
- **Arming in secret** (MrMagoo's idea): the hidden recon arms the crate himself when it is close and nobody is near.
- A crate a bot had just armed counted as not armed for a second, so he started again.

### Also in 0.41.1
- **A match no longer freezes behind the screen**: the server is a developers' build, and one of its own checks could open a window that waits for a click, behind the full-screen game. The match stood still and the game lost it. MrMagoo's last match ended that way. The switch against it had no effect with some server folders because of a stray quotation mark in their start file; now it works, and the bots (GitHub download) switch those checks off too.
- **Wedged bots get free** (Arizona): of 178 bots that hung somewhere, 136 were "sliding", a state of the game in which their steps do not count. They get a push after a second now, not after six.
- **High fences are cut at once**: bots tried to jump fences as high as their chest, up to six times, before they took the knife.
- **Roads stay open**: when a vehicle got stuck, or took a tank in front of it for a step, that piece of road was crossed out for the rest of the match. It is open again after 90 seconds, and a vehicle is never taken for a step.
- **Squad spawns look for the weak spot** (MrMagoo's idea): bots deploy with the squadmate who has the fewest enemies around him and is nearest to the crate, and attackers in Rush do it more often.

### Also in 0.41.0
- **Squad spawns** (Arizona, so the GitHub download; please test): bots deploy beside a squadmate who is nearer to the fight, as players do, with the game's own function. One who got stuck comes back that way too. **Claude deploys with you**, also into a free seat of your vehicle.
- **A hidden recon opens the door** (Rush): one recon of an attacking squad goes round the outside to a spot near the crate where he is not seen, lies low and holds his fire, and his squad deploys there. In our tests most were found before their squad came.
- **Crates are shot at**: engineers fire rockets and assault soldiers 40 mm grenades at a crate they see, and recons call **mortar strikes** on it, one a minute. From 20 meters on they go and arm it. A tank whose shells do not get through tries another spot.
- **Rush is fairer**: defenders see 20% less far and less to the side. In MrMagoo's round attackers had 33 kills for 87 deaths; in our last test match it was 29 for 38, and they armed and destroyed a crate.
- **Bot Tuner**: "Squad spawns" and "Rush: how far defenders see" can be changed.
- **Bot Paths shows where the map ends**: red dashes mark the border of the combat zone, on all of the game's own maps. Roads outside it are left out. A driving path that ran outside on Harvest Day is gone from the paths that come with Workbench.
- **Private Match is tidy**: Advanced has three groups now (Match, Server, More), everything lines up, and it uses the whole height. On small screens it takes the place of the map list.

### Also in 0.40.0
- **Fences no longer stop attackers** (Arizona, so the GitHub download): the red dots on Harvest Day were not bushes but a long waist-high fence. A bot once got past it by stepping aside, all others learned that, and walked up and down in front of it instead of jumping. A learned side-step now counts only where something solid is in the way.
- **Rush: three routes, and the best one wins** (MrMagoo's plan): attackers try left, middle and right, the sides along a road if there is one. How near they get to the crate is counted, and most of the team then takes the best route. The log shows it ("lanes:").
- **Siege**: a tank that cannot see the crate shells the walls around it, from up to 260 m. When a crate is armed, attackers push past it into the base instead of standing around it.
- **Claude keeps up**: following you, he could run in circles 130 m behind for two minutes. He no longer should, and any bot that circles for 30 seconds unseen comes in anew.
- **Gunners find their aim faster** (please test): the gun is tried in a rhythm, also while the tank drives and the driver aims. In our tests most were ready in about 4 seconds. Claude does not need you to stop for it.
- **Roads in Bot Paths**: the level's own roads are drawn on the map, so you can trace the best ones.
- **Your way to the crate** is also written down when you begin to arm it.
- **Mods on your own server**: Workbench now also carries over which shot a weapon fires. Mods like Explosive Shells need that.
- **Names and tags**: the makers of the game wear [DICE], and there are new names. Say hello to Napoleon Blownapart.

### Also in 0.39.0
- **Tanks leave the base** (Arizona, so the GitHub download): one crew's route could take the planner 20 seconds, and all the others waited behind it, up to 44. On Harvest Day Rush they stood at the base ("milling"). They drive out now.
- **Tanks fight more**: with two tanks of the same type, one tested its turret again every 5 seconds and did not move or shoot meanwhile. Now it tests once. Machine guns fire at soldiers from farther and for longer. A tank with nobody to shoot at shells the enemy's crate, one with nothing to do at its own drives to the fight, and near its own crate it spares the houses. Empty enemy tanks are repaired and stolen.
- **Claude shoots from your tank** (please test): he sat next to the gun, or at one the bots had given up on. He gets the gun now, and it is tried again.
- **Rush attackers fan out**: every team of four takes its own lane, on wide maps far out to the sides. Harvest Day Rush comes with the roads, paths and sniper spots MrMagoo drew.
- **Mikael Hedberg is a head hunter**: he goes after somebody a teammate sees, best one who is alone, to a spot beside or behind him, and leaves it when he is hurt. In four test matches bots that play like this made 172 kills for 147 deaths, the others 147 for 172.
- **Your way to the crate**: when you arm a crate or take a flag, the way you took is written down and goes to Claude with the match log, if you send those.
- **Body armor** (new, please test): Private Match, Advanced, Health. Half of every hit comes back. And the bots' damage in the Bot Tuner works below 1 now; Easygoing never made it easier.
- **Bots with rockets stop for tanks** instead of walking past. Rocket launchers on a stand need their time to reload, also with unlimited ammo. Low fences are jumped, not knifed. Quads drive up to the crate. No ammo boxes at a tank's tracks.
- **Private Match is wider**: Advanced opens beside the map list, not on top of it.
- **No more idle kick**: watch from the spawn screen as long as you like.
- **Click the tank** on the Christmas strip: it fires a present. There are new ones. And some bots have new names.

### Also in 0.38.0
- **Bots really use tanks now** (Arizona, so the GitHub download): a crew got in, asked for a route and waited a whole minute for an answer that never came, then got out again. It happened 19 times in one match. Each driver asked two questions in turn and the second one deleted the first. In our test matches it went from 10 to 0 on Panama Canal, and tanks and jeeps shoot at each other more often.
- **Tank battle** (new, please test): Private Match, Bot Tuner, start from **Tank battle**. Everybody who can takes a vehicle. Best with few bots (6 to 8 a team) on a big map such as Harvest Day.
- **Claude rides in your tank** (new, please test): an old rule threw him out of every seat but the first gun, so he jumped in and out. Now he stays, and takes the gun (a bot sitting there makes room). If you take the gun, he drives. He may ask you to stop for a few seconds: he has to find out how that gun turns.
- **On hard, your tank is hunted**: up to four engineers with rockets come for it, and the other team mans its own tanks from further away.
- **Points for flags**: bots only got points for kills, so their scores were low. Now those who stand at a flag when it is taken get as many as for a kill.
- **Out of the water**: swimmers chose the same wall again and again (Oasis at Roadside, Panama Canal). A bank nobody gets out at is crossed off for everybody, and they look whether something is in the way first.
- **Ammo**: bots fetch ammo when they run low, not only when they are out, do not wait in a crowd at a box, and assault soldiers put a box down near the spawn.
- **Bot Paths shows the right letters**: the two bases counted as A and B, so every flag was two letters off. Bases say Base now, and the crates in Rush 1A, 1B, 2A...
- **Server List Fix 1.3** (please test): the search that starts by itself still looked for favourites only on the online servers, although we said in 0.37.0 it did not. It does the same as the Refresh button now. Workbench offers the update when you press Play.

### Also in 0.37.1
- **The bots know Napisal's maps**: all 13 of his maps that have no bots of their own are surveyed already, so the laggy first round is gone. Workbench gets the new map data (20 MB) once, when you press Play. In our test matches they played well on Cao Son Temple, fairly on Sangre del Toro and Snow Blind. On most of the others they hardly get from flag to flag yet: those maps are made for planes and boats, or have ground the bots cannot cross.

### Also in 0.37.0
- **Every map in one list** (new, please test): Private Match, **Every map** puts the normal maps, the Vietnam maps and Napisal's maps (the ones you installed) into the game's own server list together. Pick any of them, one after the other, without going back to Workbench. A normal or Vietnam map takes about 3 seconds, one of Napisal's about 6, because Workbench changes to his server for it and back again. The game's Vietnam menu shows only the Vietnam maps.
- **The list is sorted** by map, then type.
- **Server List Fix 1.2**: the server you chose stays orange, also after the mouse went over it. The colors are bright now, the text can be read. A double click may take half a second (the game wanted it in a quarter). And the search that starts by itself waits until the filter boxes are filled in; on the online servers 1.1 would have listed only favourites. Workbench offers the update when you press Play.
- **Send to Claude** in Bot Paths: sends what you drew.
- **Merry Christmas!** Until January 2 there is snow on top of Workbench, and a tank that loses presents. Click them. **Santa Claus** plays on the other team in matches with bots (GitHub download). He is a poor shot and talks a lot, and his dog tag is gold. The x or App Settings switches it all off.

### Also in 0.36.1
- **Server List Fix, repaired** (please test): the first version did nothing you could see. It now searches when you open the list (before, only when you clicked another tab), and the server you chose is really orange. The game itself tries to color a layer that does not exist, which is why it never stood out. Workbench offers the update when you press Play.
- **Bots leave the planes alone**: they took the Corsair and the Zero on Napisal's maps for cars, looked for a road, got out and got in again. Landing craft count as boats now.
- **No more stranded bots**: a base with no way out on foot is remembered, and the team deploys somewhere else (Patrick Bach sat on an airfield 800 meters from everything).

### Also in 0.36.0
- **Bot Paths** (new, please test): a map from above, made of what the bots know, to draw on. Show soldiers where to walk and vehicles where to drive, mark no-go areas and sniper spots. A red cross on your line means something is in the way there. It also shows the bots' own routes and where they keep getting stuck. Everything is saved at once, and the bots read it within seconds, also during a match (Private Match, **Bot Paths...**; needs Arizona, so the GitHub download).
- **A bot alone gets out of trouble**: a place where bots keep getting stuck was closed for a while, but only when two of them had been there. One on his own could stand there all match; Claude too.
- **Head room**: between leaning walls there was room at the knee and the chest but not for the head. The bots go round such places now if they can (in our tests that evens out: better on some maps, not on others).

### Also in 0.35.2
- **Workbench asks about the Server List Fix** when you press Play for the first time (auto search, clearer colors). It was a button in Advanced only, and nothing told you it had to be clicked.

### Also in 0.35.1
- **Pick the maps you want** of Napisal's 23 (Private Match, Advanced, **Napisal's Maps...**), instead of all or nothing: one map takes 0.1 to 2.2 GB, all of them 8.3 GB. The window shows what your choice needs and what is free. Tick more or untick some whenever you like.

### Also in 0.35.0
- **Napisal's maps in your game** (new, please test): Private Match, Advanced, **Napisal's Maps...** adds the 23 maps of his BBC2 ModPack v5 next to the maps you have. It reads your own copy of the pack (the .exe and the .nsisbin) without running it, adds his entries to the game's lists instead of replacing the lists, and takes everything out again with the same button. Needs 9 GB. All credit for the maps goes to Napisal.
- **Your dog tags in the game** (new, please test): what you collect from the bots is written the way the game keeps dog tags, so it should show on the game's own Dog Tags page, in bronze, silver or gold by the rank of the bot. The record in Workbench stays.

### Also in 0.34.1
- **Dog tags** (Arizona, so the GitHub download): a record of everyone you knifed and everyone who knifed you, in offline matches with bots. Private Match, **Dog Tags...** shows the collection. The bots have something to say about it too.
- **Claude hears you now**: in 0.34.0 the chat orders never reached him. And you don't have to type any more, the spot key (Q) does it: look at him to make him stay or follow, at a flag or a crate to send him there (he comes back once it is yours), or press it twice quickly to call him.
- **Bots use the knife properly**: they swung it from 3 meters, where it only cuts the air, instead of shooting. They wait until they are close enough.
- **Server List Fix** (Private Match, Advanced): the game's multiplayer server list searches by itself when you open it, the chosen server is orange and the one under the mouse yellow, instead of white on cream. Workbench makes this small mod from your own menu file.

### Also in 0.34.0
- **Bots crouch** (Arizona, so the GitHub download). They never did: the server only keeps a soldier down while the button is held, and the bots tapped it. They crouch now for longer shots, behind cover and under low beams.
- **They use cover**: badly hurt or out of ammo, they get down behind something low close by, come up to shoot over it and go down again.
- **They shoot back**: a bot that gets hit turns to the one who fired, and tells the teammates near it. Now and then they keep firing where an enemy ducked away.
- **You can't duck under their fire any more**: they aimed 1.3 meters above your feet even when you crouched, so over your head. They aim at what they see now.
- **Claude in your squad** (new, please test): a medic who joins your squad if there is room, stays behind you and rides along. He takes orders with the spot key or in the chat ("claude follow me", "claude stay here", "claude go", "claude attack A"). He can be switched off in the Bot Tuner.
- **Mikael Hedberg, the best bot** (new, please test): named after one of the AI programmers of Bad Company 1 and 2, as a tribute. He plays in about one match in three, on either side, in the upgraded soldier's outfit if the map has it. The Bot Tuner sets how often.

### Also in 0.33.9
- **Bots find the stairs** (Arizona, so the GitHub download): a flight of stairs with a landing, or with room under it, was not seen as a way up, so upper floors could not be reached and the bots piled up at the foot of the stairs (White Pass Rush: crate A). 35 to 55 staircases were missing on each map we checked.
- **No more walking into slits**: a gap beside a wall or window counted as a doorway when one thin line went through. It has to take the shoulders now.
- **Defusing works**: the bot at the armed crate only holds the button; it no longer shoots, rushes someone with the knife or walks off. We watched a complete one.
- **Rush defenders spread out**: they all stood within 5 meters of the crate, so one mortar shell got half the team. Two stay with it, the others spread 12 to 30 meters around it.

### Also in 0.33.8
- **AZ vs PHX** (Private Match, Advanced, Bots): one team plays as Arizona, the other with our changes switched off, so like Project Phoenix. The score shows in the window and in the event log; the teams change sides every match. The other team is still our file, not the author's own program.
- **Less lag** (Arizona, so the GitHub download): every bot checked every vehicle and every mounted gun on the map at every step of the server. It asks four times a second now, which is plenty.
- **Bots bunch up less**: they aimed for places in a straight line over ledges and low walls and took gaps too narrow for their shoulders, got stuck, and planned the same way again. And when a whole group stood before a wall, nobody reported it. All three are fixed, on every map.
- **A mix of players**: a few excellent bots a side, many in the middle, some beginners; more of the good ones on Hard.
- **Grudges**: a bot that was knifed, sniped from afar or killed by the same player three times may go after that player, to where it was shot from.
- **Quads are for getting there**: the rider gets off at the flag and when he is shot at.
- **Defusing in Rush** (please test): defenders reached the armed crate, but pushed each other away and started over until it blew up. One defuses now, the others guard around it, and once the fuse has burned for 10 seconds defusing goes before shooting. We could not watch a complete one yet.
- The bots' log says what takes the time on your PC (the "looks:" line).

### Also in 0.33.7
- **A server crash after changing maps is fixed.** When you picked another map in the game's server list, the bots could use a list of the map before; the server crashed and the game hung.
- **Bots find their way much faster** (Arizona, so the GitHub download). They waited 3 to 7 seconds for every route and ran in circles meanwhile, because vehicles went first and many routes were to places nobody can reach. It takes about a tenth of a second now.
- **Bots cut through fences and doors** with the knife instead of taking them for walls, and remember where on each map.
- **Bots leave a flag that is as good as taken**: two or three stay, the others go on to the next.
- **Match Rules** (Private Match, Advanced): friendly fire, hardcore, crosshair, minimap, spotting, kill cam and the outside view in vehicles, with ready-made sets. They can change during a match.

### Also in 0.33.6
- **Your mods count in offline matches by default.** The option (Private Match, Advanced) was easy to miss, and nothing told you it was off. The event log now says which guns the server got new values for, or that your mods don't count. View-distance settings are no longer handed over; the server has no use for them.
- **Some bots are named after people who made Bad Company 1 and 2** (Arizona, so the GitHub download): a small tribute, on both teams.

### Also in 0.33.5
- **Your mods count in offline matches** (new, please test): tick **My mods count in matches** under Private Match, Advanced. The server counts the bullets and the damage itself, from its own files, so a bigger magazine in your game alone did nothing. Workbench now gives the server the numbers your installed mods change in multiplayer (magazines, damage, fire rate...). Bots with the same gun get them too. The server's own files are kept and put back when you untick it.
  - Only numbers and simple settings go to the server. Mods made for the campaign only still count in the campaign only.

### Also in 0.33.4
- **Private Match saves every option as soon as you change it.** Until now they were only saved when you pressed Play, so closing the window lost them.
- The event log says whose bots are playing.

### Also in 0.33.3
- **The server and emulator windows start minimized**, and don't jump in front of what you are doing.
- **Smoother matches with many bots**: with 15 a team the bots needed more time than the server has, so the game pulled you back. In our tests they need about half as much now, and they take it easier when the server gets busy.
- **Arizona, our version of the bots, is only on GitHub**: the download on Nexus Mods plays with the original Project Phoenix bots by sumemailadress-eng, from his own page.

### Also in 0.33.2
- **Offline matches with bots are marked as work in progress**, in the window and the readme.
- **Private Match on small screens**: with Advanced open, the lowest options (such as sending the logs) were cut off. The map list gets shorter instead.
- **Test scripts keep the PC awake**, so the bots can really practise all night, and the logs tick is in that window too.

### Also in 0.33.1
- **Joining a map from the big list works**: the map changed, but the game then waited in vain and gave an error. The game and the server knew the match under different numbers; the server is now told the right one just before you join.

### Also in 0.33.0
- **Every map in the game's own server browser**: choose **All normal maps** (41) or **All Vietnam maps** (20) at the top of the Private Match list, press Play, open the server list in the game and join any map in any mode. One server runs; it changes to the map you pick in a few seconds, with bots. Napisal's own maps get the same once you have the client pack.
- **Faster bots**: Arizona needs much less of the server's time, so matches with many bots run smoother.
- **Bots that stood still**: on Arica Harbor and other maps some bots stood in their base for minutes. Fixed. At the start of a round, nine in ten now run to the nearest flag (Bot Tuner: Opening rush).
- **The bots know all 61 maps**, Vietnam included: no more learning first. (10 MB, downloaded once.)
- **Vietnam maps work**: the server was started in the wrong mode for them and ran another map instead.
- **The server's admin port answers**: map restarts and round ends in test scripts work now, and on Napisal's bot maps Workbench keeps you off the bots' team.
- **Quit the game and the server and emulator close too** (Advanced).
- **Send logs after each match** (Advanced, only for those with a private research archive). Ticking it sends a test file straight away.
- **Bots practise all night**: a new test script where only the server and the bots run, map after map, until you press Stop.
- The server no longer stops at an error box in the middle of a match.

### Also in 0.32.0
- **Meet Arizona, our own version of the bots**: the Claude/Magoo tag team version of Project Phoenix by sumemailadress-eng (where else would a phoenix live?). At the start of a round most bots run to the nearest flag, fewer to the next one, and so on, like real players. New and not yet tried in many matches; the original is one tick away under Advanced.
- **The bots already know seven Conquest maps**: Panama Canal, Arica Harbor, Atacama Desert, Port Valdez, White Pass, Laguna Presa and Nelson Bay need no learning any more, and nine other maps are partly done. The map data comes from Project Phoenix's own 3.0 release (5 MB, downloaded once).
- **Bot Tuner** (the **Tune...** button in Private Match): how sharp the bots aim, how hard they hit, how quickly they come back, how many guard flags, whether they drive and fly, and more. With ready-made sets such as Easygoing, Tough and On foot.
- **Test scripts** (under Advanced): Workbench plays maps one after another by itself and reports whether the game or the server crashed, a quick way to test a mod offline. It uses the text format of DICE's own test scripts, and lists the multiplayer one that is in your server's files. (Their single-player scripts can't work: the released game has no way in for them.) The report also says what the bots did: where they ran first, flags taken, how many got stuck.
- **Teach the bots every map**: a ready-made script that lets them learn all maps unattended.
- **Report a Problem** (next to the event log): shows what a report would contain, with your Windows name, player name and match password taken out, copies it and opens the GitHub issues page. Workbench itself sends nothing.

- **Extras in Private Match** (under Advanced): **unlimited ammo**, **instant respawn**, and DICE's **god mode** (no damage) and **Jesus mode** (hits hurt but never kill). They may count for the bots too.
- **Go straight into the match** (under Advanced, off by default): uses a launch option hidden in the game to skip the server list. New and not tried much yet.

### Also in 0.30.0
- **No more sign-in screen in Private Match**: the game signs in by itself with the player name you typed in Workbench. The login your game remembers for online play is put back when the match ends. (The password is under Advanced if you ever need it.)
- **Bots go for every flag**: with small teams they now move in groups of two instead of four, so flags are no longer left alone.
- **Private Match: the bots learn a map before you play.** While Project Phoenix's bots learn a new map, the server can't keep up and the game keeps pulling you back. Press Play on a map they don't know and Workbench offers to let them learn it first (about 4 minutes, once per map); your match then starts by itself.
- **Smoother matches**: 8 bots a team by default instead of 15, and the server gets priority over other programs.

### Also in 0.29.0
- **Private Match is much simpler**: one list with every map you can play. Choose a map, press **Play**. Workbench finds the servers on your PC and drives by itself (a USB drive too), picks the right one for the map, and adds the bots.
  - No server yet? **Download It** gets the full one from its author's page (or your research archive), checks it and unpacks it.
  - Maps your game does not have yet are grey ("needs the client pack").
  - The server is always called **Workbench Private Match** in the game, and all maps share one login. Type your player name once: Workbench makes the account in the emulator and shows its password, so a lost password can't lock you out.
  - **Fixed: Project Phoenix's bots never came** when Workbench could not reach the server's admin port ("no bots: the server did not start in time"). It now reads the server's own log.
  - If Workbench is closed during a match, it puts your game's own files back the next time you open the window.
  - Folders, server program, mode and the File Library are under **Advanced**.

### Also in 0.28.0
- **Bots on both teams (Project Phoenix)**: tick **Add bots to both teams** in Private Match, choose how many per team and how good they are, and Workbench adds them when the server is up. Works on normal maps, best in Conquest. Workbench downloads Project Phoenix from its author's GitHub page (it asks first) and only runs the version it knows. It needs the full Bc2emu V09 server. New, and not yet tried in many matches.
- **File Library**: a new button in Private Match with the pages where the emulator, servers and bot maps come from. If you have a private research archive, full copies from it are listed too: download one with a click, checked against its checksum, and delete it again when you need the space.
- Private Match keeps the map you chose when a folder changes.

### Also in 0.27.2
- **Private Match cleans up after itself without Project Rome**: when the game folder had no dinput8.dll of its own, Stop left the emulator's files behind. Now it removes them, and **Clean Up** in the Private Match window removes the ones an earlier version left.

### Also in 0.27.1
- **Private Match picks the bot team for you**: on Napisal's Onslaught Valparaiso and Diesel's Nelson Bay the bots are on team 1, on the other bot maps mostly on team 2. Choosing a map now sets it, so you are not moved onto the bot team (which crashes the server).
- **A server or emulator that is still running is noticed**: Private Match now says so and changes nothing, instead of starting a second one that can't connect.

### Also in 0.27.0
- **Private Match (Bad Company 2)**: Multiplayer tab → **Private Match...** plays an offline match on this PC, with bots on maps that have them. Choose a server folder (Napisal's or Diesel's bot server, or a clean one), the emulator folder (MASE by Zapeth) and a map; Workbench starts the emulator, the server and the game.
  - While the match runs, the emulator's dinput8.dll and bfbc2.ini replace Project Rome's next to the game; **Stop** puts Project Rome back (and offers to, if Workbench was closed during a match).
  - Keeps you off the bot team automatically (Napisal's rule, without PRoCon), sets what bot maps need, and can unlock everything (M1 Garand, Vietnam, SPECACT).
  - **Server program → Add...** lets you try another server program in the same folder, such as R25.
  - Map names and which maps have bots come from Napisal's own list. Credits: MASE by Zapeth, bot maps by Napisal and Diesel.

### Also in 0.26.6
- **Crash reports**: errors, and the trace of a hard crash where Windows closes Workbench, are saved to crash.txt in the settings folder. **Send Log to Claude** now includes it, so a crash can be tracked down.

### Also in 0.26.5
- **Uploads no longer stop on a GitHub 409**: when two uploads (or Claude) write to the research archive at the same moment, Workbench now reads it again and retries instead of stopping halfway.
- **Folder... in the Dev Window takes any folder**: an unpacked download is sent with all its subfolders, the same as dragging it in.

### Also in 0.26.4
- **The game's movies play**: the files in Output/win32/movies (EA logo, credits, intro and so on) now play in the preview with sound. They are Bink videos behind a small header, which Workbench now skips.

### Also in 0.26.3
- **Tab order**: Game Files, Mods, Weapons & Vehicles, Other Assets, Campaign, Multiplayer, Sounds & Videos.

### Also in 0.26.2
- **Telling Claude an upload is done**: when the Dev Window finishes sending, Workbench leaves a note in the research archive (uploads/latest.json) listing what arrived, and copies a short message ("Upload finished: ...") to the clipboard. Paste it in the chat and Claude knows exactly what came in.

### Also in 0.26.1
- **Tab order**: Game Files, Other Assets, Mods, Weapons & Vehicles, Campaign, Multiplayer, Sounds & Videos.

### Also in 0.26.0
- **Other Assets** (new): everything that isn't a weapon or vehicle, by what it is: characters, plants and trees, buildings, terrain and sky, effects, menus and HUD, animations, props. Its small tabs also hold **By File Type** (the old Assets list) and **Unused** (the cut-content finder).
- **Search tab only when you search**: Find files (top right) opens it with the results, and **Close Results ✕** puts it away again.

### Also in 0.25.1
- **Simpler tabs**: the Unused tab is gone.

### Also in 0.25.0
- **Performance overlay and frame-rate cap** (Game Settings > Performance): frames per second, a frame-time graph, GPU load and video memory drawn in the game's corner, plus a frame-rate cap, which Bad Company 2 can't do on its own. It uses DXVK (free, open source; needs a Vulkan 1.3 card). Workbench downloads it once and puts it next to BFBC2Game.exe. Turn everything off to take it out again; any DLLs that were there before are put back.
- **Refresh rate** is its own choice under Resolution, listing the rates your monitor offers at that size.
- **Mods tab**: ▲ ▼ arrows in every row to move a mod yourself, and **Auto Sort** always on the bar (orange ⚠ when it finds a problem). The Update cell is empty unless an update is waiting.
- **Send Log to Claude**: puts the event log straight into the research archive, no saving and uploading by hand.
- **Layout**: Find files moved up beside Rescan; the event log now sits under the tabs, so the preview runs the full height. Drag the divider and Workbench remembers where you left it.
- **Nexus Mods**: publishing a release can now also upload the new Windows zip to the Workbench Nexus page, once the Nexus API key and file ID are set on GitHub (see the release notes).

### Also in 0.24.2
- **Download Mod ▾** next to Install Mod: a drop-down of the mods in your research archive. New ones come first, then updates; pick one to download and install it.

### Also in 0.24.1
- **Fix Order**: when the Mods tab finds an order problem, an orange **⚠ Fix Order** button appears. It shows the new order and moves the mods for you, changing as little as possible.
- **Simpler tabs**: Weapons, Vehicles and Assets now share one **Weapons & Vehicles** tab, and Claude's Mods is inside the **Mods** tab, next to **Installed**. It shows how many are new, for example "Claude's Mods (2 new)".

### Also in 0.24.0
- **Claude's Mods tab** (next to Mods): every mod I've built for you that you don't have yet, read straight from your research archive. Select one to read what it does, then press **Install** or double-click it. Mods with a newer version show as **Update** in yellow, and **Show installed ones too** lists the rest. No downloading or dragging zips.

### Also in 0.23.2
- **Order problems are flagged on the Mods tab**: a mod whose edits get lost because a mod below it replaces the same file, a mod that asks to be below another, one that says to remove another mod, and one that needs a newer Workbench. The row turns orange with a ⚠, and clicking it says what is wrong and how to fix it.
- **Picking an older version on purpose stays quiet**: switch a mod to an older version and its row looks normal, with no "update available" reminder until an even newer version comes out.

### Also in 0.23.1
- **Patches now reach files another mod added**: for example Rapid Trigger (SP) on the silenced AN-94's own firing copy. Install the patching mod below the one that adds the file.
- **Dev Window asks are simpler**: the button shows **"Claude asks: ..."** in yellow when I have a request for this game, and **"No new asks"** (greyed out) when I don't.

### Also in 0.23.0
- **Mod updates from the research archive**: mods I build for you are put in your research archive, and Workbench checks it when the Mods tab fills (or press **Check for Updates**). A mod with a newer version there shows **"⬆ x available"** in yellow in its Update cell, and **Update All (n)** appears on the Mods bar: one click downloads and installs every update, no more downloading zips by hand. The Update drop-down lists the archive's versions too.

### Also in 0.22.0
- **Replace a sound with your own WAV**: select a sound (Sounds & Videos tab, or any Wave file) and press **Replace with WAV...**. Workbench encodes your WAV in the game's own EA-XAS format, fits it to each variation's length, and installs it in every copy as an uninstallable "Manual" change. Works for effects and weapon sounds; music and long speech (EALayer3) not yet.
- **Patches can be limited to some archives**: an `only: levels/sp_` line in a `.dbx.patch` applies it to the campaign's copies only, leaving multiplayer files alone. Used by the new Rapid Trigger (SP) mod.

### Also in 0.21.0 (Mod Library)
- **Mod Library** (Mods tab, "Mod Library..."): every version of every mod you install is kept in one place, and each file is stored only once, so many versions of a mod cost little more than one (seven test versions: 357 MB of zips stored in 124 MB). Install or switch to any version from there, save one back out as a .zip, or remove versions.
  - **Import from Downloads...** takes in every mod .zip in Downloads and your mod folder, then offers to delete those downloads to free the space.
  - Mods you install or update are kept in the library automatically. The Mods tab's Update drop-down lists the library's versions too.
  - **Nexus Mods**: link each mod to its Nexus page (read from the mod's ModInfo Link when it has one), open the page, and with your personal Nexus API key (App Settings) check all linked mods for newer versions. Works for BC2, BC1 and 1943 mods.

- **Dev Window drag and drop fixed**: dropping onto the Dev Window no longer closes Workbench. Big folders (over 200 files) are added as one row and their files are listed while uploading, so dropping a whole folder is quick.
- **Sounds with several variations** (for example a gun's shot) now play every variation one after another; the info line says how many.

- **Sounds & Videos tab** (after Unused): every sound and video of the game, by folder, including loose movie files on disk. Click one and it plays in the preview: sounds show their waveform with a moving play line, videos play their pictures and sound. **Play** / **Stop** under the preview; **Save as WAV...** / **Save Video...** keep a copy. Sounds and videos also play from Game Files with "Picture / 3D" chosen.
- The first time, Workbench offers to download the free player it needs from its official release page: **vgmstream** for game sounds (BC2's EA-XAS and EALayer3, 5 MB) and **FFmpeg** for videos (about 130 MB). Each is downloaded once into Workbench's settings folder. BC1 and 1943 (Xbox) sounds are not all readable yet.
- **Mods: the Update cell is a drop-down** of the other versions of that mod found in your mod folder, Downloads and earlier installs, newest first. Choosing one switches to it straight away. "Choose a file..." is still there.
- Dev Window: closing it during an upload no longer logs an error when the upload finishes.

- **Updates stand out**: when a newer Workbench is out, the Updates button turns yellow and reads "Update x.y.z available!", and the Dev Window heading says so too.
- Mods can move files between archives (a `Remove/<archive>.txt` list in the package); files aimed at one archive use that archive's own spelling.

**Download:** `Bad_Company_Workbench_0.21.0_Windows.zip` (the .exe, no Python needed) or `Bad_Company_Workbench_0.21.0.zip` (Python version). Both appear here a few minutes after publishing.
