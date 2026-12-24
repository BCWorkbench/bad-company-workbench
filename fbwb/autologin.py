"""Skips the sign-in screen for a private match (Bad Company 2).

The game keeps a remembered login in Documents\\BFBC2\\GameSettings.bin: AutoLogin, AccountSavedTokenUser,
AccountSavedToken and LastPersona. For a private match Workbench puts in the account it made in the emulator on this
PC, and puts the player's own values back when the match ends. The game rewrites the file while it runs, so only these
four values are changed back; everything else stays as the game left it.

File: u32 8, u32 -1, u32 13, u32 bytes after this, then until the end, per section: u32 entry count, and per entry u32
type, name, value (both: u32 length, then the bytes; texts end with a zero, which counts).
"""
import base64
import json
import os
import struct

NAMES = ('AutoLogin', 'AccountSavedToken', 'AccountSavedTokenUser', 'LastPersona')
NOTE = '.privatematch-login'


class LoginError(Exception):
    pass


def documents():
    """The Documents folder (it can be moved, for example to OneDrive)."""
    if os.name == 'nt':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def settings_file():
    return os.path.join(documents(), 'BFBC2', 'GameSettings.bin')


def parse(data):
    """[[ [type, name, value], ... ] per section]; raises LoginError unless the whole file is understood."""
    try:
        magic, _minus, _version, size = struct.unpack_from('<IIII', data, 0)
        if magic != 8 or size != len(data) - 16:
            raise LoginError('not a settings file this knows')
        pos, out = 16, []

        def item(p):
            n = struct.unpack_from('<I', data, p)[0]
            s = data[p + 4:p + 4 + n]
            if len(s) != n:
                raise LoginError('the settings file ends early')
            return s, p + 4 + n
        while pos < len(data):
            count = struct.unpack_from('<I', data, pos)[0]
            pos += 4
            rows = []
            for _e in range(count):
                kind = struct.unpack_from('<I', data, pos)[0]
                name, pos = item(pos + 4)
                value, pos = item(pos)
                rows.append([kind, name, value])
            out.append(rows)
    except struct.error:
        raise LoginError('the settings file ends early')
    return out


def build(sections, data):
    """The file again; data: the original, for its first bytes."""
    body = b''.join(struct.pack('<I', len(rows)) + b''.join(
        struct.pack('<II', k, len(n)) + n + struct.pack('<I', len(v)) + v for k, n, v in rows)
        for rows in sections)
    return data[:12] + struct.pack('<I', len(body)) + body


def _find(sections):
    """{name: its row} of the four login values, and the section they are in."""
    for rows in sections:
        got = {r[1][:-1].decode('latin-1'): r for r in rows if r[1][:-1].decode('latin-1') in NAMES}
        if got:
            return got, rows
    raise LoginError('the game has not saved a login yet; sign in once with Remember Password')


def token(name, password):
    """The remembered login the way MASE makes it (GameClient.cpp): a fixed start, then base64 of name, form feed,
    password; '=' signs at the end become '-' and '_'."""
    b = base64.b64encode(('%s\f%s' % (name, password)).encode('ascii')).decode('ascii')
    pad = len(b) - len(b.rstrip('='))
    return 'Ciyvab0tregdVsBtboIpeChe4G6uzC1v5_-SIxmvSL' + b.rstrip('=') + '-_'[:pad]


def _load(path):
    with open(path, 'rb') as fh:
        data = fh.read()
    sections = parse(data)
    if build(sections, data) != data:
        raise LoginError('the settings file could not be read exactly')
    return data, sections


def _apply(path, values):
    """values: {name: text, or None to leave out}. Writes a new file beside the old one and swaps them."""
    data, sections = _load(path)
    got, rows = _find(sections)
    for n in NAMES:
        if n not in values:
            continue
        v = values[n]
        if v is None:
            if n in got:
                rows.remove(got[n])
        elif n in got:
            got[n][2] = v.encode('latin-1') + b'\0'
        else:
            rows.append([3, n.encode('ascii') + b'\0', v.encode('latin-1') + b'\0'])
    new = build(sections, data)
    parse(new)
    with open(path + '.new', 'wb') as fh:
        fh.write(new)
    os.remove(path)
    os.rename(path + '.new', path)


def prepare(name, password, path=None):
    """Lets the game sign in by itself with this account of the local emulator. The player's own values are kept in a
    note next to the file until restore(). The game must not be running."""
    path = path or settings_file()
    if not os.path.isfile(path):
        raise LoginError('the game has not saved its settings yet')
    note = path + NOTE
    if not os.path.isfile(note):                              # a note from a match that was cut off holds the real ones
        got, _rows = _find(_load(path)[1])
        own = {n: got[n][2][:-1].decode('latin-1') if n in got else None for n in NAMES}
        with open(note, 'w') as fh:
            json.dump(own, fh)
    _apply(path, {'AutoLogin': '1', 'AccountSavedToken': token(name, password), 'AccountSavedTokenUser': name,
                  'LastPersona': name})


def restore(path=None):
    """Puts the player's own remembered login back. Returns True if there was something to put back."""
    path = path or settings_file()
    note = path + NOTE
    if not os.path.isfile(note):
        return False
    with open(note) as fh:
        own = json.load(fh)
    if os.path.isfile(path):
        _apply(path, own)
    os.remove(note)
    return True
