"""EA-XAS v1, the codec of Bad Company 2's sound effects: a decoder that matches vgmstream sample for sample, an
encoder, the EA SPS block layout, and replacing a sound's audio with a WAV (same length, so nothing else in the
file changes). Python 2.7 and 3.x."""
from __future__ import division
import struct
import wave
COEF = [(0.0, 0.0), (0.9375, 0.0), (1.796875, -0.8125), (1.53125, -0.859375)]

def clamp16(v):
    return -32768 if v < -32768 else 32767 if v > 32767 else v

def _ifloat(x):           # C: int = float  (truncates toward zero)
    return int(x)

def decode_frame(fr):
    fr = bytearray(fr)
    out = []
    for g in range(4):
        h = struct.unpack_from('<I', fr, g*4)[0]
        c1, c2 = COEF[h & 0xF] if (h & 0xF) < 4 else (0.0, 0.0)
        hist2 = struct.unpack('<h', struct.pack('<H', h & 0xFFF0))[0]
        hist1 = struct.unpack('<h', struct.pack('<H', (h >> 16) & 0xFFF0))[0]
        shift = (h >> 16) & 0xF
        out += [hist2, hist1]
        for row in range(15):
            b = fr[16 + row*4 + g]
            for nib in ((b >> 4) & 0xF, b & 0xF):
                s = struct.unpack('<h', struct.pack('<H', (nib << 12) & 0xFFFF))[0] >> shift
                s = clamp16(_ifloat(s + hist1*c1 + hist2*c2))
                out.append(s); hist2, hist1 = hist1, s
    return out

def encode_frame(x):
    """128 samples -> 0x4c bytes."""
    x = list(x) + [0]*(128-len(x))
    fr = bytearray(0x4c)
    for g in range(4):
        seg = x[g*32:(g+1)*32]
        h2 = clamp16(seg[0]) & 0xFFF0; h1 = clamp16(seg[1]) & 0xFFF0
        s2 = struct.unpack('<h', struct.pack('<H', h2))[0]; s1 = struct.unpack('<h', struct.pack('<H', h1))[0]
        best = None
        for ci in range(4):
            c1, c2 = COEF[ci]
            for shift in range(13):
                hist1, hist2 = s1, s2; err = 0; nibs = []
                for t in seg[2:]:
                    pred = hist1*c1 + hist2*c2
                    # pick the nibble giving the closest decoded value
                    q = int(round((t - pred) / float(1 << (12-shift))))
                    q = max(-8, min(7, q))
                    cand = []
                    for qq in (q-1, q, q+1):
                        if -8 <= qq <= 7:
                            v = clamp16(_ifloat(((qq << 12) >> shift) + pred))
                            cand.append((abs(v-t), qq, v))
                    e, qq, v = min(cand)
                    err += e*e; nibs.append(qq & 0xF); hist2, hist1 = hist1, v
                    if best and err >= best[0]: break
                else:
                    if best is None or err < best[0]:
                        best = (err, ci, shift, nibs)
        err, ci, shift, nibs = best
        struct.pack_into('<I', fr, g*4, (h2 | ci) | ((h1 | shift) << 16))
        for row in range(15):
            fr[16 + row*4 + g] = (nibs[2*row] << 4) | nibs[2*row+1]
    return bytes(fr)

def walk(d, p):
    d = bytearray(d)
    """Blocks of one SPS stream starting at p: [(kind, offset, size)] up to and including the end block."""
    out = []
    while p < len(d) - 4:
        k = d[p]; size = struct.unpack('>I', b'\0' + bytes(d[p+1:p+4]))[0]
        out.append((k, p, size)); p += size
        if k == 0x45: break
    return out

def stream_info(d, p):
    d = bytes(d)
    h = struct.unpack('>I', d[p+4:p+8])[0]
    codec = (h >> 24) & 0xF; ch = ((h >> 18) & 0x3F) + 1; rate = h & 0x3FFFF
    return codec, ch, rate

def decode_stream(d, p):
    d = bytearray(d)
    codec, ch, rate = stream_info(d, p); assert codec == 4
    chans = [[] for _ in range(ch)]
    for k, o, size in walk(d, p):
        if k != 0x44: continue
        ns = struct.unpack('>I', bytes(d[o+4:o+8]))[0]; q = o + 8; got = 0
        while got < ns:
            for c in range(ch):
                chans[c] += decode_frame(bytes(d[q:q+0x4c]))[:min(128, ns-got)]; q += 0x4c
            got += 128
    return chans, rate

def encode_stream_into(d, p, chans):
    """Re-encodes the stream at p in place (same blocks and sample counts)."""
    d = bytearray(d); codec, ch, rate = stream_info(d, p); pos = 0
    for k, o, size in walk(d, p):
        if k != 0x44: continue
        ns = struct.unpack('>I', bytes(d[o+4:o+8]))[0]; q = o + 8; got = 0
        while got < ns:
            for c in range(ch):
                d[q:q+0x4c] = encode_frame(chans[c][pos+got:pos+got+128]); q += 0x4c
            got += 128
        pos += ns
    return bytes(d)

def streams(d):
    """Offsets of the SPS streams (variations) in a Wave resource."""
    d = bytes(d)
    out = []; p = d.find(b'\x48\x00\x00\x0c')
    while p >= 0:
        bl = walk(d, p)
        if not bl or bl[-1][0] != 0x45:
            break
        out.append(p); p = d.find(b'\x48\x00\x00\x0c', bl[-1][1] + bl[-1][2])
    return out


class XasError(Exception):
    pass


def check(d):
    """[(channels, rate, samples)] of an EA-XAS sound; XasError if it is not one Workbench can rewrite."""
    ps = streams(d)
    if not ps:
        raise XasError('This is not a sound Workbench can rewrite (no EA sound streams in it).')
    out = []
    for p in ps:
        codec, ch, rate = stream_info(d, p)
        if codec != 4:
            raise XasError('This sound uses %s; Workbench can only rewrite EA-XAS sounds (most effects and weapon '
                           'sounds) so far.' % {5: 'EALayer3 (music and long speech)', 6: 'EALayer3',
                                                 7: 'EALayer3'}.get(codec, 'codec %d' % codec))
        n = sum(struct.unpack('>I', bytes(bytearray(d)[o+4:o+8]))[0] for k, o, s in walk(d, p) if k == 0x44)
        out.append((ch, rate, n))
    return out


def read_wav(path):
    """(channels as lists of 16-bit samples, rate) of a PCM .wav (8, 16, 24 or 32-bit)."""
    w = wave.open(path, 'rb')
    try:
        ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = bytearray(w.readframes(n))
    finally:
        w.close()
    vals = []
    if sw == 1:
        vals = [(b - 128) << 8 for b in raw]
    elif sw == 2:
        vals = list(struct.unpack('<%dh' % (len(raw) // 2), bytes(raw)))
    elif sw in (3, 4):
        for i in range(0, len(raw) - sw + 1, sw):
            v = int.from_bytes(bytes(raw[i:i+sw]), 'little', signed=True) if hasattr(int, 'from_bytes') else \
                struct.unpack('<i', (b'\0' * (4 - sw)) + bytes(raw[i:i+sw]))[0]
            vals.append(v >> (8 * sw - 16))
    else:
        raise XasError('Unsupported WAV sample size.')
    return [vals[c::ch] for c in range(ch)], rate


def fit(chans, rate, want_ch, want_rate, length):
    """Channels converted to want_ch, resampled to want_rate, trimmed or padded with silence to length."""
    if len(chans) != want_ch:
        mono = [sum(v) // len(chans) for v in zip(*chans)]
        chans = [mono] * want_ch
    out = []
    step = rate / float(want_rate)
    for c in chans:
        r = []
        for i in range(length):
            x = i * step
            k = int(x)
            if k + 1 < len(c):
                f = x - k
                r.append(clamp16(int(c[k] * (1 - f) + c[k + 1] * f)))
            elif k < len(c):
                r.append(c[k])
            else:
                r.append(0)
        out.append(r)
    return out


def replace_with_wav(d, wav_path, progress=None):
    """The sound d with every variation's audio replaced by the WAV (fitted to that variation's length)."""
    info = check(d)
    chans, rate = read_wav(wav_path)
    for i, p in enumerate(streams(d)):
        ch, srate, n = info[i]
        d = encode_stream_into(d, p, fit(chans, rate, ch, srate, n))
        if progress:
            progress(i + 1, len(info))
    return bytes(d)
