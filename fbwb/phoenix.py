"""Project Phoenix bots for Private Match: named bots on both teams, on a normal Bad Company 2 server.

Phoenix (by sumemailadress-eng, PolyForm Noncommercial licence) is its own program. Workbench does not contain any
of it: it is downloaded from the author's GitHub page when the user asks for it, one tested version, and its two
program files are compared with known checksums every time before they are started. PhoenixAttach.exe loads the
bots into the running server; no game file is changed.
"""
import hashlib
import os
import re
import shutil
import subprocess
import zipfile

NAME = 'Project Phoenix'
VERSION = '3.1.1'
COMMIT = '448d09892cda85f621e6edece56b6c8789bb2bf5'
PAGE = 'https://github.com/sumemailadress-eng/Battlefield-Bad-Company-2-bot-mod---Project-Phoenix'
URL = PAGE.replace('https://github.com/', 'https://codeload.github.com/') + '/zip/' + COMMIT
# The programs Workbench starts must be exactly these
FILES = {'PhoenixAttach.exe': 'ac215f8bfcc41ff0ce012d412f5f47b39b87ea300cdad88a33a599f0405a070e',
         'PhoenixBC2.dll': '9b72fe401461ef61329cf608330a7bd7daf73acf3be3757875520b6ab0389e16'}
# The one server program Phoenix works with (R34); it checks this itself too
SERVER_SHA256 = 'ca8169fa03a29e02af1bf8db8770ab0e68f13a95b010c52eca23733068298347'
LEARNED = re.compile(r'nav: vehicle scan (done|loaded)')
DIFFICULTY = ('Easy', 'Normal', 'Hard')
EXIT = {4: 'the server program was not found', 5: 'the server runs as administrator, so Workbench must too',
        6: 'it could not be loaded into the server', 7: 'the bots could not be removed',
        8: 'it refused to start', 31: 'the server closed', 32: 'its start-up check failed'}


class PhoenixError(Exception):
    pass


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def folder(tools_dir):
    return os.path.join(tools_dir, 'phoenix-' + VERSION)


def problem(path):
    """None if Phoenix in this folder is complete and unchanged, else what is wrong."""
    for n in sorted(FILES):
        p = os.path.join(path, 'bin', n)
        if not os.path.isfile(p):
            return '%s is missing (an antivirus may have removed it).' % n
        if sha256(p) != FILES[n]:
            return '%s is not the file Workbench knows, so it was not started.' % n
    return None


def installed(tools_dir):
    return os.path.isfile(os.path.join(folder(tools_dir), 'bin', 'PhoenixAttach.exe'))


def unpack(zip_path, dest):
    """Unpacks a zip whose files sit in one top folder; nothing can land outside dest."""
    with zipfile.ZipFile(zip_path) as z:
        for i in z.infolist():
            parts = i.filename.replace('\\', '/').split('/')[1:]
            if not parts or not parts[-1]:
                continue
            if any(p in ('', '.', '..') or ':' in p for p in parts):
                raise PhoenixError('The download has an unsafe file name: %s' % i.filename)
            out = os.path.join(dest, *parts)
            if not os.path.isdir(os.path.dirname(out)):
                os.makedirs(os.path.dirname(out))
            with z.open(i) as src, open(out, 'wb') as dst:
                shutil.copyfileobj(src, dst)


def install(tools_dir, download, progress=None):
    """download(url, dest, progress) fetches the zip. Returns the folder."""
    if not os.path.isdir(tools_dir):
        os.makedirs(tools_dir)
    dest = folder(tools_dir)
    zp, tmp = dest + '.zip', dest + '.new'
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        download(URL, zp, progress)
        unpack(zp, tmp)
        bad = problem(tmp)
        if bad:
            raise PhoenixError(bad)
        shutil.rmtree(dest, ignore_errors=True)
        os.rename(tmp, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.isfile(zp):
            os.remove(zp)
    return dest


def set_options(path, **values):
    """Changes keys in phoenix.ini; comments and the other settings stay."""
    p = os.path.join(path, 'phoenix.ini')
    with open(p, 'rb') as fh:
        text = fh.read().decode('utf-8', 'replace')
    for k, v in values.items():
        text, n = re.subn(r'(?m)^%s=[^\r\n]*' % re.escape(k), '%s=%s' % (k, v), text)
        if not n:
            raise PhoenixError('phoenix.ini has no %s setting.' % k)
    with open(p, 'wb') as fh:
        fh.write(text.encode('utf-8'))


def fit(per_team, slots):
    """Bots per team that leave a place for the player."""
    return max(1, min(per_team, (slots - 1) // 2))


def group_size(per_team):
    """Bots go for flags in groups. The usual four a group leaves flags alone when the teams are small."""
    return 2 if per_team <= 8 else 3 if per_team <= 12 else 4


def attach(path, pid):
    bad = problem(path)
    if bad:
        raise PhoenixError(bad)
    flags = 0x00000010 if os.name == 'nt' else 0          # its own window, which shows what the bots do
    return subprocess.Popen([os.path.join(path, 'bin', 'PhoenixAttach.exe'), '--start', '--pid', str(pid)],
                            cwd=os.path.join(path, 'bin'), creationflags=flags)


def runs(path):
    """Names of the report folders, oldest first (each start of Phoenix makes one)."""
    reports = os.path.join(path, 'reports')
    try:
        return sorted(n for n in os.listdir(reports) if os.path.isdir(os.path.join(reports, n)))
    except OSError:
        return []


def _run_text(path, run):
    try:
        with open(os.path.join(path, 'reports', run, 'runtime.log'), 'rb') as fh:
            return fh.read(8 << 20).decode('utf-8', 'replace')
    except (IOError, OSError):
        return ''


def progress(path, run):
    """How far the bots are with learning the map in this run: ('start' | 'grid' | 'check' | 'done', percent or None)."""
    text = _run_text(path, run)
    if LEARNED.search(text):
        return 'done', None
    if re.search(r'nav: (grid \S+ complete|loaded cached grid)', text):
        return 'check', None
    pct = re.findall(r'nav building (\d+)%', text)
    return ('grid', int(pct[-1])) if pct else ('start', None)


def learned(path, server_dir):
    """Maps (level names, lower case) the bots have finished learning, if what they learned is still next to the
    server."""
    out = set()
    for run in runs(path):
        text = _run_text(path, run)
        level = re.search(r'level: Levels/(\S+)', text)
        key = re.search(r'nav: (?:building grid|loaded cached grid) (\S+)', text)
        if level and key and LEARNED.search(text) and os.path.isfile(
                os.path.join(server_dir, 'PhoenixNavcache', key.group(1) + '.dscan')):
            out.add(level.group(1).lower())
    return out


def newest_log(path):
    """The last run's runtime.log (or injector.log), or None."""
    reports = os.path.join(path, 'reports')
    try:
        runs = sorted(n for n in os.listdir(reports) if os.path.isdir(os.path.join(reports, n)))
    except OSError:
        return None
    for n in ('runtime.log', 'injector.log'):
        p = os.path.join(reports, runs[-1], n) if runs else ''
        if os.path.isfile(p):
            return p
    return None
