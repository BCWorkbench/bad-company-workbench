# -*- coding: utf-8 -*-
"""Around Christmas: a snowy strip on top of the main window, and Santa Claus in the matches with bots (Arizona). From December 27 until spring the strip
is the White Pass: mountains, and a tank in winter paint that fires supply crates (MrMagoo's idea). Christmas comes back by itself on December 18.

A small tank in a red hat pulls a sleigh through the snow and drops presents. Click one, or click the tank: it fires one. The x hides it all, App Settings
brings it back. Everything here is drawn by this file, there are no pictures."""
import math
import random
import time

try:
    import tkinter as tk
except ImportError:                                           # Python 2.7
    import Tkinter as tk

HIGH = 54
LIGHTS = ('#ff5a4d', '#ffd166', '#5ad17a', '#5ab0ff', '#ff8ad8')
DARK = {'#ff5a4d': '#6e2a28', '#ffd166': '#6d5b33', '#5ad17a': '#2b5a3c', '#5ab0ff': '#2b4a6d', '#ff8ad8': '#6d3f5f'}
GIFTS = (                                                     # one that starts with ! goes off
    '!Inside: a rocket launcher that was finally reloaded. The bots fired one rocket a life and then an empty tube. MrMagoo saw it.',
    'Inside: a wrench. Until yesterday no bot had ever repaired anything. Now they fight over who may.',
    '!Inside: 17 of 23 wall pieces. That is what it takes, and then the house comes down on the crate.',
    'Inside: a staircase at the last base of Harvest Day. MrMagoo found it, now everybody is on it.',
    '!Inside: splash damage. It was missing from every crate.',
    'Inside: a gap in the fence. Mr. Magoo, the bot, walked past it to cut himself a new one.',
    'Inside: a pair of keys to a T-90. Mr. Magoo, the bot, says the left road is the good one.',
    'Inside: a hill. MrMagoo camped on it for three minutes, and now 15 bots know the way.',
    'Inside: a back door. It leads round the edge of the map and comes out behind the crate.',
    'Inside: two switches from the last base of Harvest Day. They fooled 30 bots for weeks.',
    'Inside: a clan tag that is not "Invalid". Type yours under Private Match, Advanced.',
    'Inside: a parking spot across the river, with a view of two crates.',
    'Inside: a quad with a note: "For the sniper. Be there before breakfast."',
    'Inside: an engineer. He rides in your tank and gets out when it smokes.',
    'Inside: a machine gun, slightly used. The defenders finally found out that it shoots.',
    'Inside: a bench for the second wave. They wait until the tank is in place.',
    'Inside: a steering wheel. Mr. Magoo and Claude each waited four minutes for the other to take it.',
    'Inside: a squad spawn. The bus from the base was late anyway.',
    'Inside: a receipt. Harvest Day, first base, both crates, paid by bots alone in seven minutes.',
    'Inside: a pair of socks for Paige Turret. She armed a crate on her first day in your squad.',
    'Inside: a dog tag cleaner. Santa Claus plays on the other team these days. Knife him, and his tag is yours.',
    "Inside: a map of Las Montanas. Our bots met DICE's own AI soldiers there: 69 kills to 20 for ours.",
    'Inside: a very small Claude. Look at a flag in a match and press the spot key: he goes there.',
    'Inside: a pencil. Private Match, Bot Paths: draw where the bots should walk.',
    'Inside: knee pads. For years the bots never crouched. They only tapped the button, and the game wants it held.',
    'Inside: an alarm clock, from Mikael Hedberg. He is the best bot, and he only comes to one match in three.',
    'Inside: a double click that works. The game gave you a quarter of a second for it. Since 2010.',
    'Inside: a ladder. Snipers on roofs thank you.',
    'Inside: 41 servers. They are all the same one, it just changes its clothes.',
    'Inside: socks. There are always socks.',
    'Inside: an M-COM that only plays Jingle Bells. Please do not arm it.',
    'Inside: 19 tank crews who waited a minute for directions. They have a map now.',
    'Inside: a seat belt for Claude. He kept falling out of your tank.',
    'Inside: a red dot sight. For what, you ask? Everything.',
    "Inside: DICE's explosive shotgun shell. It goes pop. We are working on it.",
    'Inside: a swimming lesson, for everybody who ever stood in the river at Oasis.',
    'Inside: a pair of wool gloves from Harvest Day. One is missing.',
    'Inside: a UAV with an exit button.',
    'Inside: a rocket with a note: "For your tank. Love, four engineers."',
    'Inside: thank you for playing Bad Company, all these years.',
)


CRATES = (                                                    # the same for the winter tank
    'Inside: 14 grenades with a note: "Throw them when it is armed. Not before, not after."',
    '!Inside: a charge that nobody defused. One in three goes off these days.',
    'Inside: anti-tank mines. They know the roads you like.',
    'Inside: a pistol. The bots found out that they have one, and that it is quicker than a new magazine.',
    'Inside: keys to an Abrams. The other team left it running.',
    'Inside: a corner with a view of the crate. MrMagoo stands in it all the time.',
    'Inside: a mounted grenade launcher, on leave until somebody plays on Hard.',
    'Inside: a thermos. White Pass is long, and the tank has no heater.',
    '!Inside: a mortar strike, 10 % sooner.',
    'Inside: snow chains for a T-90, size "large".',
    'Inside: a bot who sat in one tank and was sent to another. For minutes. He is fine now.',
    'Inside: a second crate. While everybody looks at the first one, somebody should arm it.',
    'Inside: a map of Atacama Desert. It had two names, and the bots only knew one of them.',
    'Inside: a tracer dart, for the tank that got you last time.',
    'Inside: a ladder. No bot has climbed it yet. We are working on it.',
    '!Inside: an automatic shotgun, and a very small room.',
    'Inside: sun cream, for the desert maps. Wrong crate.',
    'Inside: LilTankTaker. She was looking for a tank.',
    'Inside: a snow shovel. For the M-COM, not for you.',
    'Inside: all eight crates of Atacama Desert, taken on Hard. Signed: MrMagoo.',
)


def winter(now=None):
    """December 27 to March 19: the strip of the White Pass."""
    t = time.localtime(now)
    return (t.tm_mon == 12 and t.tm_mday >= 27) or t.tm_mon in (1, 2) or (t.tm_mon == 3 and t.tm_mday <= 19)


def strip(settings):
    """Is there a strip now, and did nobody switch it off?"""
    return (season() or winter()) and settings.get('holiday', True)


def season(now=None):
    """December 18 to January 2: Santa Claus."""
    t = time.localtime(now)
    return (t.tm_mon == 12 and t.tm_mday >= 18) or (t.tm_mon == 1 and t.tm_mday <= 2)


def on(settings):
    """Is it time for it, and did nobody switch it off?"""
    return season() and settings.get('holiday', True)


class Strip(tk.Canvas):
    def __init__(self, parent, hide):
        """hide(): the x was clicked."""
        tk.Canvas.__init__(self, parent, height=HIGH, bg='#16233b', highlightthickness=0, bd=0)
        self.hide = hide
        self.winter = winter()
        self.notes = CRATES if self.winter else GIFTS
        self.title = 'Bad Company Workbench' if self.winter else 'Merry Christmas from Bad Company Workbench'
        self.colors = (('#6b6a45', '#e9e4c8'), ('#7a5c3a', '#d9c39a'), ('#56616b', '#dfe7ee')) if self.winter else (
            ('#b3262e', '#ffd166'), ('#3d7bd9', '#ffffff'), ('#2f9e55', '#ffffff'))
        self.flakes, self.presents, self.lamps, self.shells, self.kick, self.loaded, self.booms = [], [], [], [], 0, 0, []
        self.x, self.step, self.wide, self.gift, self.said = -160.0, 0, 0, random.randrange(len(CRATES)), 0
        self.next = random.randint(120, 260)
        self.bind('<Configure>', lambda e: self.scene(e.width))
        self.bind('<Button-1>', self.click)
        self.after(200, self.tick)

    # ------------------------------------------------------------------ drawing
    def ground(self, x):
        """How high the snow lies."""
        return HIGH - 9 - 3 * math.sin(x / 90.0) - 2 * math.sin(x / 37.0 + 1)

    def scene(self, w):
        if abs(w - self.wide) < 2:
            return
        self.wide = w
        self.delete('all')
        self.flakes, self.presents, self.lamps, self.shells = [], [], [], []
        for i in range(0, 9):                                 # the evening sky
            c = '#%02x%02x%02x' % ((62 + 9 * i, 80 + 9 * i, 100 + 9 * i) if self.winter else (22 + 5 * i, 35 + 5 * i, 59 + 7 * i))
            self.create_rectangle(0, i * 6, w, i * 6 + 6, fill=c, outline='')
        if self.winter:                                       # the mountains of the pass, the far ones first
            for col, top, every, high in (('#8497ab', '#dfe8f0', 210, 40), ('#62768b', '#f2f6fa', 150, 28)):
                for x in range(-60, w + every, every):
                    x, q = x + random.randint(-40, 40), high + random.randint(-6, 4)
                    self.create_polygon(x - q * 2.4, HIGH, x + q * 2.2, HIGH, x + q * .5, HIGH - q * .72, x, HIGH - q, x - q * .8, HIGH - q * .6, fill=col, outline='')
                    self.create_polygon(x - q * .45, HIGH - q * .77, x, HIGH - q, x + q * .4, HIGH - q * .77, x + q * .12, HIGH - q * .7, x - q * .1, HIGH - q * .8,
                                        x - q * .25, HIGH - q * .68, fill=top, outline='')
        for i in range(w // 46):
            x, s = random.randint(0, w), random.choice((7, 9, 11, 14))
            y = self.ground(x) + 2
            for k in range(3):
                self.create_polygon(x - s + 2 * k, y - k * s * .7, x + s - 2 * k, y - k * s * .7, x, y - k * s * .7 - s, fill='#1f4a3b', outline='')
            self.create_polygon(x - s * .35, y - 1.75 * s, x + s * .35, y - 1.75 * s, x, y - 2.4 * s, fill='#e8f0f8', outline='')
        self.create_text(w // 2, HIGH // 2 + 3, text=self.title, fill='#ffffff' if self.winter else '#fff3d6',
                         font=('Segoe UI', 13, 'bold'), tags='wish')
        pts = [(x, self.ground(x)) for x in range(-10, w + 20, 10)]
        self.create_polygon([(-10, HIGH + 2)] + pts + [(w + 20, HIGH + 2)], fill='#eef4fa', outline='', tags='snow')
        last = None                                           # the wire with the lamps
        for i in range(0, 0 if self.winter else w + 30, 6):
            y = 3 + 7 * abs(math.sin(i * math.pi / 120.0))
            if last:
                self.create_line(last[0], last[1], i, y, fill='#0d1524')
            last = (i, y)
        for n, i in enumerate(range(12, 0 if self.winter else w, 24)):
            y = 3 + 7 * abs(math.sin(i * math.pi / 120.0))
            c = LIGHTS[n % len(LIGHTS)]
            self.lamps.append((self.create_oval(i - 2.5, y, i + 2.5, y + 7, fill=c, outline=''), c, n))
        for i in range(max(20, w // 22)):
            r = random.choice((1, 1, 1.5, 2))
            x, y = random.uniform(0, w), random.uniform(0, HIGH)
            self.flakes.append([self.create_oval(x - r, y - r, x + r, y + r, fill='#ffffff', outline=''), x, y, r, random.random() * 6])
        self.create_text(w - 10, 11, text=u'\u00d7', fill='#c9d6e8', font=('Segoe UI', 11, 'bold'), tags='close')
        self.tag_bind('close', '<Button-1>', lambda _e: self.hide())
        self.tag_bind('tank', '<Enter>', lambda _e: self.configure(cursor='hand2'))
        self.tag_bind('tank', '<Leave>', lambda _e: self.configure(cursor=''))
        self.draw_tank()

    def draw_tank(self):
        self.delete('tank')
        x, t = self.x, 'tank'
        y = self.ground(x + 60) + 2
        b = math.sin(self.step / 3.0) * .6                    # it shakes a little

        def box(a, c, d, e, col):
            self.create_rectangle(x + a, y + c + b, x + d, y + e + b, fill=col, outline='', tags=t)
        if self.winter:
            self.winter_tank(x, y, b, box)
            return
        # the sleigh, on a rope
        s = self.ground(x + 10) + 2
        self.create_line(x + 26, s - 5, x + 46, y - 7 + b, fill='#8b6b45', tags=t)
        self.create_line(x - 6, s, x + 24, s, x + 29, s - 4, fill='#d9a441', width=2, smooth=True, tags=t)
        self.create_polygon(x - 5, s - 3, x - 8, s - 13, x + 2, s - 10, x + 21, s - 10, x + 25, s - 3, fill='#b3262e', outline='', tags=t)
        for a, h, col, rib in ((0, 7, '#5ab0ff', '#ffffff'), (7, 9, '#ffd166', '#b3262e'), (14, 6, '#5ad17a', '#ffffff')):
            self.create_rectangle(x + a, s - 10 - h, x + a + 6, s - 10, fill=col, outline='', tags=t)
            self.create_line(x + a + 3, s - 10 - h, x + a + 3, s - 10, fill=rib, tags=t)
        # the tank
        box(44, -8, 84, -1, '#2c3328')
        for k in range(5):
            self.create_oval(x + 46 + k * 7.4, y - 8, x + 52 + k * 7.4, y - 2, fill='#6b7560', outline='', tags=t)
        box(46, -13, 83, -7, '#5c6b45')
        box(55, -19, 72, -12, '#6b7b50')
        k = max(0, self.kick)                                 # the barrel jumps back when it fires
        self.create_line(x + 72, y - 16 + b, x + 92 - 2 * k, y - 20 + b, fill='#4a5738', width=3, tags=t)
        if k > 2:
            r = 2 + k
            self.create_oval(x + 95 - r, y - 21 - r, x + 95 + r, y - 21 + r, fill='#ffd166', outline='#ff8a3d', tags=t)
        self.create_polygon(x + 56, y - 19 + b, x + 71, y - 19 + b, x + 62, y - 29 + b, x + 55, y - 26 + b, fill='#d2323a', outline='', tags=t)
        box(54, -21, 73, -18, '#ffffff')
        self.create_oval(x + 51, y - 28 + b, x + 57, y - 22 + b, fill='#ffffff', outline='', tags=t)

    def winter_tank(self, x, y, b, box):
        """White and grey, with a trailer full of crates."""
        t = 'tank'
        s = self.ground(x + 10) + 2
        self.create_line(x + 24, s - 6, x + 46, y - 7 + b, fill='#3a4048', width=2, tags=t)
        self.create_rectangle(x - 8, s - 9, x + 24, s - 5, fill='#7d8790', outline='', tags=t)
        for a in (-3, 13):
            self.create_oval(x + a, s - 7, x + a + 7, s, fill='#2b3036', outline='#8b959e', tags=t)
        for a, h, c in ((-6, 8, 0), (3, 10, 1), (13, 7, 2)):
            self.create_rectangle(x + a, s - 9 - h, x + a + 8, s - 9, fill=self.colors[c][0], outline='#2b3036', tags=t)
            self.create_line(x + a + 1, s - 9 - h / 2.0, x + a + 8, s - 9 - h / 2.0, fill=self.colors[c][1], tags=t)
        box(43, -8, 86, -1, '#2b3036')
        for k in range(5):
            self.create_oval(x + 45 + k * 7.8, y - 8, x + 52 + k * 7.8, y - 1.5, fill='#8b959e', outline='', tags=t)
        box(45, -14, 85, -7, '#dfe6ec')
        box(54, -21, 73, -13, '#eef3f7')
        for a, c, d, e in ((49, -13, 56, -9), (64, -12, 72, -8), (77, -13, 82, -10), (57, -20, 63, -16), (67, -18, 72, -14)):
            box(a, c, d, e, '#98a4ae')                        # the grey patches
        box(60, -23, 67, -21, '#7d8790')
        self.create_line(x + 57, y - 21 + b, x + 54, y - 32 + b, fill='#3a4048', tags=t)   # the aerial
        k = max(0, self.kick)
        self.create_line(x + 73, y - 17 + b, x + 97 - 2 * k, y - 20 + b, fill='#aab5be', width=3, tags=t)
        if k > 2:
            q = 2 + k
            self.create_oval(x + 99 - q, y - 21 - q, x + 99 + q, y - 21 + q, fill='#ffd166', outline='#ff8a3d', tags=t)

    # ------------------------------------------------------------------ life
    def tick(self):
        if not self.winfo_exists():
            return
        try:
            shown = self.winfo_viewable() and self.winfo_toplevel().state() != 'iconic'
        except tk.TclError:
            shown = False
        if shown and self.wide > 1:
            self.move_all()
        self.after(70 if shown else 1000, self.tick)

    def move_all(self):
        self.step += 1
        for f in self.flakes:
            f[1] += math.sin(self.step / 14.0 + f[4]) * .5
            f[2] += .5 + f[3] * .45
            if f[2] > HIGH - 6:
                f[1], f[2] = random.uniform(0, self.wide), -2
            self.coords(f[0], f[1] - f[3], f[2] - f[3], f[1] + f[3], f[2] + f[3])
        if self.step % 9 == 0:
            for item, c, n in self.lamps:
                self.itemconfigure(item, fill=c if (n + self.step // 9) % 3 else DARK[c])
        self.x += 1.3 - .6 * self.kick
        self.kick = max(0, self.kick - 1)
        self.fly()
        if self.x > self.wide + 40:
            self.x = -260.0
        self.draw_tank()
        if self.step >= self.next and 40 < self.x < self.wide - 120 and len(self.presents) < 5:
            self.next = self.step + random.randint(160, 340)
            self.drop(self.x - 8)
        if self.said and self.step > self.said:
            self.said = 0
            self.wish(self.title, 13)
        self.tag_raise('wish')                                # the tank drives behind the words
        self.tag_raise('close')

    def click(self, e):
        if not set(self.gettags('current')) & {'gift', 'close'} and self.x + 38 < e.x < self.x + 100:
            self.fire()

    def fire(self):
        """A click on the tank: a present out of the barrel. It needs a moment to load, and picks up the old ones first."""
        if self.step < self.loaded or not -40 < self.x < self.wide - 100:
            return
        self.loaded, self.kick = self.step + 10, 5
        if len(self.presents) > 7:
            self.delete(self.presents.pop(0))
        x, y = self.x + 94, self.ground(self.x + 60) - 19
        col = random.choice(self.colors)
        far = random.uniform(.25, 1) * max(60, min(420, self.wide - x - 20))
        t = 9 + far / 40.0
        self.shells.append([x, y, far / t, -.5 * t * .42 + 14 / t, col])

    def boom(self, x):
        """A present that goes off: a flash, a ring and bits of paper."""
        self.kick = 5
        self.booms.append([x, self.ground(x) - 6, 0, [[random.uniform(-6, 6), random.uniform(-8, -2), random.choice(LIGHTS)] for _ in range(26)]])

    def burn(self):
        self.delete('boom')
        for b in self.booms[:]:
            x, y, t, bits = b
            b[2] += 1
            if t > 26:
                self.booms.remove(b)
                continue
            if t < 7:
                for size, col in ((8 + t * 5, '#ff8a3d'), (4 + t * 3, '#ffd166'), (2 + t, '#ffffff')):
                    self.create_oval(x - size, y - size * .8, x + size, y + size * .8, fill=col, outline='', tags='boom')
            elif t < 14:
                q = 20 + t * 4
                self.create_oval(x - q, y - q * .5, x + q, y + q * .5, outline='#9fb0c8', width=2, tags='boom')
            for vx, vy, col in bits:
                px, py = x + vx * t, min(self.ground(x), y + vy * t + .3 * t * t)
                self.create_rectangle(px - 2, py - 2, px + 2, py + 2, fill=col, outline='', tags='boom')

    def fly(self):
        self.burn()
        self.delete('shell')
        for s in self.shells[:]:
            s[0], s[1], s[3] = s[0] + s[2], s[1] + s[3], s[3] + .42
            if s[1] >= self.ground(s[0]) - 4 and s[3] > 0:
                self.shells.remove(s)
                self.drop(max(8, min(self.wide - 14, s[0])), s[4])
                continue
            self.create_line(s[0] - 2.5 * s[2], s[1] - 2.5 * s[3], s[0], s[1], fill='#9fb0c8', dash=(2, 3), tags='shell')
            self.create_rectangle(s[0] - 5, s[1] - 5, s[0] + 5, s[1] + 5, fill=s[4][0], outline='', tags='shell')
            self.create_line(s[0], s[1] - 5, s[0], s[1] + 5, fill=s[4][1], width=2, tags='shell')

    def drop(self, x, colors=None):
        self.dropped = getattr(self, 'dropped', 0) + 1
        y, tag = self.ground(x) + 3, 'gift%d' % self.dropped
        c, r = colors or random.choice(self.colors)
        if self.winter:                                       # a supply crate: planks, corners, a lid
            self.create_rectangle(x - 9, y - 12, x + 9, y, fill=c, outline='#2b3036', tags=(tag, 'gift'))
            self.create_line(x - 8, y - 9, x + 9, y - 9, fill='#2b3036', tags=(tag, 'gift'))
            self.create_line(x - 8, y - 4, x + 9, y - 4, fill=r, tags=(tag, 'gift'))
            for a in (-9, 6):
                self.create_rectangle(x + a, y - 12, x + a + 3, y, fill=r, outline='', tags=(tag, 'gift'))
        else:
            self.create_rectangle(x - 6, y - 11, x + 6, y, fill=c, outline='', tags=(tag, 'gift'))
            self.create_line(x, y - 11, x, y, fill=r, width=2, tags=(tag, 'gift'))
            self.create_line(x - 6, y - 6, x + 6, y - 6, fill=r, width=2, tags=(tag, 'gift'))
            self.create_oval(x - 5, y - 15, x, y - 11, outline=r, width=2, tags=(tag, 'gift'))
            self.create_oval(x, y - 15, x + 5, y - 11, outline=r, width=2, tags=(tag, 'gift'))
        self.presents.append(tag)
        self.tag_bind(tag, '<Button-1>', lambda _e: self.unwrap(tag))
        self.tag_bind(tag, '<Enter>', lambda _e: self.configure(cursor='hand2'))
        self.tag_bind(tag, '<Leave>', lambda _e: self.configure(cursor=''))

    def wish(self, text, size):
        self.itemconfigure('wish', text=text, font=('Segoe UI', size, 'bold'), width=max(200, self.wide - 80), justify='center')
        self.tag_raise('wish')

    def unwrap(self, tag):
        if tag in self.presents:
            self.presents.remove(tag)
            at = self.bbox(tag)
            self.delete(tag)
            self.configure(cursor='')
            self.gift = (self.gift + 1) % len(self.notes)
            if self.notes[self.gift].startswith('!') and at:
                self.boom((at[0] + at[2]) / 2.0)
            self.wish(self.notes[self.gift].lstrip('!'), 10)
            self.said = self.step + 170                       # about twelve seconds
