"""The match number of a running server, for the server browser with many maps.

When the game joins, the game and the server each name their connection after the lobby, the match number and the player,
and the names must be equal. The game uses the number of the line it picked in the list, the server its own. So before a
join goes on, the running server is told which number the game will use. Only the running program is changed, never a file.
"""
import os
import re
import struct

# mov edx, [ecx+0C0h] (the match number), between code that is the same in every build of the server we have seen
SPOTS = tuple(re.compile(re.escape(a) + b'(' + re.escape(b'\x8b\x91\xc0\x00\x00\x00') + b')' + re.escape(c), re.S) for a, c in (
    (b'\x8b\x4e\x08', b'\x50\x8b\x81\xbc\x00\x00\x00\x52\x50'),
    (b'\x8b\x44\x24\x04', b'\x56\x8b\x74\x24\x0c\x50\x8b\x81\xbc\x00\x00\x00\x52\x50')))
OLD = b'\x8b\x91\xc0\x00\x00\x00'


def new(number):
    return b'\xba' + struct.pack('<I', number) + b'\x90'           # mov edx, number; nop


def spots(program):
    """Where the running program holds the match number: addresses, or [] for a server program we do not know."""
    try:
        with open(program, 'rb') as fh:
            d = fh.read()
        pe = struct.unpack('<I', d[0x3c:0x40])[0]
        if d[pe:pe + 4] != b'PE\0\0' or struct.unpack('<H', d[pe + 24:pe + 26])[0] != 0x10b:
            return []
        count, opt = struct.unpack('<H', d[pe + 6:pe + 8])[0], struct.unpack('<H', d[pe + 20:pe + 22])[0]
        base = struct.unpack('<I', d[pe + 52:pe + 56])[0]
        if struct.unpack('<H', d[pe + 94:pe + 96])[0] & 0x40:      # loads at a different place every time
            return []
        found = []
        for i, pat in enumerate(SPOTS):
            hits = [m.start(1) for m in pat.finditer(d)]
            if len(hits) != 1:
                if i == 0:
                    return []
                continue
            for s in range(count):
                q = pe + 24 + opt + 40 * s
                va, rsize, raw = struct.unpack('<III', d[q + 12:q + 24])
                if raw <= hits[0] < raw + rsize:
                    found.append(base + va + hits[0] - raw)
        return found
    except (IOError, OSError, struct.error, IndexError):
        return []


class _Windows(object):
    def __init__(self, pid):
        import ctypes
        from ctypes import wintypes as w
        self.c, k = ctypes, ctypes.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.restype, k.OpenProcess.argtypes = w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]
        k.CloseHandle.argtypes = [w.HANDLE]
        k.ReadProcessMemory.argtypes = [w.HANDLE, w.LPCVOID, w.LPVOID, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        k.WriteProcessMemory.argtypes = [w.HANDLE, w.LPVOID, w.LPCVOID, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        k.VirtualProtectEx.argtypes = [w.HANDLE, w.LPVOID, ctypes.c_size_t, w.DWORD, ctypes.POINTER(w.DWORD)]
        k.FlushInstructionCache.argtypes = [w.HANDLE, w.LPCVOID, ctypes.c_size_t]
        self.k, self.dword = k, w.DWORD
        self.h = k.OpenProcess(0x0008 | 0x0010 | 0x0020, False, pid)       # change, read and write memory
        if not self.h:
            raise OSError('Windows did not allow it (error %d)' % ctypes.get_last_error())

    def read(self, at, n):
        buf, got = self.c.create_string_buffer(n), self.c.c_size_t()
        if not self.k.ReadProcessMemory(self.h, at, buf, n, self.c.byref(got)) or got.value != n:
            raise OSError('its memory could not be read (error %d)' % self.c.get_last_error())
        return buf.raw

    def write(self, at, data):
        was, got = self.dword(), self.c.c_size_t()
        if not self.k.VirtualProtectEx(self.h, at, len(data), 0x40, self.c.byref(was)):
            raise OSError('its memory is locked (error %d)' % self.c.get_last_error())
        ok = self.k.WriteProcessMemory(self.h, at, data, len(data), self.c.byref(got))
        why = self.c.get_last_error()
        self.k.VirtualProtectEx(self.h, at, len(data), was.value, self.c.byref(was))
        self.k.FlushInstructionCache(self.h, at, len(data))
        if not ok or got.value != len(data):
            raise OSError('its memory could not be written (error %d)' % why)

    def close(self):
        self.k.CloseHandle(self.h)


class _Linux(object):
    """For our own tests (the server under Wine)."""
    def __init__(self, pid):
        self.f = open('/proc/%d/mem' % pid, 'r+b', 0)

    def read(self, at, n):
        self.f.seek(at)
        return self.f.read(n)

    def write(self, at, data):
        self.f.seek(at)
        self.f.write(data)

    def close(self):
        self.f.close()


def _open(pid):
    return (_Windows if os.name == 'nt' else _Linux)(pid)


# Which half of the game the server says it is, "BC2" or "VIETNAM" (GameModID in its options). It loads the maps of both
# when the admin port asks for them, but the game goes by this name. A pointer to its options, then an EASTL string.
OPTIONS, NAME_AT = 0x19c4cc0 + 0x54, 0x120
# "Is this map in the list of this playlist?" (ServerMapList::isMapAvailableInPlayList): the list is the one of the half the
# server started with. The question starts with a list of names (does the server have such a map at all?), also of that half
# only. The picked map's name is put there, over a long one that is not needed now. After that the answer is yes.
MAPS, NAMES = 0x43298, 0x14
LISTED = 0x9eecfe
ASK = b'\x8d\x4c\x24\x1c\x51\x8b\x4f\x2c\xe8\xc5\xab\xcb\x00\x8b\x4c\x24\x1c'
YES = b'\x5f\x5e\x5d\x5b\x81\xc4\xcc\x00\x00\x00\xb0\x01\xc2\x04\x00'            # its own way out, with al = 1
HALVES = (b'BC2', b'VIETNAM')


def set_half(pid, half, level):
    """Tells the running server (R34) which half of the game it is now, for this map. None, or why it did not work.
    The name has room for eight letters either way."""
    half = half.encode('ascii')
    try:
        m = _open(pid)
    except (OSError, IOError, ValueError) as ex:
        return str(ex)
    try:
        at = struct.unpack('<I', m.read(OPTIONS, 4))[0] + NAME_AT
        first, last, room = struct.unpack('<III', m.read(at, 12))
        if not first or not 0 <= last - first <= 7 or room < last or m.read(first, last - first) not in HALVES:
            return 'the server program in memory looks different'
        if room - first < len(half) + 1:
            return 'there is no room for the name'
        if m.read(LISTED, len(ASK)) not in (ASK, YES + ASK[len(YES):]):
            return 'the server program in memory looks different'
        maps = struct.unpack('<I', m.read(at - NAME_AT + MAPS, 4))[0]
        begin, end = struct.unpack('<II', m.read(maps + NAMES, 8))
        want = b'Levels/' + level.upper().encode('ascii')
        names = []
        for i in range(begin, end, 12) if 0 < end - begin <= 12 * 500 and (end - begin) % 12 == 0 else ():
            a, b, c = struct.unpack('<III', m.read(i, 12))
            text = m.read(a, b - a) if 0 < b - a < 80 else b''
            if not text.lower().startswith(b'levels/'):
                return 'the list of maps in memory looks different'
            names.append((c - a, i, a, text))
        if not names:
            return 'the list of maps in memory looks different'
        if want.lower() not in [t.lower() for _r, _i, _a, t in names]:
            room_, i, a, _t = max(names)
            if room_ < len(want) + 1:
                return 'there is no room for the map'
            m.write(a, want + b'\0')
            m.write(i + 4, struct.pack('<I', a + len(want)))
        m.write(LISTED, YES)
        m.write(first, half + b'\0')
        m.write(at + 4, struct.pack('<I', first + len(half)))
        return None
    except (OSError, IOError, ValueError, struct.error) as ex:
        return str(ex)
    finally:
        m.close()


def set_number(pid, places, number):
    """Makes the server use this match number for the next join. None, or why it did not work."""
    if not places:
        return 'this server program is not known'
    try:
        m = _open(pid)
    except (OSError, IOError, ValueError) as ex:
        return str(ex)
    try:
        for at in places:                                  # look at all of them before changing one
            now = m.read(at, 6)
            if now != OLD and not (now[:1] == b'\xba' and now[5:] == b'\x90'):
                return 'the server program in memory looks different'
        for at in places:
            m.write(at, new(number))
            if m.read(at, 6) != new(number):
                return 'the change did not stay'
        return None
    except (OSError, IOError, ValueError) as ex:
        return str(ex)
    finally:
        m.close()
