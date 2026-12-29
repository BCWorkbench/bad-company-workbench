Arizona: the Claude/Magoo tag team version of Project Phoenix (3.1.1-arizona52)

This is a CHANGED copy of one file of Project Phoenix 3.1.1 by sumemailadress-eng:
https://github.com/sumemailadress-eng/Battlefield-Bad-Company-2-bot-mod---Project-Phoenix
The bots are his work. He did not make this version and does not support it: please report its problems to Bad Company
Workbench, not to him.

What we changed
- Opening rush: while flags are still neutral, nine in ten bots of a team run to the nearest flag, the rest to the next.
  After that the bots choose flags as before. OpeningRush in phoenix.ini is the percentage; 0 turns it off.
- No more standing about: a bot under a route point on a roof thought it had arrived and stood there for minutes (Arica
  Harbor). It leaves such a route now, and a bot that stands still far from its goal for no reason gets a new route.
- Speed: the bots read the server's memory directly instead of with a system call for each value. They need much less
  time, so matches with many bots run smoother and a map is learned in well under a minute. They also write it directly
  (once or more per walking bot and tick), look at the ground ahead less often while a bot walks freely, and do less in
  the background while the server is busy.
- A crash fixed: after a map change the bots could use a list of the map before (navg_main_area kept its labels for 60 s and
  told maps apart by a memory address). It read past the end of the list and the server crashed.
- Routes come fast: soldiers waited 3 to 7 seconds for each route, behind the vehicles and behind searches for places nobody
  can walk to (a flag marker in the air), and ran in circles meanwhile. Soldiers and vehicles have a search each, a goal
  that cannot be reached is moved to the nearest spot that can, and bots without a route go first. About 0.1 s now.
- Fences and doors: the bots know by its material what a knife opens (thin wood, wire), plan routes through it, cut it and
  walk on. The crossings of a map are saved (<map>.cuts) for the next matches.
- A flag that is as good as taken, with no enemy near: two or three stay, the others go on to the next.
- Looking costs time: whether an enemy vehicle is in sight is asked four times a second per bot (it was every tick, for every
  vehicle and mounted gun), a question like "is anything in the way" ends at the first thing found, and two crossing lines
  tell a free way before six are asked. The log line "looks:" shows what the looking costs on this computer.
- The first part of a soldier's route has to be walkable in a straight line, like the rest of it. Steps from cell to cell too
  narrow for a soldier's shoulders are remembered for the match and cost 20 m more.
- A place where one bot after the other gets stuck is closed for 90 s, also when teammates stand there ("jam:" in the log).
- Not all bots are equally good: a few aces, some beginners. Bots that were knifed, sniped or killed three times by the same
  player may go after him ("grudge:"). A quad's rider gets off at the flag or under fire.
- One defender defuses and only holds the button; the others keep a few meters off. A push of a meter does not start the
  five seconds anew. While there is no danger two stay with an M-COM, the others spread 12 to 30 m around it.
- Stairs: a flight that ends on a landing, or that has a floor under it, is found now and gets a link of its own. Doorways
  beside the middle of a cell have to take a soldier's shoulders, not just one thin line.
- Crouching: the server wants the button held, not tapped. The stance and the eye height are read from the soldier (character
  physics +0x60 and +0x74), for looking and aiming too: shots went over the head of everybody who crouched.
- Fighting: cover that hides a crouched soldier, best if he can shoot over it standing up; the one who shoots at a bot comes
  first and the mates close by are told; fire at the spot where an enemy ducked away. The numbers started from what DICE gave
  its own AI soldiers and were changed where matches showed that bots lost with them ("duels:" and "fighting:" in the log).
- SquadClaude=1: a medic called Claude in the squad of the first human, follows him and listens to the chat. BestBot=33: in so
  many percent of the matches one bot is the best one, Mikael Hedberg.
  Orders: chat lines that start with "claude", or the spot key: at him, at a flag, or twice.
- Knife kills with a human on either side go into dogtags.txt in Phoenix' folder. Bots knife from 1.9 m, not from 3 m.
- <map>.hand next to the map's other files: what a person drew (foot x,z x,z ... / drive x,z x,z ... / avoid x z r / spot x y z), read
  again when it changes. Walking paths cost 0.4 of open ground, and the straightening of routes leaves them alone.
- A spot where one bot alone gets stuck four times is closed like one where two did. Steps are checked for head room (1.72 m).
- Planes (Napisal's WWII maps) are no cars. A base somebody could not leave on foot in 75 seconds is avoided by his team.
- Santa=1: around Christmas one bot of the other team is Santa Claus (on foot, a poor shot, rank 50, and he talks).
- Drivers: a saved road that could not be joined was asked for again on the next tick, which deleted the driver's request for the
  way to the flag, for 60 s ("waited 60 s for the planner"). This is in 3.1.1 as well. After a failed join only the flag is asked for,
  for 30 s. The vehicles' search has 2.5 ms a tick and 20 s (was 1.5 ms and 8 s). A route that gets nobody nearer is no route.
- TankBattle=1: no limit on drivers, vehicles are taken from up to 400 m away. Claude stays in his human's vehicle in any seat.
- On hard, a tank with a human in it is hunted by up to four engineers.
- Swimmers: a bank nobody got out at is not chosen again. Bots get points for flags. "diary:" in the log: each kill and death of
  Mikael Hedberg and Claude, with the place and what they were after.
- The vehicles' search checks at most 40 cells near a blocked edge with rays (it was every one: 20 s for one route, with the other
  crews waiting). A turret test counts for the vehicle, not for its type, and a gun seat is never given up for good.
- HeadHunters=0: Mikael Hedberg goes after people instead of flags; -1: nobody; 1 or 2, for testing: every other bot.
- BodyArmor=0 to 80: this share of each hit (in percent) is given back to humans. BotDamage works below 1 too.
- <map>.runs: how a human got to a crate he armed or a flag he took. paths\: drawn paths that come with Workbench.
- DiceTeam=1 or 2, for testing on maps that bring DICE's own AI soldiers: that team is theirs, plus Hedberg.
- Versus=1 or 2 in phoenix.ini: that team plays as Arizona, the other one without our changes, with a score in the log.
  3 or 4: team 1 or 2 with this version's fighting against the version before.
- Some bots are named after people who made Bad Company 1 and 2, from the games' credits. A tribute: DICE and those
  people have nothing to do with this.
- A learned side-step ("detour" in <map>.learn) is only repeated where something a knife does not open is in the way.
- Rush lanes: left, right, half left, half right and middle, each with how near its runners got to the crate ("lanes:" in the log).
- A gun's axes are found by a rhythm test ("the gun follows the beat"), also on the move. Tanks shell the walls around a crate.
- A bot that walks in circles for 30 s, unseen and far from its goal, redeploys ("mill:").
- Developers' names carry the tag [DICE]. It is part of the tribute; the bots are not those people.
- SquadSpawn=45: percent of respawns beside a squadmate who is at least 60 m nearer to the flag (ServerPlayer::spawnOnPlayer, what the
  deploy screen of a player uses). SquadClaude deploys with his human, into his vehicle too. 0 turns it off.
- Rush: a recon of each attacking squad hides near the crate for his squad to deploy at ("beacon:"), rockets, 40 mm and mortar
  strikes go at crates ("mortar:", "Rush: so far"), and DefenderSight=80 is how far defenders see, in percent.
- The server's developer checks (asserts) no longer open a window: their mask is set to none. The match stood still behind it.
- Character state 8 is "sliding": a bot wedged in it, or in the air in a gap, is pushed free after one to two seconds.
- Chest-high fences are cut, not jumped. Cells cut from the drive map come back after 90 s, up to twice.
- Rush: the attacker nearest to a crate (18 m) takes it, whichever crate he was sent to, and does not stop to fight; the others cover
  him ("goes for" in the log). After 9 seconds without getting nearer it is somebody else's turn.
- An M-COM is in play once its arm interaction has been on. Harvest Day has the defuse interactions of its last base on from the
  start; they passed for armed M-COMs of the next stage.
- Tank posts ("tank posts:"): <map>.guns, x y z a line, learned from a human who sits still in a tank near an enemy crate.
- ClanTags=1: the tag goes into the game's clan tag (ServerPlayer +0xC1C, set by 0x62D250) and no longer into the name.
  ClanTag= is the human's, if his account has none.
- SquadMates=1: the same two bots beside Claude in the human's squad ("squad:"). EnemyAmmoLimit=1: his enemies count their
  rockets and grenades when unlimited ammo is on. RespawnDelay is 10.
- Magoo=1: a bot in the human's squad who plays his recorded runs (<map>.runs) and tank posts ("magoo:"). Claude follows him while
  the human is dead or idle.
- Armour is not left between two stages of Rush. Saved roads that end no nearer to the goal are not taken.
- Rush: flanks from 90 m, a back door ("back door"), a second wave, camps (<map>.camps, "x y z : x,z ..."), at most two men in hiding
  and one tank at a post, so that enough of them storm. areas.txt in PhoenixNavcache holds the combat zones.
- Rush, defence: up to three guns manned ("guns:"), tanks 35 to 85 m in front of the crate.
- Attack tanks that stand still say why ("standing:").
- Arizona 24: one common wall target for rockets and tanks, the health of the M-COMs in the log, mortars only on defenders in the open,
  quads, cars and tanks start in that order, phoenix.ini is read again when it changes during a match.
- Arizona 25: blasts hurt M-COMs (CrateSplash in phoenix.ini, in %), attackers fire at a crate from farther when it is nearly gone or
  their tickets are, walls no shell can break are left alone, a wrong address in the program's own stack no longer ends the server.
- Arizona 26: houses fall by the server's own rule (a share of the pieces that count), bots shoot only those pieces, an M-COM goes with its
  house, attackers use the ways the player has shown, defenders' tanks are called back and go for a tank in their base, a player without a
  squad is put into Claude's.
- Arizona 27: launchers and 40 mm grenades stay in hand until they are reloaded, the health of vehicles is read where it is, so engineers
  repair, drivers stop for them, bots answer the game's calls for repairs, medic and ammo, a seat is kept for a player who is about to
  deploy, bots walk through a gap in a fence instead of cutting it.
- Arizona 28: hand grenades leave the hand and are thrown at the crate first, helicopter pilots fire (their look began inside their own hull)
  and hold their aim, fly home for repairs, anti-aircraft guns first.
- Arizona 29: an empty tank, helicopter or boat at an own spawn gets a driver from the next bots that deploy ("tank spawn:"). The patrol
  boat goes to its place (<map>.boats, x y z a line, learned from the player) and its grenade gun shells the M-COM in an arc; the mounted
  grenade launchers aim the same way ("boat:"). Helicopters land, are repaired at the nose and take off again. Repairs: close up, at the
  middle, on the side away from the enemy, round to the other sides. Swimmers choose banks above the water and wade on to them ("water:").
- Arizona 30: sights ("sights:"): the gunner sees where his shell comes down (the server's own blasts) and corrects his aim. The T-90's turret part
  stands 160 degrees off its gun; that was rounded to 180 and every T-90 fired 20 degrees beside its target. Shells fly as the game's
  files have them (tanks and IFVs 150 m/s, helicopter rockets about 250). Crews stay in their seats when a base falls and drive on to the next
  one; engineers who join a crew are not thrown out again; pilots fly in before they aim; bots with rifles shoot the man at a mounted gun,
  a gun that killed two comes first ("nest:"), and men at mounted guns sway a little. VehiclesOnly=1 in phoenix.ini: nobody advances on foot.
- Arizona 31: pilots fire only when the nose is steady and learn from their impacts how low the rockets come down; one who got out to mend
  his helicopter does not climb back in before it is done.
- Arizona 32: the attackers of Rush get 25 more tickets at each base (AttackerTickets in phoenix.ini, 0 = the game's own count). Mounted guns:
  gunners aim less perfectly at long range, and rockets, tanks, boats and helicopters go for a gun after its first kill. A tank whose driver
  fell is free for the next one at once. Claude comes as an engineer when his human carries the tracer dart (or on "claude engineer") and
  fires rockets at what was darted. Places where the player gets kills or hurts a crate are kept (.play, .trails) and become posts for bots.
- Arizona 33: boats know how deep the water is, find their way along the channel, slow down for bends, back off when they touch ground and
  remember where that was (.shallows). Snipers, mortars and rockets take mounted guns first, a badly hurt gunner leaves his gun for cover, and
  rockets are aimed low at the man. An own tank that stands empty gets the nearest free man, defenders too. Claude leaves a gun when his human
  darts something (crates too) and gets out to repair his human's tank under 70 percent.
- Arizona 34: rockets and 40 mm grenades use the game's own speeds (RPG-7 40 to 50 m/s, Carl Gustav 75, 40 mm 50; 140 and 75 were assumed), so
  they land where the target is. Nobody carries the M136 any more, which does not lock onto darts; engineers on the player's side carry the
  tracer dart and tag vehicles for him. Every other tank driver takes a way the player drove (.runs, .trails), also across a river. A boat that
  sits on the bank for good is left alone, so that the server brings a new one.
- Arizona 35: the last tickets count: from 33 tickets on, or when a crate is nearly done, rockets go to the crate before guns and vehicles, mortars
  come almost twice as often and aim at it. Whoever defuses our charge is shot first. Engineers tag far and fast targets with the dart, hold the
  sight on them until the launcher has locked, then fire. Rockets that keep hitting something in between: he looks for another place. Recons
  throw motion sensors to the crate. Extra tickets go by the skill: easy 50, normal 25, hard 0 (AttackerTickets other than 25 is taken as it is).
- Arizona 36: one attacker of Rush flies the UAV from the station in the base. First what a dart sticks to, then helicopters and drones, AA
  guns, vehicles and guns near the crate, then men there. He goes in to about 100 m, steers the rocket onto the target and backs off
  from AA guns while the next one loads. He leaves the drone to a player who comes to the station. Bots fire at drones less and from nearer.
- Arizona 37: every tank, Apache and mounted gun of a known type is ready at once: its gun's place in the vehicle is known, no test any more.
  Attacker tanks drive the player's own road to the parking place where he got the most kills and crate damage, shell from there, and park within
  15 yards of it. Claude becomes an engineer when his human drives a tank. Knives: from behind, while reloading, or head on when bold. Whoever
  walks in circles near his goal comes in anew, and that place is avoided. Routes on foot keep out of the water more.
- Arizona 38: LilTankTaker plays in the human's squad (with the setting Magoo): she takes the nearest free tank, on foot she has the SVU and the
  mortar, some lives the AN-94, and with the last tickets she steals an empty tank of the enemy and shells the crate with it. Tanks join
  the player's road only where the way to it is open (on Harvest Day some stood in the base for a minute).
- Arizona 39: the attackers of Rush come in waves: who has no squadmate at the front to deploy at waits until five are together, 22 s at most, and a
  wave goes for one crate (RushHelp=8; 0 is off). C4: two recons of five carry it, for tanks that stand still and as a trap on the way to a
  crate they defend.
- Arizona 40, Rush: defending bots stand by class: recons on roofs, towers and at the edge of the base, assault and medics in the houses up to 60 m out,
  engineers at guns and vehicles. The blasts of a defending bot's mounted grenade launcher count half, defenders come back later, the attacking bots
  have body armor, their helicopter and drone take more, and when one crate is much weaker everybody goes for that one. RushHelp in phoenix.ini adds
  up what is on: 8 waves, 16 grenade launcher, 32 later defenders, 64 weaker crate, 128 places by class, 256 armor; 504 is all of it.
- Arizona 41: a defending bot at a mounted grenade launcher fires half as often (40 halved only its blast, the direct hit stayed).
- Arizona 42: bots only reserve a tank they can really reach, and only for their own side. Defenders up to 470 m away had been reserving the attackers' tanks, which then stood empty at the base for minutes.
- Attackers' tanks at a post shell the crate before infantry far away, prefer a crate they can see, and stay as long as it loses health (RushHelp 512).
- The attackers' tanks get 40% of non-lethal damage back (RushHelp 1024).
- Gunners correct their sights only when three shells in a row landed off the same way.
- Arizona 43 (MrMagoo's idea): in Rush every other engineer of the defenders carries anti-tank mines, not the Carl Gustav, and lays them on the roads
  tanks take: those the player drove in earlier matches, and where enemy tanks drove in this one (RushHelp 2048; all of it is 4088).
- Arizona 44 (MrMagoo's idea): on Easy and Normal no bot mans a mounted grenade launcher, on either team; on Hard they do. A player may always use it
  (RushHelp 4096; all of it is 8184).
- Arizona 45 (MrMagoo's way to hold a crate): when a charge ticks, three attackers near it take a corner or an upper floor with a view of the crate and watch it;
  grenades, mortars, rockets, tanks and boat guns go for the armed crate (they used to stop as soon as it was armed), and tanks stay at their posts
  (RushHelp 8192; all of it is 16376).
- Arizona 46 (all MrMagoo's ideas): with an empty magazine and an enemy within 30 m a bot draws his pistol, and reloads after the fight. Whoever was killed by a
  tank, helicopter or mounted gun brings the tracer dart gun until that one is gone. While one crate ticks, the four nearest stay with it and the others go for
  the second one. More grenades at an armed crate, one grenade and one rocket more for attackers, their mortar 10% sooner. Some medics and assaults bring the
  USAS or the Saiga to a crate with a roof over it. Idle tanks: a bot who sits in another tank is no longer sent
  (RushHelp 16384 shotguns, 32768 second crate, 65536 pistol, darts and more to throw; all of it is 131064).
- Arizona 47: Rush lists the two crates of a base the other way round after a round, so one map had two names, and in every other match the bots knew nothing of
  what the player had taught them there. Now it is one name, and what was saved under the other is added once. The player's spots count for both teams
  (<map>.camps for attackers, <map>.holds for defenders): 20 s in one place, 8 m apart, 48 a map. Snipers use them while there is a floor under them and a way
  there on foot. On Easy and Normal the defenders reload in a fight as before, on Hard they draw the pistol; attackers always do. The log has a "setup:" line
  for every kit.
- Arizona 48: Kenny (MrMagoo's idea) plays on the other team when it is not Christmas (Santa=2): as poor a shot as Santa Claus, and unlucky.
- Arizona 49: boats as a place to come in (MrMagoo's idea): a friendly boat with a free seat near the shore, within 130 m of the crate, brings attackers in.
- Arizona 49: when MrMagoo mans the boat's gun, Claude gets out and arms the crate, and comes back to the wheel afterwards.
- Arizona 49: on Hard both teams have the game's normal numbers: no extra grenades or armor for the attackers, no faster mortar, no slower respawn for the defenders.
- Arizona 49: crate alarm (Normal and Hard): defenders find out which tank or boat keeps shelling their crate; rockets, hunters and mortars go for it.
- Arizona 49: engineers lay mines where tanks have parked before, not only on the roads.
- Arizona 49: guns by side in Rush: on Easy attackers get the strongest ones and defenders the weakest, on Normal only the attackers get the strongest, on Hard both do. Engineers keep a pistol instead of the dart gun until the enemy uses a tank, boat or helicopter.
- Arizona 50: a vehicle that took the place of a helicopter wreck in memory counted as a helicopter for a moment, and from then on bots tried to fly every quad bike.
- Arizona 51: drivers keep clear of a burning wreck, and the ground there is looked at again until it is gone.
- Arizona 52: a bot that is stuck next to a vehicle of its team with a free seat gets in.
- Small changes so that it builds with MinGW.

Files here
- PhoenixBC2.zip   the changed PhoenixBC2.dll
- changes.patch    all our changes to his source code (commit 448d09892cda85f621e6edece56b6c8789bb2bf5)
- paths            paths drawn by players, copied to maps nobody drew on yet
- areas.txt        where players may go on each map (corner points from the level data), for Bot Paths
- LICENSE.txt      his license, PolyForm Noncommercial 1.0.0. It covers everything in this folder, our changes too:
                   noncommercial use only. (The rest of Bad Company Workbench is GPL v3.)

Required Notice: Copyright 2026 sumemailadress-eng (https://github.com/sumemailadress-eng/Battlefield-Bad-Company-2-bot-mod---Project-Phoenix)
