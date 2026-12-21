"""Decode Frostbite 1 textures for previewing (Bad Company 2 PC ITexture, Bad Company 1 XenonTexture). Pure Python, 2.7 and 3.

decode(data) -> (width, height, rgba bytearray, info text) for the largest mip level that fits the
preview size, or raises TextureError. to_ppm(...) turns that into image data Tk can show on any version.
"""
import struct

from . import xenon


class TextureError(Exception):
    pass


# ITexture format numbers (header word 2) -> (name, decoder, bytes per 4x4 block or per pixel)
FORMATS = {
    0: 'DXT1', 1: 'DXT3', 2: 'DXT5', 9: 'ARGB8888', 10: 'L8',
    18: 'DXT1 normal map', 19: 'DXT5 normal map', 20: 'DXT5 normal map RA',
}


def _c565(c):
    r = (c >> 11) & 31
    g = (c >> 5) & 63
    b = c & 31
    return (r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)


def _color_block(d, o, out, w, bx, by, dxt1):
    c0, c1, bits = struct.unpack_from('<HHI', d, o)
    r0, g0, b0 = _c565(c0)
    r1, g1, b1 = _c565(c1)
    if c0 > c1 or not dxt1:
        pal = ((r0, g0, b0, 255), (r1, g1, b1, 255),
               ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3, 255),
               ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3, 255))
    else:
        pal = ((r0, g0, b0, 255), (r1, g1, b1, 255),
               ((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2, 255), (0, 0, 0, 0))
    for y in range(4):
        row = ((by * 4 + y) * w + bx * 4) * 4
        for x in range(4):
            p = pal[(bits >> (2 * (y * 4 + x))) & 3]
            i = row + x * 4
            out[i] = p[0]
            out[i + 1] = p[1]
            out[i + 2] = p[2]
            out[i + 3] = p[3]


def _alpha_values(a0, a1):
    if a0 > a1:
        return [a0, a1] + [((7 - k) * a0 + k * a1) // 7 for k in range(1, 7)]
    return [a0, a1] + [((5 - k) * a0 + k * a1) // 5 for k in range(1, 5)] + [0, 255]


def _bc4_block(d, o):
    """16 values (0-255) of one BC4/DXT5-alpha block."""
    a0, a1 = d[o], d[o + 1]
    vals = _alpha_values(a0, a1)
    bits = d[o + 2] | (d[o + 3] << 8) | (d[o + 4] << 16) | (d[o + 5] << 24) | (d[o + 6] << 32) | (d[o + 7] << 40)
    return [vals[(bits >> (3 * k)) & 7] for k in range(16)]


def _decode_blocks(d, w, h, fmt):
    out = bytearray(w * h * 4)
    bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
    pw, ph = bw * 4, bh * 4
    buf = bytearray(pw * ph * 4) if (pw, ph) != (w, h) else out
    o = 0
    for by in range(bh):
        for bx in range(bw):
            if fmt in ('DXT1', 'DXT1 normal map'):
                _color_block(d, o, buf, pw, bx, by, True)
                o += 8
            elif fmt == 'DXT3':
                _color_block(d, o + 8, buf, pw, bx, by, False)
                for k in range(16):
                    a = (d[o + k // 2] >> (4 * (k & 1))) & 15
                    buf[((by * 4 + k // 4) * pw + bx * 4 + k % 4) * 4 + 3] = a * 17
                o += 16
            elif fmt == 'DXT5':
                alpha = _bc4_block(d, o)
                _color_block(d, o + 8, buf, pw, bx, by, False)
                for k in range(16):
                    buf[((by * 4 + k // 4) * pw + bx * 4 + k % 4) * 4 + 3] = alpha[k]
                o += 16
            elif fmt in ('DXT5 normal map', 'DXT5 normal map RA'):   # 2 channels kept; Z rebuilt
                al = _bc4_block(d, o)
                col = bytearray(64)
                _color_block(d, o + 8, col, 4, 0, 0, False)
                for k in range(16):
                    if fmt == 'DXT5 normal map':     # X in alpha, Y in green
                        gx, gy = al[k], col[k * 4 + 1]
                    else:                            # X in red, Y in alpha
                        gx, gy = col[k * 4], al[k]
                    x = gx / 127.5 - 1.0
                    y = gy / 127.5 - 1.0
                    z = 1.0 - x * x - y * y
                    z = z ** 0.5 if z > 0 else 0.0
                    i = ((by * 4 + k // 4) * pw + bx * 4 + k % 4) * 4
                    buf[i] = gx
                    buf[i + 1] = gy
                    buf[i + 2] = int((z + 1.0) * 127.5)
                    buf[i + 3] = 255
                o += 16
            elif fmt == 'BC4':                      # one channel, shown as grey
                gg = _bc4_block(d, o)
                for k in range(16):
                    i = ((by * 4 + k // 4) * pw + bx * 4 + k % 4) * 4
                    buf[i] = buf[i + 1] = buf[i + 2] = gg[k]
                    buf[i + 3] = 255
                o += 8
            elif fmt == 'DXN normal map':
                rr = _bc4_block(d, o)
                gg = _bc4_block(d, o + 8)
                for k in range(16):
                    x = rr[k] / 127.5 - 1.0
                    y = gg[k] / 127.5 - 1.0
                    z = 1.0 - x * x - y * y
                    z = z ** 0.5 if z > 0 else 0.0
                    i = ((by * 4 + k // 4) * pw + bx * 4 + k % 4) * 4
                    buf[i] = rr[k]
                    buf[i + 1] = gg[k]
                    buf[i + 2] = int((z + 1.0) * 127.5)
                    buf[i + 3] = 255
                o += 16
            else:
                raise TextureError('Unknown format %s' % fmt)
    if buf is not out:
        for y in range(h):
            out[y * w * 4:(y + 1) * w * 4] = buf[y * pw * 4:y * pw * 4 + w * 4]
    return out


def header(data):
    if len(data) < 92:
        raise TextureError('Too small to be a texture.')
    h = struct.unpack_from('<23I', data, 0)
    return {'version': h[0], 'format': h[2], 'kind': h[3], 'width': h[4], 'height': h[5],
            'mips': h[7], 'sizes': list(h[8:8 + max(0, min(h[7], 15))])}


# Xbox 360 (Bad Company 1 recomp XenonTexture) format numbers -> (name, bytes per block or pixel, word swap)
XENON_FORMATS = {
    0: ('DXT1', 8, 2), 1: ('DXT3', 16, 2), 2: ('DXT5', 16, 2), 3: ('BC4', 8, 2),
    5: ('ARGB4444', 2, 2), 9: ('ARGB8888', 4, 4), 10: ('L8', 1, 0),
    18: ('DXN normal map', 16, 2), 19: ('DXT5 normal map', 16, 2), 20: ('DXT5 normal map RA', 16, 2),
}
XENON_NAMES = {'BC4': 'DXT5A (one channel)', 'ARGB4444': 'ARGB4444 (terrain mask layers)'}


def _shrink(w, h, rgba, max_size):
    """Nearest-pixel shrink so the longer side is at most max_size."""
    step = 1
    while max(w, h) // step > max_size:
        step *= 2
    if step == 1:
        return w, h, rgba
    nw, nh = max(1, w // step), max(1, h // step)
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        row = (y * step) * w
        for x in range(nw):
            i = (row + x * step) * 4
            o = (y * nw + x) * 4
            out[o:o + 4] = rgba[i:i + 4]
    return nw, nh, out


def _decode_xenon(data, max_size):
    hd = struct.unpack_from('>23I', data)
    fmt = XENON_FORMATS.get(hd[2])
    if fmt is None:
        raise TextureError('Xbox texture format %d is not supported for preview yet.' % hd[2])
    name, pitch, swap = fmt
    w, h = hd[4], hd[5]
    if not w or not h:
        raise TextureError('Unsupported texture layout.')
    raw = data[92:]
    if name in ('ARGB4444', 'ARGB8888', 'L8'):
        lin = xenon.untile(raw, w, h, pitch, swap)
        rgba = bytearray(w * h * 4)
        if name == 'L8':
            rgba[0::4] = rgba[1::4] = rgba[2::4] = lin[:w * h]
            rgba[3::4] = b'\xff' * (w * h)
        elif name == 'ARGB8888':                   # after the swap: B, G, R, A
            rgba[0::4], rgba[1::4], rgba[2::4], rgba[3::4] = lin[2::4], lin[1::4], lin[0::4], lin[3::4]
        else:
            for i in range(w * h):
                v = lin[i * 2] | (lin[i * 2 + 1] << 8)
                o = i * 4
                rgba[o] = ((v >> 8) & 15) * 17
                rgba[o + 1] = ((v >> 4) & 15) * 17
                rgba[o + 2] = (v & 15) * 17
                rgba[o + 3] = 255
    else:
        bw, bh = max(1, (w + 3) // 4), max(1, (h + 3) // 4)
        if len(raw) < min(xenon.padded_size(bw, bh, pitch), bw * bh * pitch):
            raise TextureError('This texture looks cut short.')
        rgba = _decode_blocks(xenon.untile(raw, bw, bh, pitch, swap), w, h, name)
    info = 'Xbox %s, %d x %d, %d mip levels' % (XENON_NAMES.get(name, name), w, h, hd[7])
    sw, sh, rgba = _shrink(w, h, rgba, max_size)
    if (sw, sh) != (w, h):
        info += ' (showing %d x %d)' % (sw, sh)
    return sw, sh, rgba, info


def decode(data, max_size=512):
    """(w, h, rgba, info) of the largest mip whose sides are <= max_size."""
    data = bytearray(data)
    if len(data) >= 92 and data[0:4] == bytearray(b'\x00\x00\x00\x03'):
        return _decode_xenon(data, max_size)
    hd = header(data)
    fmt = FORMATS.get(hd['format'])
    if fmt is None:
        raise TextureError('Texture format %d is not supported for preview yet.' % hd['format'])
    if hd['kind'] not in (0, 1, 2, 3) or hd['width'] == 0 or hd['height'] == 0:
        raise TextureError('Unsupported texture layout.')
    w, h, off = hd['width'], hd['height'], 92
    level = 0
    for i, size in enumerate(hd['sizes']):
        if max(w, h) <= max_size or i == len(hd['sizes']) - 1:
            level = i
            break
        off += size
        w, h = max(1, w // 2), max(1, h // 2)
    if off + hd['sizes'][level] > len(data):
        raise TextureError('This texture looks cut short.')
    chunk = data[off:off + hd['sizes'][level]]
    if fmt == 'L8':
        rgba = bytearray(w * h * 4)
        for i in range(min(len(chunk), w * h)):
            v = chunk[i]
            rgba[i * 4] = rgba[i * 4 + 1] = rgba[i * 4 + 2] = v
            rgba[i * 4 + 3] = 255
    elif fmt == 'ARGB8888':
        rgba = bytearray(w * h * 4)
        for i in range(0, min(len(chunk), w * h * 4), 4):      # stored B, G, R, A
            rgba[i] = chunk[i + 2]
            rgba[i + 1] = chunk[i + 1]
            rgba[i + 2] = chunk[i]
            rgba[i + 3] = chunk[i + 3]
    else:
        rgba = _decode_blocks(chunk, w, h, fmt)
    info = '%s, %d x %d, %d mip levels' % (fmt, hd['width'], hd['height'], hd['mips'])
    if (w, h) != (hd['width'], hd['height']):
        info += ' (showing %d x %d)' % (w, h)
    return w, h, rgba, info


def to_ppm(w, h, rgba, alpha=True, checker=8):
    """P6 image data; transparent parts are shown over a grey checkerboard."""
    out = bytearray(w * h * 3)
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 4
            a = rgba[i + 3] if alpha else 255
            o = (y * w + x) * 3
            if a == 255:
                out[o] = rgba[i]
                out[o + 1] = rgba[i + 1]
                out[o + 2] = rgba[i + 2]
            else:
                bg = 200 if ((x // checker) + (y // checker)) & 1 else 150
                out[o] = (rgba[i] * a + bg * (255 - a)) // 255
                out[o + 1] = (rgba[i + 1] * a + bg * (255 - a)) // 255
                out[o + 2] = (rgba[i + 2] * a + bg * (255 - a)) // 255
    return ('P6 %d %d 255\n' % (w, h)).encode('ascii') + bytes(out)
