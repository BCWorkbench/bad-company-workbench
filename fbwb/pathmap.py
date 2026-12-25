# -*- coding: utf-8 -*-
"""Bot Paths: a map from above, made of what the bots know (their walking grid), to draw on: where soldiers should walk, where
vehicles should drive, where nobody should go and where snipers belong. Saved as <map>.hand next to the grid; the bots read
it again within seconds, also during a match (Arizona 12 and later). Plain Tk, nothing to install."""
import array
import math
import os
import re
import struct
import sys

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
except ImportError:
    import Tkinter as tk
    import ttk
    import tkMessageBox as messagebox

from .viewer import make_photo

HEADER = '<I32s3f3i'
TOOLS = (('foot', 'Walking path', '#ffd24a'), ('drive', 'Driving path', '#6fc3ff'), ('avoid', 'No-go area', '#ff5a4a'),
         ('spot', 'Sniper spot', '#c58bff'))
COLOR = dict((t[0], t[2]) for t in TOOLS)
STEPS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))      # the bits of a cell's open sides
TEAM = {0: '#d8d8d8', 1: '#6aa9ff', 2: '#ff8a5c'}


class PathError(Exception):
    pass


class Grid(object):
    """The bots' walking grid: heights of up to six floors per cell."""

    def __init__(self, path):
        with open(path, 'rb') as fh:
            data = fh.read()
        size = struct.calcsize(HEADER)
        if len(data) < size:
            raise PathError('The map file of the bots is not complete.')
        _magic, _name, self.x0, self.z0, self.cell, self.w, self.h, self.floors = struct.unpack_from(HEADER, data)
        n = self.w * self.h * self.floors
        if not (0 < self.w < 4000 and 0 < self.h < 4000 and 0 < self.floors < 16 and self.cell > 0) or len(data) < size + 6 * n:
            raise PathError('The map file of the bots has another layout.')
        self.height = array.array('f')
        self.height.frombytes(data[size:size + 4 * n])
        if sys.byteorder == 'big':
            self.height.byteswap()
        self.flags = bytearray(data[size + 4 * n:size + 5 * n])
        self.edges = bytearray(data[size + 5 * n:size + 6 * n])

    def column(self, cx, cz):
        """The floors one can stand on in this cell, lowest first."""
        i = (cz * self.w + cx) * self.floors
        return sorted(self.height[i + k] for k in range(self.floors) if self.flags[i + k] & 1)

    def at(self, x, z):
        cx, cz = int(round((x - self.x0) / self.cell)), int(round((z - self.z0) / self.cell))
        return self.column(cx, cz) if 0 <= cx < self.w and 0 <= cz < self.h else []

    def open_(self, cx, cz, floor, dx, dz):
        """Can a soldier step from this floor to the next cell? Its floor there, or None (a wall, a cliff, a ledge)."""
        i = (cz * self.w + cx) * self.floors + floor
        if not (0 <= cx + dx < self.w and 0 <= cz + dz < self.h) or not self.edges[i] >> STEPS.index((dx, dz)) & 1:
            return None
        j, y = ((cz + dz) * self.w + cx + dx) * self.floors, self.height[i]
        ok = [(abs(self.height[j + k] - y), k) for k in range(self.floors) if self.flags[j + k] & 1]
        return min(ok)[1] if ok and min(ok)[0] < 2.6 else None

    def around(self, a, floor, goals, reach=4):
        """The first of these cells a soldier gets to from a within a few steps, small detours allowed: (index, floor)."""
        todo, seen, found = [(a, floor)], {(a, floor)}, None
        for (x, z), f in todo:
            if (x, z) in goals and (found is None or goals[(x, z)] > found[0]):
                found = goals[(x, z)], f
            for dx, dz in STEPS:
                if abs(x + dx - a[0]) <= reach and abs(z + dz - a[1]) <= reach:
                    to = self.open_(x, z, f, dx, dz)
                    if to is not None and ((x + dx, z + dz), to) not in seen:
                        seen.add(((x + dx, z + dz), to))
                        todo.append(((x + dx, z + dz), to))
        return found

    def blocked(self, pts):
        """Where a line drawn here meets something nobody gets through or round within a few steps: [(x, z)]."""
        cells = []
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(bx - ax, bz - az) / self.cell * 3))
            for k in range(n + 1):
                c = (int(round((ax + (bx - ax) * k / n - self.x0) / self.cell)), int(round((az + (bz - az) * k / n - self.z0) / self.cell)))
                if 0 <= c[0] < self.w and 0 <= c[1] < self.h and (not cells or c != cells[-1]):
                    cells.append(c)
        out, y, k, floor = [], None, 0, None
        while k < len(cells) - 1:
            if floor is None:                                 # the floor nearest to where we were
                i = (cells[k][1] * self.w + cells[k][0]) * self.floors
                ok = [(self.height[i + f] if y is None else abs(self.height[i + f] - y), f) for f in range(self.floors) if self.flags[i + f] & 1]
                if not ok:
                    k += 1
                    continue
                floor = min(ok)[1]
            y = self.height[(cells[k][1] * self.w + cells[k][0]) * self.floors + floor]
            got = self.around(cells[k], floor, {c: k + 1 + n for n, c in enumerate(cells[k + 1:k + 5])})
            if got:
                k, floor = got
                continue
            x, z = self.x0 + cells[k + 1][0] * self.cell, self.z0 + cells[k + 1][1] * self.cell
            if not out or math.hypot(x - out[-1][0], z - out[-1][1]) > 3 * self.cell:
                out.append((x, z))
            k, floor = k + 1, None
        return out

    def picture(self, px):
        """P6 picture, px pixels a cell: ground shaded by its slope, houses darker, where nobody can stand nearly black."""
        w, h = self.w, self.h
        low, top = [None] * (w * h), [None] * (w * h)
        for cz in range(h):
            for cx in range(w):
                c = self.column(cx, cz)
                if c:
                    low[cz * w + cx], top[cz * w + cx] = c[0], c[-1]
        seen = sorted(v for v in low if v is not None)
        if not seen:
            raise PathError('The bots have no map of this level yet.')
        lo, hi = seen[len(seen) // 50], seen[-1 - len(seen) // 50]
        out = [b'P6 %d %d 255\n' % (w * px, h * px)]
        for cz in range(h):
            row = bytearray()
            for cx in range(w):
                i = cz * w + cx
                v = low[i]
                if v is None:
                    rgb = b'\x1c\x20\x24'
                else:
                    t = min(1.0, max(0.0, (v - lo) / max(1.0, hi - lo)))
                    left = low[i - 1] if cx and low[i - 1] is not None else v
                    up = low[i - w] if cz and low[i - w] is not None else v
                    light = 1.0 + max(-0.35, min(0.35, ((v - left) + (v - up)) * 0.10))
                    if top[i] - v > 2.2:                      # a floor above: a house
                        light *= 0.72
                    rgb = bytes(bytearray(int(max(0, min(255, (a + (b - a) * t) * light))) for a, b in ((74, 158), (92, 150), (70, 122))))
                row += rgb * px
            out.append(bytes(row) * px)
        return b''.join(out)


def _lines(path):
    try:
        with open(path, 'rb') as fh:
            return fh.read().decode('utf-8', 'replace').splitlines()
    except (IOError, OSError):
        return []


def maps(folders):
    """The maps the bots know: [(name, level, path without extension)], the newest grid of each level, by name."""
    out = {}
    for d in folders:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            if not n.endswith('.nav') or n[:-4] + '.objectives' not in names:
                continue
            base = os.path.join(d, n[:-4])
            text = '\n'.join(_lines(base + '.objectives'))
            level = re.search(r'(?m)^level Levels/(\S+)', text)
            name = re.search(r'(?m)^name (.+)$', text)
            if level:
                key = level.group(1).lower()
                when = os.path.getmtime(base + '.nav')
                if key not in out or when > out[key][3]:
                    out[key] = (name.group(1).strip() if name else level.group(1), level.group(1), base, when)
    return sorted((v[:3] for v in out.values()), key=lambda v: (v[0].lower(), v[1]))


def objectives(base):
    """[(kind, label, x, z, team)] from the bots' .objectives file. Its letters only count the entries, and the two bases come
    first: the letter players see is in the flag's name ("A: Rooftop"), and a base has none."""
    out = []
    for line in _lines(base + '.objectives'):
        w = line.split()
        try:
            if w[:1] == ['flag'] or w[:1] == ['mcom']:
                kind, label, name = w[0], w[1], ' '.join(w[6:])
                stage = re.search(r'Stage (\d+) ?([A-D]?)', name)
                if kind == 'flag':
                    seen = re.match(r'([A-Z])(?: ?:|$)', name)
                    if seen:
                        label = seen.group(1)
                    elif re.search(r'base\b|^spawn', name, re.I):
                        kind, label = 'base', 'Spawn' if name.lower().startswith('spawn') else 'Base'
                    elif re.match(r'CP[1-9]$', name):
                        label = chr(64 + int(name[2]))
                elif stage:                                   # a crate: 2B is crate B of the second stage
                    label = stage.group(1) + stage.group(2)
                out.append((kind, label, float(w[2]), float(w[4]), int(w[5])))
            elif w[:1] == ['spawn']:
                out.append(('spawn', '', float(w[2]), float(w[4]), int(w[1])))
        except (IndexError, ValueError):
            continue
    return out


def planned(base):
    """The walking routes the bots planned: [[(x, z), ...]]."""
    out = []
    for line in _lines(base + '.froutes'):
        if line.startswith('route '):
            pts = [p.split(',') for p in line.split()[5:]]
            out.append([(float(p[0]), float(p[2])) for p in pts if len(p) == 3])
    return [p for p in out if len(p) > 1]


def stuck(base):
    """Where bots got stuck more than a little: [(x, z)]."""
    out = []
    for line in _lines(base + '.learn'):
        w = line.split()
        if w[:1] == ['stuck'] and len(w) > 5:
            try:
                if float(w[5]) >= 2:
                    out.append((float(w[1]), float(w[3])))
            except ValueError:
                pass
    return out


def roads(base):
    """The level's own roads that the bots found drivable: [[(x, z)]]."""
    out, pts = [], None
    for line in _lines(base + '.roads'):
        w = line.split()
        if w[:1] == ['road']:
            pts = [] if w[1:2] == ['1'] else None
        elif w[:1] == ['end']:
            if pts and len(pts) > 1:
                out.append(pts)
            pts = None
        elif pts is not None and len(w) >= 3:
            try:
                pts.append((float(w[0]), float(w[2])))
            except ValueError:
                pass
    return out


def zones(level):
    """Where players may go on this map, in any stage: [[(x, z)]]. arizona/areas.txt has it from the level data."""
    out = []
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'arizona', 'areas.txt')
    for line in _lines(path):
        w = line.split()
        if w[:1] == ['zone'] and w[1].lower() == level.lower():
            out.append([tuple(float(v) for v in p.split(',')) for p in w[5:]])
    return out


def inside(x, z, ring):
    hit = False
    for i in range(len(ring)):
        (a, b), (c, d) = ring[i], ring[i - 1]
        if (b > z) != (d > z) and x < (c - a) * (z - b) / (d - b) + a:
            hit = not hit
    return hit


def within(lines, rings):
    """The parts of the lines that lie in one of the rings."""
    if not rings:
        return lines
    out = []
    for pts in lines:
        run = []
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(bx - ax, bz - az) / 4))
            for i in range(n + 1):
                p = (ax + (bx - ax) * i / n, az + (bz - az) * i / n)
                if any(inside(p[0], p[1], r) for r in rings):
                    run.append(p)
                else:
                    if len(run) > 1:
                        out.append(run)
                    run = []
        if len(run) > 1:
            out.append(run)
    return out


def outline(rings):
    """The outer edge of all the rings together, in short pieces."""
    out = []
    for r in rings:
        rest = [q for q in rings if q is not r]
        for (ax, az), (bx, bz) in zip(r, r[1:] + r[:1]):
            n = max(1, int(math.hypot(bx - ax, bz - az) / 8))
            for i in range(0, n, 2):                          # every other piece: dashes
                p, q = [(ax + (bx - ax) * k / n, az + (bz - az) * k / n) for k in (i, i + 1)]
                mx, mz = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                if not any(inside(mx, mz, o) for o in rest):
                    out.append([p, q])
    return out


def load(base):
    """What was drawn: [(kind, points or numbers)]."""
    out = []
    for line in _lines(base + '.hand'):
        w = line.split()
        try:
            if w[:1] in (['foot'], ['drive']):
                pts = [tuple(float(v) for v in p.split(',')) for p in w[1:]]
                if len(pts) > 1:
                    out.append((w[0], pts))
            elif w[:1] in (['avoid'], ['spot']) and len(w) >= 4:
                out.append((w[0], tuple(float(v) for v in w[1:4])))
        except ValueError:
            continue
    return out


def save(base, items):
    lines = ["# Drawn by hand in Bad Company Workbench (Bot Paths). The bots read it again when it changes."]
    for kind, v in items:
        lines.append(kind + ' ' + (' '.join('%.1f,%.1f' % p for p in v) if kind in ('foot', 'drive') else '%.1f %.1f %.1f' % tuple(v)))
    path = base + '.hand'
    with open(path + '.new', 'wb') as fh:
        fh.write(('\r\n'.join(lines) + '\r\n').encode('ascii'))
    if os.path.isfile(path):
        os.remove(path)
    os.rename(path + '.new', path)


def simplify(pts, room=1.2):
    """Fewer points, the same line (within room meters)."""
    if len(pts) < 3:
        return list(pts)
    (ax, az), (bx, bz) = pts[0], pts[-1]
    ln = math.hypot(bx - ax, bz - az)
    far, at = 0, 0
    for i in range(1, len(pts) - 1):
        x, z = pts[i]
        d = abs((x - ax) * (bz - az) - (z - az) * (bx - ax)) / ln if ln > 0.01 else math.hypot(x - ax, z - az)
        if d > far:
            far, at = d, i
    if far <= room:
        return [pts[0], pts[-1]]
    return simplify(pts[:at + 1], room)[:-1] + simplify(pts[at:], room)


def near(item, x, z):
    """How far this drawn thing is from a point, in meters."""
    kind, v = item
    if kind == 'avoid':
        return abs(math.hypot(x - v[0], z - v[1]) - v[2]) if math.hypot(x - v[0], z - v[1]) > v[2] else 0
    if kind == 'spot':
        return math.hypot(x - v[0], z - v[2])
    best = 1e9
    for (ax, az), (bx, bz) in zip(v, v[1:]):
        l2 = (bx - ax) ** 2 + (bz - az) ** 2
        t = max(0, min(1, ((x - ax) * (bx - ax) + (z - az) * (bz - az)) / l2)) if l2 else 0
        best = min(best, math.hypot(x - ax - t * (bx - ax), z - az - t * (bz - az)))
    return best


class PathWindow(object):
    def __init__(self, parent, folders, level=None, log=lambda s: None, send=None):
        """send(name, text, then): puts a drawing where Claude can read it; then(None, or why not)."""
        self.maps, self.log, self.sender, self.level = maps(folders), log, send, None
        self.d = d = tk.Toplevel(parent)
        d.title('Bot Paths - Private Match')
        d.transient(parent)
        f = ttk.Frame(d, padding=10)
        f.pack(fill='both', expand=True)
        top = ttk.Frame(f)
        top.pack(fill='x')
        ttk.Label(top, text='Map:').pack(side='left')
        names = ['%s  (%s)' % (n, l) for n, l, _b in self.maps]
        self.which = tk.StringVar()
        box = ttk.Combobox(top, textvariable=self.which, values=names, width=38, state='readonly')
        box.pack(side='left', padx=(4, 12))
        box.bind('<<ComboboxSelected>>', lambda _e: self.open(box.current()))
        ttk.Label(top, text='Draw:').pack(side='left')
        self.tool = tk.StringVar(value='foot')
        for key, text, _c in TOOLS:
            ttk.Radiobutton(top, text=text, value=key, variable=self.tool, command=self.hint).pack(side='left', padx=(6, 0))
        self.canvas = tk.Canvas(f, width=900, height=560, bg='#1c2024', highlightthickness=0, cursor='crosshair')
        bottom = ttk.Frame(f)
        bottom.pack(side='bottom', fill='x', pady=(8, 0))
        self.note = tk.StringVar()
        ttk.Label(f, textvariable=self.note, style='Hint.TLabel', wraplength=880, justify='left').pack(side='bottom', anchor='w', pady=(6, 0))
        self.canvas.pack(fill='both', expand=True, pady=(8, 0))
        self.routes = tk.BooleanVar(value=True)
        ttk.Checkbutton(bottom, text="The bots' own routes", variable=self.routes, command=self.draw).pack(side='left')
        self.showroads = tk.BooleanVar(value=True)
        ttk.Checkbutton(bottom, text='Roads', variable=self.showroads, command=self.draw).pack(side='left', padx=(10, 0))
        self.trouble = tk.BooleanVar(value=True)
        ttk.Checkbutton(bottom, text='Where they got stuck', variable=self.trouble, command=self.draw).pack(side='left', padx=(10, 0))
        ttk.Button(bottom, text='Close', command=d.destroy).pack(side='right')
        if send:
            ttk.Button(bottom, text='Send to Claude', command=self.send).pack(side='right', padx=(0, 6))
        ttk.Button(bottom, text='Undo', command=self.undo).pack(side='right', padx=(0, 6))
        ttk.Button(bottom, text='+', width=3, command=lambda: self.zoom(1)).pack(side='right', padx=(0, 6))
        ttk.Button(bottom, text='-', width=3, command=lambda: self.zoom(-1)).pack(side='right', padx=(0, 2))
        c = self.canvas
        c.bind('<Button-1>', self.down)
        c.bind('<B1-Motion>', self.move)
        c.bind('<ButtonRelease-1>', self.up)
        c.bind('<Button-3>', self.pan_start)
        c.bind('<B3-Motion>', self.pan)
        c.bind('<ButtonRelease-3>', self.pan_end)
        c.bind('<MouseWheel>', lambda e: self.zoom(1 if e.delta > 0 else -1, e))
        c.bind('<Button-4>', lambda e: self.zoom(1, e))
        c.bind('<Button-5>', lambda e: self.zoom(-1, e))
        d.bind('<Control-z>', lambda _e: self.undo())
        self.grid = self.base = None
        self.items, self.before, self.pen, self.px, self.photo, self.photos = [], [], None, 3, None, {}
        if self.maps:
            want = [i for i, m in enumerate(self.maps) if level and m[1].lower() == level.lower()]
            box.current(want[0] if want else 0)
            d.after(50, lambda: self.open(box.current()))
        else:
            self.note.set('The bots know no map here yet. Play one match with them first.')

    # ------------------------------------------------------------------ map
    def open(self, i):
        self.note.set('One moment...')
        self.d.update_idletasks()
        try:
            self.grid = Grid(self.maps[i][2] + '.nav')
            self.photos = {}
            g = self.grid
            self.px = max(1, min(6, int(min(900.0 / g.w, 560.0 / g.h) * 1.5)))
            self.base, self.level = self.maps[i][2], self.maps[i][1]
            self.items, self.before = load(self.base), []
            self.things, self.plans, self.jams = objectives(self.base), planned(self.base), stuck(self.base)
            self.zones = zones(self.level)
            self.edge = outline(self.zones)
            self.roads = within(roads(self.base), self.zones)
            self.draw()
            self.center(sum(t[2] for t in self.things) / len(self.things) if self.things else g.x0 + g.w * g.cell / 2,
                        sum(t[3] for t in self.things) / len(self.things) if self.things else g.z0 + g.h * g.cell / 2)
            self.hint()
        except (PathError, IOError, OSError, struct.error) as ex:
            self.grid = None
            self.canvas.delete('all')
            self.note.set(str(ex))

    def send(self):
        """What was drawn on this map, with what Claude needs to use it: the map, its key and the objectives."""
        if not self.base or not self.items:
            self.note.set('Nothing is drawn on this map yet.')
            return
        key = os.path.basename(self.base)
        text = 'map %s\nkey %s\n%s\n' % (self.level, key, '\n'.join(_lines(self.base + '.hand')))
        self.note.set('Sending...')

        def then(why):
            if self.d.winfo_exists():
                self.note.set('Sent. Thank you! Tell Claude about it in the chat, and what the bots should do differently.' if not why
                              else 'It could not be sent: %s' % why)
        self.sender('paths_' + self.level, text, then)

    def hint(self):
        n = dict((k, sum(1 for x in self.items if x[0] == k)) for k in COLOR)
        self.note.set({'foot': 'Hold the left button and draw where soldiers should walk. They take it when it is not a big detour. A red cross: '
                               'something is in the way there, they go around it.',
                       'drive': 'Hold the left button and draw where vehicles should drive, best along a road (the wide sand-coloured lines). The red dashes: where the map ends for players.',
                       'avoid': 'Press in the middle and pull: nobody walks through this circle if there is another way.',
                       'spot': 'Click where a sniper should lie. In a house it is the highest floor.'}[self.tool.get()] +
                      ' Right-click takes something away; hold the right button to move the map, wheel to zoom. Everything is saved at '
                      'once, and a running match picks it up within seconds.  Drawn: %(foot)d walking, %(drive)d driving, %(avoid)d no-go, '
                      '%(spot)d spots.' % n)

    def to_screen(self, x, z):
        g = self.grid
        return ((x - g.x0) / g.cell + 0.5) * self.px, ((z - g.z0) / g.cell + 0.5) * self.px

    def to_map(self, e):
        g = self.grid
        return ((self.canvas.canvasx(e.x) / self.px - 0.5) * g.cell + g.x0, (self.canvas.canvasy(e.y) / self.px - 0.5) * g.cell + g.z0)

    def center(self, x, z):
        c = self.canvas
        c.update_idletasks()
        sx, sy = self.to_screen(x, z)
        w, h = float(self.grid.w * self.px), float(self.grid.h * self.px)
        c.xview_moveto(max(0, (sx - c.winfo_width() / 2) / w))
        c.yview_moveto(max(0, (sy - c.winfo_height() / 2) / h))

    def zoom(self, way, e=None):
        if not self.grid or not 1 <= self.px + way <= 10:
            return
        c = self.canvas
        ex, ey = (e.x, e.y) if e else (c.winfo_width() / 2, c.winfo_height() / 2)
        fx, fy = c.canvasx(ex) / self.px, c.canvasy(ey) / self.px
        self.px += way
        self.draw()
        c.xview_moveto((fx * self.px - ex) / float(self.grid.w * self.px))
        c.yview_moveto((fy * self.px - ey) / float(self.grid.h * self.px))

    def line(self, pts, **kw):
        self.canvas.create_line([v for p in pts for v in self.to_screen(*p)], **kw)

    def draw(self):
        g, c = self.grid, self.canvas
        if not g:
            return
        if self.px not in self.photos:                        # keep the last few sizes, they take a moment to make
            if len(self.photos) > 3:
                self.photos.clear()
            self.photos[self.px] = make_photo(g.picture(self.px))
        c.delete('all')
        c.configure(scrollregion=(0, 0, g.w * self.px, g.h * self.px))
        c.create_image(0, 0, anchor='nw', image=self.photos[self.px])
        for p in self.edge:
            self.line(p, fill='#e0604e', width=2)
        if self.showroads.get():
            for p in self.roads:
                self.line(p, fill='#6b5a3a', width=max(4, 7 * self.px // 3), capstyle='round', joinstyle='round')
                self.line(p, fill='#c9a45c', width=max(2, 4 * self.px // 3), capstyle='round', joinstyle='round')
        if self.routes.get():
            for p in self.plans:
                self.line(p, fill='#e9e2c4', width=1, stipple='gray50')
        if self.trouble.get():
            for x, z in self.jams:
                sx, sy = self.to_screen(x, z)
                c.create_oval(sx - 2, sy - 2, sx + 2, sy + 2, fill='#ff3b30', outline='')
        for kind, label, x, z, team in self.things:
            sx, sy = self.to_screen(x, z)
            if kind == 'spawn':
                c.create_rectangle(sx - 3, sy - 3, sx + 3, sy + 3, fill=TEAM.get(team, '#d8d8d8'), outline='#101010')
            elif kind == 'base':
                c.create_rectangle(sx - 17, sy - 8, sx + 17, sy + 8, fill=TEAM.get(team, '#d8d8d8'), outline='#101010', width=2)
                c.create_text(sx, sy, text=label, font=('Segoe UI', 8, 'bold'), fill='#101010')
            else:
                c.create_oval(sx - 10, sy - 10, sx + 10, sy + 10, fill=TEAM.get(team, '#d8d8d8'), outline='#101010', width=2)
                c.create_text(sx, sy, text=label, font=('Segoe UI', 9, 'bold'), fill='#101010')
        for item in self.items:
            self.show(item)

    def show(self, item, tag=''):
        kind, v = item
        col, c = COLOR[kind], self.canvas
        if kind in ('foot', 'drive'):
            if len(v) > 1:
                self.line(v, fill='#101010', width=6, tags=tag, capstyle='round', joinstyle='round')
                self.line(v, fill=col, width=3, tags=tag, capstyle='round', joinstyle='round')
                for x, z in self.grid.blocked(v):
                    sx, sy = self.to_screen(x, z)
                    for a, b in ((-5, 5), (5, -5)):
                        c.create_line(sx - 5, sy + a, sx + 5, sy + b, fill='#101010', width=5, tags=tag)
                        c.create_line(sx - 5, sy + a, sx + 5, sy + b, fill='#ff3b30', width=2, tags=tag)
        elif kind == 'avoid':
            (sx, sy), r = self.to_screen(v[0], v[1]), v[2] / self.grid.cell * self.px
            c.create_oval(sx - r, sy - r, sx + r, sy + r, outline=col, width=3, fill=col, stipple='gray25', tags=tag)
        else:
            sx, sy = self.to_screen(v[0], v[2])
            c.create_polygon(sx, sy - 8, sx + 8, sy + 6, sx - 8, sy + 6, fill=col, outline='#101010', width=2, tags=tag)

    # ------------------------------------------------------------------ drawing
    def down(self, e):
        if not self.grid:
            return
        x, z = self.to_map(e)
        kind = self.tool.get()
        if kind == 'spot':
            floors = self.grid.at(x, z)
            if not floors:
                self.note.set('Nobody can stand there.')
                return
            self.add((kind, (x, floors[-1], z)))
        elif kind == 'avoid':
            self.pen = (kind, (x, z, 2.0))
        else:
            self.pen = (kind, [(x, z)])

    def move(self, e):
        if not self.pen:
            return
        x, z = self.to_map(e)
        kind, v = self.pen
        if kind == 'avoid':
            self.pen = (kind, (v[0], v[1], max(2.0, min(60.0, math.hypot(x - v[0], z - v[1])))))
        elif math.hypot(x - v[-1][0], z - v[-1][1]) > 1.0:
            v.append((x, z))
        self.canvas.delete('pen')
        self.show(self.pen, 'pen')

    def up(self, _e):
        pen, self.pen = self.pen, None
        self.canvas.delete('pen')
        if not pen:
            return
        kind, v = pen
        if kind == 'avoid':
            if v[2] >= 3:
                self.add(pen)
            return
        v = simplify(v)
        if sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(v, v[1:])) >= 6:
            self.add((kind, v))

    def add(self, item):
        self.change(self.items + [item])

    def change(self, items):
        self.before = (self.before + [self.items])[-50:]
        self.items = items
        self.store()

    def store(self):
        try:
            save(self.base, self.items)
        except (IOError, OSError) as ex:
            messagebox.showerror('Bot Paths', 'This could not be saved: %s' % ex, parent=self.d)
        self.draw()
        self.hint()

    def undo(self):
        if self.before:
            self.items = self.before.pop()
            self.store()

    def pan_start(self, e):
        self.moved = False
        self.pan_from = (e.x, e.y)
        self.canvas.scan_mark(e.x, e.y)

    def pan(self, e):
        if abs(e.x - self.pan_from[0]) + abs(e.y - self.pan_from[1]) > 4:
            self.moved = True
        if self.moved:
            self.canvas.scan_dragto(e.x, e.y, gain=1)

    def pan_end(self, e):
        if self.moved or not self.grid or not self.items:
            return
        x, z = self.to_map(e)
        d, i = min((near(item, x, z), i) for i, item in enumerate(self.items))
        if d < max(3.0, 8.0 * self.grid.cell / self.px):
            self.change(self.items[:i] + self.items[i + 1:])
