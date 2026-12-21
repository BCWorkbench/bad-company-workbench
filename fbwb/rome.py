"""Project Rome (Venice Unleashed's online service for Bad Company 2): find it, check it, turn it on or off.

Project Rome is one file, dinput8.dll, next to BFBC2Game.exe. It needs the last game patch (R11, build 795745).
Turning it off renames the file to dinput8.dll.off (the Project Rome FAQ says to move or rename it); turning it
on renames it back. Nothing else in the game folder is touched.
"""
import os
import re
import struct

try:
    from urllib.request import Request, urlopen
except ImportError:
    from urllib2 import Request, urlopen

HOOK = 'dinput8.dll'
HOOK_OFF = 'dinput8.dll.off'
GAME_EXE = 'BFBC2Game.exe'
NEEDED_BUILD = '795745'
# game builds Project Rome accepts (from its client: ROMEPC<build>)
KNOWN_BUILDS = ('795745', '851434', '720174', '638140')
PAGE = 'https://veniceunleashed.net/project-rome'
FAQ = 'https://veniceunleashed.net/rome-faq'


class RomeError(Exception):
    pass


def _read(path, limit=64 * 1024 * 1024):
    with open(path, 'rb') as fh:
        return fh.read(limit)


def file_version(data):
    """'a.b.c.d' from a Windows program's version block, or None."""
    i = data.rfind(b'\xbd\x04\xef\xfe')
    if i < 0 or i + 16 > len(data):
        return None
    ms, ls = struct.unpack_from('<II', data, i + 8)
    return '%d.%d.%d.%d' % (ms >> 16, ms & 0xffff, ls >> 16, ls & 0xffff)


def _has(data, text):
    """Text found as plain or UTF-16 (case ignored for plain)."""
    t = text.encode('ascii')
    if t.lower() in data.lower():
        return True
    return t.decode('ascii').encode('utf-16-le') in data


def _build_in(data):
    for pat in (br'(?i)build[ _:#=]*([0-9]{3,5})', br'(?i)rome[ _.:#-]*b?([0-9]{3,5})'):
        m = re.search(pat, data)
        if m:
            return m.group(1).decode('ascii')
    return None


def status(game_root):
    """What is installed: a dict for the Project Rome window."""
    out = {'root': game_root, 'exe': None, 'exe_version': None, 'patched': None,
           'hook': None, 'hook_on': False, 'is_rome': None, 'hook_build': None, 'hook_version': None,
           'hook_size': None, 'hook_date': None, 'other_hooks': []}
    exe = os.path.join(game_root, GAME_EXE)
    if os.path.isfile(exe):
        out['exe'] = exe
        try:
            data = _read(exe)
            out['exe_version'] = file_version(data)
            out['patched'] = next((b for b in KNOWN_BUILDS if _has(data, b)), None)
        except (IOError, OSError):
            pass
    for name, on in ((HOOK, True), (HOOK_OFF, False)):
        p = os.path.join(game_root, name)
        if os.path.isfile(p):
            out['hook'], out['hook_on'] = p, on
            try:
                data = _read(p)
                out['is_rome'] = any(_has(data, w) for w in ('project rome', 'veniceunleashed', 'venice unleashed',
                                                              'nexusbf'))
                out['hook_build'] = _build_in(data)
                out['hook_version'] = file_version(data)
                st = os.stat(p)
                out['hook_size'], out['hook_date'] = st.st_size, st.st_mtime
            except (IOError, OSError):
                pass
            break
    # other injected files that are known to clash with Project Rome (ReShade and similar)
    for n in ('dxgi.dll', 'd3d9.dll', 'd3d11.dll', 'ReShade.ini', 'reshade-shaders'):
        if os.path.exists(os.path.join(game_root, n)):
            out['other_hooks'].append(n)
    return out


def is_rome_file(path):
    try:
        data = _read(path)
    except (IOError, OSError):
        return False
    return data[:2] == b'MZ' and any(_has(data, w) for w in ('project rome', 'veniceunleashed', 'emulatornexus'))


def old_domain(path):
    """True for copies that still check rome.emulatornexus.com (older releases)."""
    try:
        data = _read(path)
    except (IOError, OSError):
        return False
    return _has(data, 'emulatornexus') and not _has(data, 'veniceunleashed')


def install(game_root, src):
    """Copy a Project Rome dinput8.dll into the game folder; an existing different one is kept as a backup.
    Returns (new path, backup path or None)."""
    import shutil
    import time
    if not is_rome_file(src):
        raise RomeError('That file does not look like Project Rome (dinput8.dll from veniceunleashed.net).')
    if not os.path.isfile(os.path.join(game_root, GAME_EXE)):
        raise RomeError('BFBC2Game.exe is not in %s. Choose the Bad Company 2 game folder first.' % game_root)
    dst = os.path.join(game_root, HOOK)
    backup = None
    for existing in (dst, os.path.join(game_root, HOOK_OFF)):
        if os.path.isfile(existing):
            backup = existing + '.backup-%s' % time.strftime('%Y%m%d-%H%M%S')
            os.rename(existing, backup)
    try:
        shutil.copyfile(src, dst)
    except (IOError, OSError) as ex:
        raise RomeError('Could not copy it into the game folder: %s' % ex)
    return dst, backup


def set_enabled(game_root, on):
    """Turn Project Rome on or off by renaming its dll. Returns the new path."""
    src = os.path.join(game_root, HOOK_OFF if on else HOOK)
    dst = os.path.join(game_root, HOOK if on else HOOK_OFF)
    if not os.path.isfile(src):
        raise RomeError('%s was not found in the game folder.' % os.path.basename(src))
    if os.path.exists(dst):
        raise RomeError('%s already exists in the game folder. Move one of the two files away first.'
                        % os.path.basename(dst))
    try:
        os.rename(src, dst)
    except OSError as ex:
        raise RomeError('Could not rename %s: %s\n(Is the game still running?)' % (os.path.basename(src), ex))
    return dst


def latest_build(timeout=15):
    """The newest build number shown on the Project Rome page, or raises RomeError."""
    try:
        req = Request(PAGE, headers={'User-Agent': 'BC-Workbench'})
        html = urlopen(req, timeout=timeout).read(400000).decode('utf-8', 'replace')
    except Exception as ex:
        raise RomeError('Could not reach veniceunleashed.net: %s' % ex)
    m = re.search(r'(?i)build\s*(?:</?[a-z]+[^>]*>\s*)*([0-9]{3,5})', html)
    if not m:
        raise RomeError('The Project Rome page did not show a build number.')
    return m.group(1)
