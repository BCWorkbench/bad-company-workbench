# -*- coding: utf-8 -*-
"""Binary .dbx -> XML text, matching the output of Frankelstner's dbx.pyw
(the converter BFBC2 Toolkit uses). Python 2.7 and 3.x."""
from __future__ import print_function

import io
import struct

HEADER = b'{binary}'
TAB = '\t'
HASHES = ("OriginalHashedWaveName", "HashedName", "HashedWaveName",
          "OnRoadMaterialNameHashes", "Hash", "Id", "CompositeMeshPartNames")


def is_binary_dbx(data):
    return data[:8] == HEADER


def _fmt_float(x):
    # Python 2's str(float): 12 significant digits, always shows a decimal point
    r = '%.12g' % x
    if 'e' not in r and '.' not in r and 'inf' not in r and 'nan' not in r:
        r += '.0'
    return r


def _intfloat(raw, name):
    iv = struct.unpack('>i', raw)[0]
    if name in HASHES:
        return str(iv)
    if iv >> 24 == 0 or iv >> 23 in (255, -1):
        return str(iv)
    return _fmt_float(float(struct.unpack('>f', raw)[0]))


def to_xml(data):
    """Returns the XML text for binary dbx bytes."""
    if not is_binary_dbx(data):
        raise ValueError('not a binary dbx file')
    f = io.BytesIO(data[8:])

    def byte():
        b = f.read(1)
        if not b:
            raise EOFError
        return ord(b)

    def r128():
        result = shift = 0
        while True:
            b = byte()
            result |= (b & 127) << shift
            shift += 7
            if not b >> 7:
                return result

    tot, _zero, rel, n = struct.unpack('>IIII', f.read(16))
    offs = struct.unpack('>' + 'I' * n, f.read(4 * n))
    lens = [offs[i + 1] - offs[i] for i in range(n - 1)] + [rel - 4 * n - offs[-1]]
    S = [f.read(l)[:-1].decode('latin-1') for l in lens]

    out = ['<?xml version="1.0"?>']
    level = 0
    open_tags = []
    try:
        while True:
            p = r128()
            if p == 0:
                level -= 1
                out.append(TAB * level + '</' + open_tags.pop() + '>')
                if level == 0:
                    break
                continue
            prefix = S[p]
            tb = byte()
            typ, na = tb >> 4, tb & 15
            attrs = [(S[r128()], S[r128()]) for _ in range(na)]
            tag = TAB * level + '<' + prefix + ''.join(' %s="%s"' % a for a in attrs)
            attrname = attrs[0][1] if attrs else ''
            if typ == 0xa:
                f.read(1)
                level += 1
                open_tags.append(prefix)
                out.append(tag + '>')
            elif typ == 2:
                c = S[r128()]
                out.append(tag + ('>' + _esc(c) + '</' + prefix + '>' if c else ' />'))
            elif typ == 7:
                nn, nl = r128(), r128()
                if nl == 4:
                    raws = [f.read(4) for _ in range(nn)]
                    vals = []
                    zero_pad = nn and nn % 4 == 0 and all(raws[i] == b'\0\0\0\0' for i in range(3, nn, 4))
                    cd_pad = nn and nn % 4 == 0 and all(raws[i] == b'\xcd\xcd\xcd\xcd' for i in range(3, nn, 4))
                    for i, r in enumerate(raws):
                        if i % 4 == 3 and zero_pad:
                            vals.append('*zero*')
                        elif i % 4 == 3 and cd_pad:
                            vals.append('*nonzero*')
                        else:
                            vals.append(_intfloat(r, attrname))
                    c = '/'.join(vals)
                elif nl == 8:
                    c = '/'.join(repr(x) for x in struct.unpack('>' + 'd' * nn, f.read(8 * nn)))
                else:
                    c = '/'.join(str(x) for x in struct.unpack('>' + 'H' * nn, f.read(2 * nn)))
                out.append(tag + '>' + c + '</' + prefix + '>')
            else:
                f.read(1)
                b = byte()
                c = {1: 'true', 0: 'false'}.get(b, str(b))
                out.append(tag + '>' + c + '</' + prefix + '>')
    except EOFError:
        pass
    return '\n'.join(out) + '\n'


def _esc(text):
    return text  # dbx.pyw writes content verbatim; keep identical output
