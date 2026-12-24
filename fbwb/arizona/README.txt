Arizona: the Claude/Magoo tag team version of Project Phoenix (3.1.1-arizona5)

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
- Some bots are named after people who made Bad Company 1 and 2, from the games' credits. A tribute: DICE and those
  people have nothing to do with this.
- Small changes so that it builds with MinGW.

Files here
- PhoenixBC2.zip   the changed PhoenixBC2.dll
- changes.patch    all our changes to his source code (commit 448d09892cda85f621e6edece56b6c8789bb2bf5)
- LICENSE.txt      his license, PolyForm Noncommercial 1.0.0. It covers everything in this folder, our changes too:
                   noncommercial use only. (The rest of Bad Company Workbench is GPL v3.)

Required Notice: Copyright 2026 sumemailadress-eng (https://github.com/sumemailadress-eng/Battlefield-Bad-Company-2-bot-mod---Project-Phoenix)
