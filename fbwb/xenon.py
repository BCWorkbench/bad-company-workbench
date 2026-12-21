"""Xbox 360 (Xenon) texture layout: big-endian words, stored in tiles.

Bad Company 1's recomp keeps the Xbox texture data. Each texture's top-level picture comes first,
padded to 32 x 32 blocks; smaller mip levels follow. The tile order is the standard Xbox 360 one
(as XGAddress2DTiledX / Y compute it).
"""


def _log_bpp(pitch):
    return (pitch >> 2) + ((pitch >> 1) >> (pitch >> 2))


def tiled_xy(offset, width, pitch):
    """(x, y) in blocks of the block stored at index `offset` of a tiled surface `width` blocks wide."""
    aligned = (width + 31) & ~31
    lb = _log_bpp(pitch)
    ob = offset << lb
    ot = ((ob & ~4095) >> 3) + ((ob & 1792) >> 2) + (ob & 63)
    om = ot >> (7 + lb)
    # x
    macro_x = (om % (aligned >> 5)) << 2
    tile = (((ot >> (5 + lb)) & 2) + (ob >> 6)) & 3
    x = ((macro_x + tile) << 3) + (((((ot >> 1) & ~15) + (ot & 15)) & ((pitch << 3) - 1)) >> lb)
    # y
    macro_y = (om // (aligned >> 5)) << 2
    tile = ((ot >> (6 + lb)) & 1) + ((ob & 2048) >> 10)
    y = ((macro_y + tile) << 3) + ((((ot & (((pitch << 6) - 1) & ~31)) + ((ot & 15) << 1)) >> (3 + lb)) & ~1) \
        + ((ot & 16) >> 4)
    return x, y


def padded_size(bw, bh, pitch):
    """Bytes the top level takes: block counts rounded up to 32."""
    return ((bw + 31) & ~31) * ((bh + 31) & ~31) * pitch


def untile(data, bw, bh, pitch, swap):
    """Linear copy of a tiled surface bw x bh blocks of `pitch` bytes. swap: 2 or 4 = byte-swap that word size."""
    aw, ah = (bw + 31) & ~31, (bh + 31) & ~31
    out = bytearray(bw * bh * pitch)
    n = min(aw * ah, len(data) // pitch)
    for i in range(n):
        x, y = tiled_xy(i, aw, pitch)
        if x < bw and y < bh:
            s = i * pitch
            o = (y * bw + x) * pitch
            out[o:o + pitch] = data[s:s + pitch]
    if swap == 2:
        out[0::2], out[1::2] = out[1::2], out[0::2]
    elif swap == 4:
        a, b, c, d = out[0::4], out[1::4], out[2::4], out[3::4]
        out[0::4], out[1::4], out[2::4], out[3::4] = d, c, b, a
    return out
