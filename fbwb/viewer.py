"""Picture and 3D model view for the preview pane. Plain Tk (Canvas / PhotoImage): nothing to install.

Models are drawn flat-shaded with the painter's method. While you drag only the biggest triangles are drawn,
so turning stays smooth even on slow PCs; the full model is drawn once you let go.
"""
import base64
import os
import math
import struct
import zlib

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:
    import Tkinter as tk
    import ttk

from . import mesh as meshlib

FULL_TRIS = 20000      # most triangles drawn when still
DRAG_TRIS = 2500       # most triangles drawn while turning


def png_bytes(w, h, rgba):
    """A PNG file of RGBA pixels (standard library only)."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgba[y * w * 4:(y + 1) * w * 4]

    def chunk(tag, body):
        c = struct.pack('>I', len(body)) + tag + body
        return c + struct.pack('>I', zlib.crc32(tag + body) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(bytes(raw), 6)) + chunk(b'IEND', b''))


def obj_text(model, name='model'):
    """A Wavefront .obj of the model's parts (positions and faces)."""
    lines = ['# exported by Bad Company Workbench', 'o %s' % name]
    offs, count = {}, 1
    for part, pos, tris in model['parts']:
        if id(pos) not in offs:
            offs[id(pos)] = count
            lines.extend('v %.6f %.6f %.6f' % v for v in pos)
            count += len(pos)
    for part, pos, tris in model['parts']:
        base = offs[id(pos)]
        lines.append('g %s' % part.replace(' ', '_').replace('|', '_'))
        lines.extend('f %d %d %d' % (a + base, b + base, c + base) for a, b, c in tris)
    return '\n'.join(lines) + '\n'


def make_photo(ppm):
    """A Tk picture from P6 data. Newer Tk reads the bytes directly; older Tk reads a temporary file."""
    try:
        return tk.PhotoImage(data=bytes(ppm), format='ppm')
    except Exception:
        import tempfile
        fd, path = tempfile.mkstemp(suffix='.ppm')
        try:
            with os.fdopen(fd, 'wb') as fh:
                fh.write(ppm)
            return tk.PhotoImage(file=path)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


class MediaView(ttk.Frame):
    def __init__(self, parent, dark=False):
        ttk.Frame.__init__(self, parent)
        self.info = tk.StringVar(value='')
        bar = ttk.Frame(self)
        bar.pack(side='bottom', fill='x', pady=(4, 0))
        ttk.Label(bar, textvariable=self.info, style='Hint.TLabel').pack(side='left')
        self.btn_reset = ttk.Button(bar, text='Reset View', command=self.reset)
        self.wire = tk.BooleanVar(value=False)
        self.chk_wire = ttk.Checkbutton(bar, text='Wireframe', variable=self.wire, command=self.redraw)
        self.btn_play = ttk.Button(bar, text='Play', command=lambda: self.on_play and self.on_play())
        self.btn_stop = ttk.Button(bar, text='Stop', command=lambda: self.on_stop and self.on_stop())
        self.on_play = self.on_stop = None
        self.wave = None          # (peaks, seconds) of a sound
        self.cursor = None        # seconds played
        self.bg = '#2b2f36' if dark else '#5a6068'
        self.canvas = tk.Canvas(self, background=self.bg, highlightthickness=0, cursor='fleur')
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self._schedule_full())
        self.canvas.bind('<ButtonPress-1>', self._press)
        self.canvas.bind('<B1-Motion>', self._drag)
        self.canvas.bind('<ButtonRelease-1>', lambda e: self._schedule_full())
        self.canvas.bind('<Double-Button-1>', lambda e: self.reset())
        self.canvas.bind('<MouseWheel>', self._wheel)
        self.canvas.bind('<Button-4>', lambda e: self._zoom(1.1))
        self.canvas.bind('<Button-5>', lambda e: self._zoom(1 / 1.1))
        self.model = None
        self.photo = None
        self._after = None
        self._order = []

    def set_dark(self, dark):
        self.bg = '#2b2f36' if dark else '#5a6068'
        self.canvas.configure(background=self.bg)

    # ------------------------------------------------------------ sounds and videos
    def _controls(self, on_play, on_stop):
        self.btn_reset.pack_forget()
        self.chk_wire.pack_forget()
        self.on_play, self.on_stop = on_play, on_stop
        self.btn_stop.pack(side='right')
        self.btn_play.pack(side='right', padx=(0, 4))

    def show_sound(self, wave_peaks, seconds, info, on_play, on_stop):
        self.model = None
        self.photo = None
        self.wave = (wave_peaks, seconds)
        self.cursor = None
        self._controls(on_play, on_stop)
        self.info.set(info)
        self.redraw()

    def show_video(self, info, on_play, on_stop):
        self.model = None
        self.wave = None
        self.photo = None
        self._controls(on_play, on_stop)
        self.info.set(info)
        self.redraw()

    def show_frame(self, ppm):
        self.photo = make_photo(ppm)
        self.img_size = (self.photo.width(), self.photo.height())
        self.redraw()

    def set_cursor(self, seconds):
        self.cursor = seconds
        c = self.canvas
        c.delete('cursor')
        if self.wave and seconds is not None and self.wave[1]:
            W, H = max(50, c.winfo_width()), max(50, c.winfo_height())
            x = 10 + (W - 20) * min(1.0, seconds / self.wave[1])
            c.create_line(x, 6, x, H - 6, fill='#ffd84d', width=2, tags='cursor')

    def _draw_wave(self):
        c = self.canvas
        W, H = max(50, c.winfo_width()), max(50, c.winfo_height())
        pk, secs = self.wave
        mid = H / 2.0
        c.create_line(10, mid, W - 10, mid, fill='#7d8590')
        if pk:
            n = len(pk)
            for i, (lo, hi) in enumerate(pk):
                x = 10 + (W - 20) * i / float(max(1, n - 1))
                c.create_line(x, mid - hi * (mid - 12), x, mid - lo * (mid - 12) + 1, fill='#8fd18f')
        c.create_text(12, H - 8, anchor='sw', fill='#d0d4da', text='%d:%04.1f' % (secs // 60, secs % 60))
        self.set_cursor(self.cursor)

    def clear_av(self):
        self.wave = None
        self.cursor = None
        self.on_play = self.on_stop = None
        self.btn_play.pack_forget()
        self.btn_stop.pack_forget()

    # ------------------------------------------------------------ pictures
    def show_image(self, w, h, rgba_ppm, info):
        self.model = None
        self.clear_av()
        self.btn_reset.pack_forget()
        self.chk_wire.pack_forget()
        self.photo = make_photo(rgba_ppm)
        self.img_size = (w, h)
        self.info.set(info)
        self.redraw()

    # ------------------------------------------------------------ models
    def show_model(self, model, info):
        self.photo = None
        self.clear_av()
        self.model = model
        self.btn_reset.pack(side='right')
        self.chk_wire.pack(side='right', padx=(0, 8))
        verts, tris, offs = [], [], {}
        for pi, (name, pos, t) in enumerate(model['parts']):
            if id(pos) not in offs:              # parts that share a vertex block share it here too
                offs[id(pos)] = len(verts)
                verts.extend(pos)
            off = offs[id(pos)]
            col = meshlib.color_for(name, pi)
            tris.extend((a + off, b + off, c + off, col) for a, b, c in t)
        lo = [min(v[i] for v in verts) for i in range(3)]
        hi = [max(v[i] for v in verts) for i in range(3)]
        self.center = [(lo[i] + hi[i]) / 2.0 for i in range(3)]
        self.radius = max(1e-6, max(hi[i] - lo[i] for i in range(3)) / 2.0)
        self.verts = [(v[0] - self.center[0], v[1] - self.center[1], v[2] - self.center[2]) for v in verts]

        def area(t):
            a, b, c = self.verts[t[0]], self.verts[t[1]], self.verts[t[2]]
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            return (uy * vz - uz * vy) ** 2 + (uz * vx - ux * vz) ** 2 + (ux * vy - uy * vx) ** 2
        tris.sort(key=area, reverse=True)          # biggest first: the drag view keeps the shape
        self.tris = tris[:FULL_TRIS]
        shown = len(self.tris)
        self.info.set(info + ('' if shown == len(tris) else ' (showing the largest %d)' % shown))
        self.reset()

    def reset(self):
        self.yaw, self.pitch, self.zoom = math.radians(-35), math.radians(20), 1.0
        self.redraw()

    def _press(self, e):
        self._last = (e.x, e.y)

    def _drag(self, e):
        if not self.model:
            return
        dx, dy = e.x - self._last[0], e.y - self._last[1]
        self._last = (e.x, e.y)
        self.yaw += dx * 0.01
        self.pitch = max(-1.5, min(1.5, self.pitch + dy * 0.01))
        self.redraw(DRAG_TRIS)

    def _wheel(self, e):
        self._zoom(1.1 if e.delta > 0 else 1 / 1.1)

    def _zoom(self, f):
        if self.model:
            self.zoom = max(0.1, min(20.0, self.zoom * f))
            self.redraw(DRAG_TRIS)
            self._schedule_full()

    def _schedule_full(self):
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(120, self.redraw)

    def redraw(self, limit=None):
        self._after = None
        c = self.canvas
        c.delete('all')
        W, H = max(50, c.winfo_width()), max(50, c.winfo_height())
        if self.wave is not None:
            self._draw_wave()
            return
        if self.photo is not None:
            iw, ih = self.img_size
            img = self.photo
            if iw > W or ih > H:                 # shrink to fit (whole steps keep it sharp)
                k = max(int(math.ceil(iw / float(W))), int(math.ceil(ih / float(H))))
                img = self.photo.subsample(k)
            elif iw * 2 <= W and ih * 2 <= H:    # small textures: enlarge
                k = min(W // iw, H // ih, 8)
                img = self.photo.zoom(k)
            self._shown = img
            c.create_image(W // 2, H // 2, image=img)
            return
        if not self.model:
            return
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        scale = 0.42 * min(W, H) / self.radius * self.zoom
        ox, oy = W / 2.0, H / 2.0
        P = []
        R = []
        for x, y, z in self.verts:              # turn around Y, then tilt around X
            x1 = x * cy + z * sy
            z1 = -x * sy + z * cy
            y2 = y * cp - z1 * sp
            z2 = y * sp + z1 * cp
            R.append((x1, y2, z2))
            P.append((ox + x1 * scale, oy - y2 * scale))
        tris = self.tris if limit is None else self.tris[:limit]
        lx, ly, lz = 0.35, 0.6, 0.72            # light from the upper left, towards the viewer
        out = []
        for a, b, cc, col in tris:
            ra, rb, rc = R[a], R[b], R[cc]
            ux, uy, uz = rb[0] - ra[0], rb[1] - ra[1], rb[2] - ra[2]
            vx, vy, vz = rc[0] - ra[0], rc[1] - ra[1], rc[2] - ra[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            lit = 0.32 + 0.68 * abs(nx * lx + ny * ly + nz * lz) / nl    # both sides lit
            pa, pb, pc = P[a], P[b], P[cc]
            out.append((ra[2] + rb[2] + rc[2], pa[0], pa[1], pb[0], pb[1], pc[0], pc[1], col, lit))
        out.sort(key=lambda t: t[0])           # far ones first
        wire = self.wire.get()
        for _z, x1, y1, x2, y2, x3, y3, col, lit in out:
            fill = '#%02x%02x%02x' % (int(col[0] * lit), int(col[1] * lit), int(col[2] * lit))
            if wire:
                c.create_polygon(x1, y1, x2, y2, x3, y3, fill='', outline=fill)
            else:
                c.create_polygon(x1, y1, x2, y2, x3, y3, fill=fill, outline=fill)
        if limit is None:
            c.create_text(8, 8, anchor='nw', fill='#c8ccd0',
                          text='Drag to turn  \u2022  wheel to zoom  \u2022  double-click to reset')
