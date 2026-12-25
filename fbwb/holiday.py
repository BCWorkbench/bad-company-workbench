# -*- coding: utf-8 -*-
"""Around Christmas: a snowy strip on top of the main window, and Santa Claus in the matches with bots (Arizona).

A small tank in a red hat pulls a sleigh through the snow and drops presents. Click one. The x hides it all, App Settings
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
GIFTS = (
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
    'Inside: thank you for playing Bad Company, all these years.',
)


def season(now=None):
    """December 18 to January 2."""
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
        self.flakes, self.presents, self.lamps = [], [], []
        self.x, self.step, self.wide, self.gift, self.said = -160.0, 0, 0, random.randrange(len(GIFTS)), 0
        self.next = random.randint(120, 260)
        self.bind('<Configure>', lambda e: self.scene(e.width))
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
        self.flakes, self.presents, self.lamps = [], [], []
        for i in range(0, 9):                                 # the evening sky
            c = '#%02x%02x%02x' % (22 + 5 * i, 35 + 5 * i, 59 + 7 * i)
            self.create_rectangle(0, i * 6, w, i * 6 + 6, fill=c, outline='')
        for i in range(w // 46):
            x, s = random.randint(0, w), random.choice((7, 9, 11, 14))
            y = self.ground(x) + 2
            for k in range(3):
                self.create_polygon(x - s + 2 * k, y - k * s * .7, x + s - 2 * k, y - k * s * .7, x, y - k * s * .7 - s, fill='#1f4a3b', outline='')
            self.create_polygon(x - s * .35, y - 1.75 * s, x + s * .35, y - 1.75 * s, x, y - 2.4 * s, fill='#e8f0f8', outline='')
        self.create_text(w // 2, HIGH // 2 + 3, text='Merry Christmas from Bad Company Workbench', fill='#fff3d6',
                         font=('Segoe UI', 13, 'bold'), tags='wish')
        pts = [(x, self.ground(x)) for x in range(-10, w + 20, 10)]
        self.create_polygon([(-10, HIGH + 2)] + pts + [(w + 20, HIGH + 2)], fill='#eef4fa', outline='', tags='snow')
        last = None                                           # the wire with the lamps
        for i in range(0, w + 30, 6):
            y = 3 + 7 * abs(math.sin(i * math.pi / 120.0))
            if last:
                self.create_line(last[0], last[1], i, y, fill='#0d1524')
            last = (i, y)
        for n, i in enumerate(range(12, w, 24)):
            y = 3 + 7 * abs(math.sin(i * math.pi / 120.0))
            c = LIGHTS[n % len(LIGHTS)]
            self.lamps.append((self.create_oval(i - 2.5, y, i + 2.5, y + 7, fill=c, outline=''), c, n))
        for i in range(max(20, w // 22)):
            r = random.choice((1, 1, 1.5, 2))
            x, y = random.uniform(0, w), random.uniform(0, HIGH)
            self.flakes.append([self.create_oval(x - r, y - r, x + r, y + r, fill='#ffffff', outline=''), x, y, r, random.random() * 6])
        self.create_text(w - 10, 11, text=u'\u00d7', fill='#c9d6e8', font=('Segoe UI', 11, 'bold'), tags='close')
        self.tag_bind('close', '<Button-1>', lambda _e: self.hide())
        self.draw_tank()

    def draw_tank(self):
        self.delete('tank')
        x, t = self.x, 'tank'
        y = self.ground(x + 60) + 2
        b = math.sin(self.step / 3.0) * .6                    # it shakes a little

        def box(a, c, d, e, col):
            self.create_rectangle(x + a, y + c + b, x + d, y + e + b, fill=col, outline='', tags=t)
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
        self.create_line(x + 72, y - 16 + b, x + 92, y - 17 + b, fill='#4a5738', width=3, tags=t)
        self.create_polygon(x + 56, y - 19 + b, x + 71, y - 19 + b, x + 62, y - 29 + b, x + 55, y - 26 + b, fill='#d2323a', outline='', tags=t)
        box(54, -21, 73, -18, '#ffffff')
        self.create_oval(x + 51, y - 28 + b, x + 57, y - 22 + b, fill='#ffffff', outline='', tags=t)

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
        self.x += 1.3
        if self.x > self.wide + 40:
            self.x = -260.0
        self.draw_tank()
        if self.step >= self.next and 40 < self.x < self.wide - 120 and len(self.presents) < 5:
            self.next = self.step + random.randint(160, 340)
            self.drop(self.x - 8)
        if self.said and self.step > self.said:
            self.said = 0
            self.wish('Merry Christmas from Bad Company Workbench', 13)
        self.tag_raise('wish')                                # the tank drives behind the words
        self.tag_raise('close')

    def drop(self, x):
        y, tag = self.ground(x) + 3, 'gift%d' % self.step
        c, r = random.choice((('#b3262e', '#ffd166'), ('#3d7bd9', '#ffffff'), ('#2f9e55', '#ffffff')))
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
            self.delete(tag)
            self.configure(cursor='')
            self.gift = (self.gift + 1) % len(GIFTS)
            self.wish(GIFTS[self.gift], 10)
            self.said = self.step + 170                       # about twelve seconds
