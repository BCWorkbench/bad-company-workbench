"""Sounds and videos of the games: find them, decode them with free helper tools, play them.

Sounds: BC2 keeps EA sound streams (SPS: EA-XAS or EALayer3), BC1/1943 XMA and others. vgmstream
(github.com/vgmstream/vgmstream, ISC licence) turns them into .wav. Videos (Bink, WMV, Xbox XMV...) go
through FFmpeg, which decodes the frames for the preview and the sound track.
Neither tool comes with Workbench: each is downloaded once, when first needed, after asking.
Python 2.7 and 3.x.
"""
from __future__ import print_function

import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
import zipfile

try:
    from urllib.request import Request, urlopen
except ImportError:                       # Python 2
    from urllib2 import Request, urlopen

SOUND, VIDEO = 'sound', 'video'
# Fixed versions with their checksums: a file that differs is never unpacked. (FFmpeg keeps the last build of a month for two years.)
VGM_URL = 'https://github.com/vgmstream/vgmstream/releases/download/r2168/vgmstream-win64.zip'
FFMPEG_URL = ('https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/'
              'ffmpeg-N-129410-g7deb6639f9-win64-gpl.zip')
TOOLS = {
    'vgmstream': {'exe': 'vgmstream-cli', 'url': VGM_URL, 'size': '5 MB',
                  'sha256': '692d45070852a35c1fa42726aa3c9de528e44eec925d37d99b1074256b99a229',
                  'what': 'vgmstream (plays game sound formats; free, ISC licence)'},
    'ffmpeg': {'exe': 'ffmpeg', 'url': FFMPEG_URL, 'size': 'about 200 MB',
               'sha256': '18fbb8bf7aea6afd9defd850778e71f5944131b7cab49f5e32931fe8826a3822',
               'what': 'FFmpeg (plays videos; free, GPL licence)'},
}
VIDEO_EXT = ('.bik', '.bk2', '.wmv', '.xmv', '.mp4', '.avi', '.webm', '.mkv', '.vp6', '.usm')
SOUND_EXT = ('.wav', '.xma', '.mp3', '.ogg', '.sps', '.snu', '.sns', '.snr', '.xwb', '.wma')
WIN = sys.platform.startswith('win')
NO_WINDOW = 0x08000000 if WIN else 0


class MediaError(Exception):
    pass


# ---------------------------------------------------------------- what is it
def kind_of(name, typ):
    """SOUND, VIDEO or None, from the file's name and type (no reading)."""
    low = name.lower()
    if typ == 'Wave' or 'wavedata' in low or low.endswith(SOUND_EXT):
        return SOUND
    if low.endswith(VIDEO_EXT) or '/movies/' in '/' + low or '/videos/' in '/' + low:
        return VIDEO
    return None


def unwrap_video(data):
    """A game movie (.res: 'RES' + 'BinkTexture' header, then a Bink file) -> the Bink file itself."""
    head = bytes(data[:256])
    if head[:3] == b'RES' and b'Bink' in head[:32]:
        for sig in (b'BIK', b'KB2'):
            i = head.find(sig, 16)
            if i > 0:
                return data[i:]
    return data


def sniff(data):
    """SOUND / VIDEO from the first bytes, or None."""
    head = bytes(data[:64])
    if head[:3] == b'RES' and b'BinkTexture' in head:
        return VIDEO                     # BC2 movie: a Bink video behind a small resource header
    if head[:4] == b'RIFF' and head[8:12] in (b'WAVE', b'XWMA'):
        return SOUND
    if head[:1] == b'\x48' or (head[:2] == b'\x00\x00' and b'\x48\x00\x00\x0c' in head):
        return SOUND                     # EA SPS stream (BC2), raw or behind the Wave resource's header
    if head[:4] in (b'SCHl', b'SNDH') or head[:3] in (b'ID3', b'Ogg'[:3]):
        return SOUND
    if head[:3] in (b'BIK', b'KB2') or head[:4] == b'\x30\x26\xb2\x75' or head[4:8] == b'ftyp' or head[:4] == b'XMV\x00':
        return VIDEO
    if head[:4] == b'\x1a\x45\xdf\xa3' or head[:4] == b'CRID':
        return VIDEO
    return None


def sps_streams(data):
    """The EA SPS streams in a BC2 sound: a "Wave" resource holds one or more (variations of a sound),
    each made of blocks: 0x48 header, 0x44 data..., 0x45 end. Returns [bytes] (empty if none)."""
    data = bytes(data)
    out = []
    p = data.find(b'\x48\x00\x00\x0c', 0, 0x60)
    while 0 <= p < len(data) - 4:
        start = q = p
        while q < len(data) - 4 and data[q] in (0x48, 0x44, 0x45):
            size = struct.unpack('>I', b'\x00' + data[q + 1:q + 4])[0]
            if size < 4:
                break
            kind = data[q]
            q += size
            if kind == 0x45:
                break
        if q <= start:
            break
        out.append(data[start:q])
        p = data.find(b'\x48\x00\x00\x0c', q)
    return out


def sound_payload(data):
    """(bytes, extension) as vgmstream wants them (the first stream of a multi-stream sound)."""
    head = bytes(data[:64])
    if head[:4] == b'RIFF':
        return data, '.wav'
    streams = sps_streams(data)
    if streams:
        return streams[0], '.sps'
    if head[:4] == b'SCHl':
        return data, '.asf'
    return data, '.bin'


# ---------------------------------------------------------------- helper tools
def tools_dir(settings_dir):
    d = os.path.join(settings_dir, 'tools')
    if not os.path.isdir(d):
        os.makedirs(d)
    return d


def find_tool(name, settings_dir):
    exe = TOOLS[name]['exe'] + ('.exe' if WIN else '')
    base = os.path.join(settings_dir, 'tools', name)
    if os.path.isdir(base):
        for dp, _dn, fns in os.walk(base):
            if exe in fns:
                return os.path.join(dp, exe)
    for p in os.environ.get('PATH', '').split(os.pathsep):
        c = os.path.join(p, exe)
        if p and os.path.isfile(c):
            return c
    return None


def download_tool(name, settings_dir, progress=None):
    """Downloads a helper tool's Windows zip from its official release and unpacks it. Returns the exe."""
    if not WIN:
        raise MediaError('Install %s with your system\'s package manager.' % TOOLS[name]['what'])
    url = TOOLS[name]['url']
    dest = os.path.join(tools_dir(settings_dir), name)
    tmp = dest + '.zip.part'
    req = Request(url, headers={'User-Agent': 'BadCompanyWorkbench'})
    resp = urlopen(req, timeout=60)
    total = int(resp.headers.get('Content-Length') or 0)
    got = 0
    h = hashlib.sha256()
    with open(tmp, 'wb') as fh:
        while True:
            chunk = resp.read(1 << 16)
            if not chunk:
                break
            fh.write(chunk)
            h.update(chunk)
            got += len(chunk)
            if progress and total:
                progress(got, total)
    if h.hexdigest() != TOOLS[name]['sha256']:
        os.remove(tmp)
        raise MediaError('The %s download is not the file Workbench knows, so it was not used. Try again, or wait for a '
                         'newer Workbench.' % name)
    if not os.path.isdir(dest):
        os.makedirs(dest)
    with zipfile.ZipFile(tmp) as z:
        for n in z.namelist():
            target = os.path.normpath(os.path.join(dest, n))
            if not target.startswith(os.path.normpath(dest) + os.sep):
                continue                                  # never write outside the tools folder
            if n.endswith('/'):
                if not os.path.isdir(target):
                    os.makedirs(target)
                continue
            if not os.path.isdir(os.path.dirname(target)):
                os.makedirs(os.path.dirname(target))
            with open(target, 'wb') as out:
                out.write(z.read(n))
    os.remove(tmp)
    exe = find_tool(name, settings_dir)
    if not exe:
        raise MediaError('The %s download did not contain %s.' % (name, TOOLS[name]['exe']))
    return exe


def _run(args, timeout=600):
    kw = {'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE}
    if WIN:
        kw['creationflags'] = NO_WINDOW
    p = subprocess.Popen(args, **kw)
    out, err = p.communicate()
    return p.returncode, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace')


# ---------------------------------------------------------------- sound
def decode_sound(data, name, settings_dir, workdir):
    """Writes a .wav of the sound. Returns (wav path, info text). Needs vgmstream unless it is a plain .wav."""
    payload, ext = sound_payload(data)
    base = re.sub(r'[^A-Za-z0-9_.-]+', '_', name.split('/')[-1].rsplit('.', 1)[0])[:60] or 'sound'
    if ext == '.wav' and bytes(payload[8:12]) == b'WAVE':
        out = os.path.join(workdir, base + '.wav')
        with open(out, 'wb') as fh:
            fh.write(payload)
        return out, 'WAV'
    tool = find_tool('vgmstream', settings_dir)
    if not tool:
        raise MediaError('need:vgmstream')
    streams = sps_streams(data) if ext == '.sps' else []
    if len(streams) > 1:
        return _decode_variations(streams, base, tool, workdir)
    src = os.path.join(workdir, base + ext)
    with open(src, 'wb') as fh:
        fh.write(payload)
    out = os.path.join(workdir, base + '.wav')
    code, so, se = _run([tool, '-o', out, src])
    if code != 0 or not os.path.isfile(out):
        ff = find_tool('ffmpeg', settings_dir)
        if ff:
            code, so, se = _run([ff, '-y', '-v', 'error', '-i', src, out])
        if not os.path.isfile(out):
            raise MediaError('This sound could not be decoded (%s).' % ((se or so).strip().splitlines() or ['unknown format'])[-1])
    info = []
    m = re.search(r'encoding: (.+)', so)
    if m:
        info.append(m.group(1).strip())
    try:
        w = wave.open(out, 'rb')
        info.append('%d Hz, %d ch, %.1f s' % (w.getframerate(), w.getnchannels(), w.getnframes() / float(w.getframerate())))
        w.close()
    except Exception:
        pass
    try:
        os.remove(src)
    except OSError:
        pass
    return out, ', '.join(info)


def _decode_variations(streams, base, tool, workdir):
    """A sound with several variations: each decoded, then played one after another with a short gap."""
    parts, params, enc = [], None, ''
    for i, st in enumerate(streams):
        src = os.path.join(workdir, '%s_%d.sps' % (base, i))
        wav = os.path.join(workdir, '%s_%d.wav' % (base, i))
        with open(src, 'wb') as fh:
            fh.write(st)
        _c, so, _se = _run([tool, '-o', wav, src])
        try:
            os.remove(src)
        except OSError:
            pass
        if not os.path.isfile(wav):
            continue
        m = re.search(r'encoding: (.+)', so)
        enc = enc or (m.group(1).strip() if m else '')
        w = wave.open(wav, 'rb')
        p = (w.getnchannels(), w.getsampwidth(), w.getframerate())
        frames = w.readframes(w.getnframes())
        w.close()
        os.remove(wav)
        if params is None:
            params = p
        if p == params:
            parts.append(frames)
    if not parts:
        raise MediaError('This sound could not be decoded.')
    out = os.path.join(workdir, base + '.wav')
    ch, width, rate = params
    gap = b'\x00' * (width * ch * int(rate * 0.25))
    w = wave.open(out, 'wb')
    w.setnchannels(ch)
    w.setsampwidth(width)
    w.setframerate(rate)
    w.writeframes(gap.join(parts))
    w.close()
    total = sum(len(x) for x in parts) / float(width * ch * rate)
    return out, '%s, %d variations, %d Hz, %d ch, %.1f s' % (enc, len(parts), rate, ch, total)


def peaks(wav_path, n=800):
    """[(low, high)] per column, -1..1, for drawing the waveform; and the duration in seconds."""
    w = wave.open(wav_path, 'rb')
    ch, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
    step = max(1, frames // n)
    out = []
    fmt = {1: 'b', 2: 'h', 4: 'i'}.get(width)
    if not fmt:
        w.close()
        return [], frames / float(rate or 1)
    scale = float(1 << (8 * width - 1))
    for i in range(0, frames, step):
        w.setpos(i)
        raw = w.readframes(min(step, 2048))
        cnt = len(raw) // width
        if not cnt:
            break
        vals = struct.unpack('<%d%s' % (cnt, fmt), raw[:cnt * width])
        if width == 1:
            vals = [v - 128 if v >= 0 else v + 128 for v in vals]
        vals = vals[::ch]
        out.append((min(vals) / scale, max(vals) / scale))
    w.close()
    return out[:n], frames / float(rate or 1)


class Player(object):
    """Plays one .wav at a time, without blocking the window."""
    def __init__(self):
        self.proc = None
        self.started = None
        self.length = 0.0

    def play(self, wav_path, length=0.0):
        self.stop()
        self.length = length
        if WIN:
            import winsound
            winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        else:
            for cmd in (['afplay', wav_path], ['aplay', '-q', wav_path], ['paplay', wav_path]):
                try:
                    self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    break
                except OSError:
                    continue
        self.started = time.time()

    def position(self):
        """Seconds played, or None when stopped / finished."""
        if self.started is None:
            return None
        t = time.time() - self.started
        if self.length and t > self.length:
            self.started = None
            return None
        return t

    def stop(self):
        if WIN:
            try:
                import winsound
                winsound.PlaySound(None, 0)
            except Exception:
                pass
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.proc = None
        self.started = None


# ---------------------------------------------------------------- video
def probe_video(path, settings_dir):
    """(width, height, fps, seconds) via ffmpeg's own report."""
    ff = find_tool('ffmpeg', settings_dir)
    if not ff:
        raise MediaError('need:ffmpeg')
    _c, so, se = _run([ff, '-hide_banner', '-i', path])
    txt = se + so
    m = re.search(r'Video: .*?(\d{2,5})x(\d{2,5})', txt)
    if not m:
        raise MediaError('FFmpeg found no video in this file.')
    fps = re.search(r'([\d.]+) (?:fps|tbr)', txt)
    dur = re.search(r'Duration: (\d+):(\d+):([\d.]+)', txt)
    secs = int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else 0.0
    return int(m.group(1)), int(m.group(2)), float(fps.group(1)) if fps else 25.0, secs


def video_sound(path, settings_dir, workdir):
    """The video's sound track as a .wav, or None if it has none."""
    ff = find_tool('ffmpeg', settings_dir)
    out = os.path.join(workdir, os.path.basename(path) + '.wav')
    _run([ff, '-y', '-v', 'error', '-i', path, '-vn', '-ac', '2', '-ar', '44100', out])
    return out if os.path.isfile(out) and os.path.getsize(out) > 100 else None


class FrameReader(object):
    """Decodes a video's frames with FFmpeg into PPM pictures, a little ahead of playback."""
    def __init__(self, path, settings_dir, width=480, fps=15):
        ff = find_tool('ffmpeg', settings_dir)
        if not ff:
            raise MediaError('need:ffmpeg')
        self.fps = fps
        args = [ff, '-v', 'error', '-i', path, '-an', '-vf', 'scale=%d:-2,fps=%d' % (width, fps),
                '-f', 'image2pipe', '-vcodec', 'ppm', '-']
        kw = {'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE}
        if WIN:
            kw['creationflags'] = NO_WINDOW
        self.proc = subprocess.Popen(args, **kw)
        self.frames = []
        self.done = False
        self.lock = threading.Lock()
        t = threading.Thread(target=self._read)
        t.daemon = True
        t.start()

    def _read(self):
        f = self.proc.stdout
        try:
            while True:
                head = b''
                while head.count(b'\n') < 3:            # "P6\nW H\n255\n"
                    c = f.read(1)
                    if not c:
                        return
                    head += c
                parts = head.split()
                w, h = int(parts[1]), int(parts[2])
                body = f.read(w * h * 3)
                if len(body) < w * h * 3:
                    return
                with self.lock:
                    self.frames.append(head + body)
                while len(self.frames) > self.fps * 4:  # stay about 4 seconds ahead
                    time.sleep(0.05)
                    if self.proc is None:
                        return
        finally:
            self.done = True

    def take(self):
        with self.lock:
            return self.frames.pop(0) if self.frames else None

    def stop(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.kill()
            except Exception:
                pass
