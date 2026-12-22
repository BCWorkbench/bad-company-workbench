"""Performance overlay and frame-rate cap for Bad Company 2, through DXVK.

Bad Company 2 has no frame counter of its own. DXVK (open source, zlib licence: github.com/doitsujin/dxvk) runs
the game's Direct3D on Vulkan and can draw a small overlay: frames per second, frame times, GPU load, video
memory. It can also cap the frame rate, which the game itself cannot. Workbench puts DXVK's 32-bit DLLs next to
BFBC2Game.exe with a dxvk.conf, keeps any DLLs that were there before, and takes it all out again on request.
It needs a graphics card with Vulkan 1.3 (most cards from 2016 on). Python 2.7 and 3.x.
"""
from __future__ import print_function

import hashlib
import io
import os
import shutil
import tarfile

try:
    from urllib.request import Request, urlopen
except ImportError:                     # Python 2
    from urllib2 import Request, urlopen

VERSION = '3.2.1'
URL = 'https://github.com/doitsujin/dxvk/releases/download/v%s/dxvk-%s.tar.gz' % (VERSION, VERSION)
SHA256 = '18798917339c189a6b310f7f72a52fb85bbffc3b2c947b7934b5d271e522405c'
DLLS = ('d3d9.dll', 'd3d11.dll', 'd3d10core.dll', 'dxgi.dll')
CONF = 'dxvk.conf'
MARK = '# Made by Bad Company Workbench (Game Settings > Performance). Delete it there, not by hand.'
BACKUP = '.workbench-backup'
HUD_ITEMS = [('fps', 'Frames per second'), ('frametimes', 'Frame time graph'), ('gpuload', 'GPU load'),
             ('memory', 'Video memory'), ('api', 'Direct3D version in use')]


class OverlayError(Exception):
    pass


def exe_folder(game_root):
    for dp, _dn, fns in os.walk(game_root):
        if 'BFBC2Game.exe' in fns:
            return dp
        if dp.count(os.sep) - game_root.count(os.sep) > 2:
            break
    raise OverlayError('BFBC2Game.exe is not in %s.' % game_root)


def status(game_root):
    """None when not installed, else {'hud': [...], 'fps_cap': int}."""
    try:
        d = exe_folder(game_root)
    except OverlayError:
        return None
    conf = os.path.join(d, CONF)
    if not os.path.isfile(conf):
        return None
    with open(conf) as fh:
        text = fh.read()
    if MARK not in text:
        return None
    out = {'hud': [], 'fps_cap': 0}
    for line in text.splitlines():
        k, _, v = line.partition('=')
        k, v = k.strip(), v.strip()
        if k == 'dxvk.hud':
            out['hud'] = [x for x in v.split(',') if x and x != '0']
        elif k == 'dxgi.maxFrameRate':
            try:
                out['fps_cap'] = int(v)
            except ValueError:
                pass
    return out


def _download(cache_dir, progress=None):
    if not os.path.isdir(cache_dir):
        os.makedirs(cache_dir)
    path = os.path.join(cache_dir, 'dxvk-%s.tar.gz' % VERSION)
    if os.path.isfile(path):
        with open(path, 'rb') as fh:
            if hashlib.sha256(fh.read()).hexdigest() == SHA256:
                return path
    r = urlopen(Request(URL, headers={'User-Agent': 'BC-Workbench'}), timeout=120)
    data = r.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise OverlayError('The DXVK download did not match the expected file; nothing was installed.')
    with open(path, 'wb') as fh:
        fh.write(data)
    return path


def write_conf(folder, hud, fps_cap):
    lines = [MARK, 'dxvk.hud = %s' % (','.join(hud) or '0')]
    if fps_cap:
        lines += ['dxgi.maxFrameRate = %d' % fps_cap, 'd3d9.maxFrameRate = %d' % fps_cap]
    with open(os.path.join(folder, CONF), 'w') as fh:
        fh.write('\n'.join(lines) + '\n')


def install(game_root, cache_dir, hud, fps_cap=0):
    """Puts DXVK next to the game (keeping DLLs already there as *.workbench-backup) with the chosen overlay."""
    if status(game_root) is not None:           # already in: only the settings change
        write_conf(exe_folder(game_root), hud, fps_cap)
        return
    folder = exe_folder(game_root)
    tgz = _download(cache_dir)
    with tarfile.open(tgz, 'r:gz') as t:
        members = dict((m.name.split('/')[-1], m) for m in t.getmembers() if '/x32/' in m.name and m.isfile())
        missing = [n for n in DLLS if n not in members]
        if missing:
            raise OverlayError('The DXVK download has no %s.' % ', '.join(missing))
        for n in DLLS:
            dst = os.path.join(folder, n)
            if os.path.exists(dst) and not os.path.exists(dst + BACKUP):
                shutil.copy2(dst, dst + BACKUP)
            data = t.extractfile(members[n]).read()
            with open(dst, 'wb') as fh:
                fh.write(data)
    write_conf(folder, hud, fps_cap)


def remove(game_root):
    folder = exe_folder(game_root)
    if status(game_root) is None:
        return False
    for n in DLLS:
        dst = os.path.join(folder, n)
        if os.path.exists(dst):
            os.remove(dst)
        if os.path.exists(dst + BACKUP):
            os.rename(dst + BACKUP, dst)
    os.remove(os.path.join(folder, CONF))
    return True
