"""Read Frostbite 1 mesh data (MeshData: *_Mesh_lodN_data) for previewing. Pure Python, 2.7 and 3.

Bad Company 2 PC files are little-endian; the Bad Company 1 Xbox 360 files are big-endian. Positions are
three floats or four half floats (the 4th is always +-1), worked out per part.
"""
import struct


class MeshError(Exception):
    pass


SKIP_WORDS = ('zonly', 'shadow', 'occluder', 'blurred')


def _half(h):
    s = (h >> 15) & 1
    e = (h >> 10) & 31
    m = h & 1023
    if e == 0:
        v = (m / 1024.0) * 2.0 ** -14
    elif e == 31:
        v = float('inf')
    else:
        v = (1 + m / 1024.0) * 2.0 ** (e - 15)
    return -v if s else v


def _parse_header(d, E):
    n = d[6]
    p = 7
    parts = []
    for _ in range(n):
        z = d.index(0, p)
        name = bytes(d[p:z]).decode('latin-1')
        p = z + 1
        prims, verts, istart, voff = struct.unpack_from(E + '4I', d, p)
        p += 16
        stride = d[p]
        cnt = struct.unpack_from(E + 'H', d, p + 4)[0]
        p += 6 + cnt * 2
        if not (0 < stride <= 128) or prims > 5000000 or verts > 5000000 or cnt > 512:
            raise ValueError('implausible')
        parts.append({'name': name, 'prims': prims, 'verts': verts, 'istart': istart, 'voff': voff,
                      'stride': stride})
    return parts, p


def parse(data):
    """[{'name', 'verts', 'prims', 'istart', 'voff', 'stride'}], vertex base, index base, endian, bytes, index size."""
    d = bytearray(data)
    if len(d) < 8 or d[6] == 0:
        raise MeshError('Too small to be mesh data.')
    for E in ('<', '>'):
        try:
            parts, p = _parse_header(d, E)
        except (ValueError, struct.error):
            continue
        # parts can share vertex and index data (depth-only copies): use the furthest any part reaches
        vbytes = max(x['voff'] + x['verts'] * x['stride'] for x in parts)
        icount = max(x['istart'] + x['prims'] * 3 for x in parts)
        for isz in (2, 4):
            ibase = len(d) - icount * isz
            base = ibase - vbytes
            if base >= p:
                return parts, base, ibase, E, d, isz
    raise MeshError('This mesh data has a layout Workbench does not know yet.')


def _positions(d, E, start, count, stride):
    """Read positions; tries 4 half floats first (4th = +-1), else 3 floats."""
    sample = [struct.unpack_from(E + '4H', d, start + k * stride) for k in range(0, count, max(1, count // 25))]
    halves = all(abs(abs(_half(s[3])) - 1.0) < 1e-3 for s in sample) if stride >= 8 else False
    out = []
    if halves:
        fmt = E + '3H'
        for k in range(count):
            a, b, c = struct.unpack_from(fmt, d, start + k * stride)
            out.append((_half(a), _half(b), _half(c)))
    else:
        fmt = E + '3f'
        for k in range(count):
            out.append(struct.unpack_from(fmt, d, start + k * stride))
    return out


def load(data, max_tris=None):
    """{'parts': [(name, positions, triangles)], 'tris': total, 'verts': total, 'skipped': [...]}"""
    parts, base, ibase, E, d, isz = parse(data)
    out, skipped, tris, verts = [], [], 0, 0
    keep, need = [], {}
    for x in parts:
        low = x['name'].lower()
        if x['stride'] <= 16 or any(w in low for w in SKIP_WORDS) or x['prims'] == 0:
            skipped.append(x['name'])
            continue
        idx = struct.unpack_from(E + '%d%s' % (x['prims'] * 3, 'H' if isz == 2 else 'I'), d, ibase + x['istart'] * isz)
        keep.append((x, idx))
        # parts can share one vertex block (same start); their indices count from that start
        key = (x['voff'], x['stride'])
        need[key] = max(need.get(key, 0), x['verts'], (max(idx) + 1) if idx else 0)
    blocks = {}
    for (voff, stride), count in need.items():
        count = min(count, (ibase - base - voff) // stride)
        blocks[(voff, stride)] = _positions(d, E, base + voff, count, stride)
        verts += count
    for x, idx in keep:
        pos = blocks[(x['voff'], x['stride'])]
        nv = len(pos)
        tri = [(idx[i], idx[i + 1], idx[i + 2]) for i in range(0, len(idx) - 2, 3)
               if idx[i] < nv and idx[i + 1] < nv and idx[i + 2] < nv]
        if tri:
            out.append((x['name'], pos, tri))
            tris += len(tri)
    if not out:
        raise MeshError('This mesh has no visible parts (only shadow or depth parts).')
    span = 0.0
    for _n, pos, _t in out:
        for v in pos[::max(1, len(pos) // 50)]:
            for c in v:
                if c != c or abs(c) > 1e5:          # NaN or absurd: positions are stored some other way
                    raise MeshError('The positions in this mesh are stored in a way Workbench does not read yet.')
    return {'parts': out, 'tris': tris, 'verts': verts, 'skipped': skipped}


def lod_names(name):
    """Possible mesh-data file names for a mesh-set or mesh-data file name, best detail first."""
    base = name[:-4] if name.lower().endswith('.res') else name
    low = base.lower()
    import re
    m = re.match(r'(.*_mesh(?:3p)?)(?:_lod\d+_data)?$', base, re.I)
    stem = m.group(1) if m else base
    return [stem + '_lod%d_data.res' % i for i in range(5)]


MATERIAL_COLORS = (
    (('glass', 'window', 'lens', 'scope_glass'), (150, 185, 205)),
    (('rubber', 'tyre', 'tire', 'track'), (55, 55, 55)),
    (('plastic', 'polymer', 'grip'), (70, 72, 70)),
    (('wood', 'plank', 'log', 'timber', 'bark', 'stock'), (130, 95, 60)),
    (('metal', 'steel', 'iron', 'barrel', 'chrome'), (150, 152, 155)),
    (('cloth', 'fabric', 'canvas', 'tarp', 'strap', 'pouch', 'kit', 'uniform', 'jacket', 'pants', 'body'),
     (105, 110, 80)),
    (('head', 'face', 'skin', 'hand', 'arm'), (190, 150, 125)),
    (('leaf', 'leaves', 'grass', 'bush', 'tree', 'vegetation', 'foliage'), (85, 120, 60)),
    (('concrete', 'brick', 'stone', 'rock', 'wall', 'cement'), (150, 145, 135)),
)


def color_for(name, i):
    low = name.lower()
    for words, col in MATERIAL_COLORS:
        if any(w in low for w in words):
            return col
    pal = ((128, 132, 110), (120, 125, 130), (140, 125, 100), (105, 118, 95), (130, 130, 130))
    return pal[i % len(pal)]
