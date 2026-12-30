# -*- coding: utf-8 -*-
"""Online updates from GitHub Releases. Python 2.7.9+ and 3.x, standard library only."""
from __future__ import print_function

import hashlib
import json
import re
import sys

try:  # Python 3
    from urllib.request import Request, urlopen
    from urllib.error import URLError, HTTPError
except ImportError:  # Python 2.7
    from urllib2 import Request, urlopen, URLError, HTTPError

API = 'https://api.github.com/repos/%s/releases/latest'
USER_AGENT = 'BC-Workbench-Updater'


class UpdateError(Exception):
    pass


class SecureConnectionError(UpdateError):
    """This Python can't do the TLS 1.2 GitHub requires (old Python 2.7 builds)."""
    pass


def _curl_exe():
    """Windows 10/11 ship curl.exe, which speaks modern TLS even when an old Python can't."""
    if not sys.platform.startswith('win'):
        return None
    import os
    p = os.path.join(os.environ.get('SystemRoot', 'C:\\Windows'), 'System32', 'curl.exe')
    return p if os.path.isfile(p) else None


def _curl(url, dest=None, timeout=60):
    """Fetch with curl.exe. Returns the body (or None when saved to dest)."""
    import subprocess
    exe = _curl_exe()
    if not exe:
        raise UpdateError('No curl.exe on this system.')
    cmd = [exe, '-sS', '-L', '--max-time', str(timeout), '-A', USER_AGENT,
           '-H', 'Accept: application/vnd.github+json', '-w', '%{http_code}']
    cmd += ['-o', dest] if dest else ['-o', '-']
    cmd.append(url)
    flags = 0x08000000 if sys.platform.startswith('win') else 0   # CREATE_NO_WINDOW
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
    out, err = p.communicate()
    if p.returncode != 0:
        raise UpdateError('Could not reach GitHub: %s' % (err.decode('utf-8', 'replace').strip() or 'curl failed'))
    code = out[-3:].decode('ascii', 'replace')
    body = out[:-3]
    if code == '404':
        raise UpdateError('No published release was found (the project may not have one yet).')
    if code == '403':
        raise UpdateError('GitHub refused the request (error 403). Try again in an hour.')
    if not code.startswith('2'):
        raise UpdateError('GitHub answered with error %s.' % code)
    return None if dest else body


def parse_version(text):
    """'v0.6.3' / '0.6.3' -> (0, 6, 3). Anything after the numbers (e.g. '-beta') is ignored."""
    nums = re.findall(r'\d+', (text or '').split('-')[0])
    return tuple(int(n) for n in nums) or (0,)


def is_newer(remote, local):
    a, b = list(parse_version(remote)), list(parse_version(local))
    n = max(len(a), len(b))
    return a + [0] * (n - len(a)) > b + [0] * (n - len(b))


def _open(url, timeout=20):
    req = Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/vnd.github+json'})
    try:
        return urlopen(req, timeout=timeout)
    except HTTPError as ex:
        if ex.code == 404:
            raise UpdateError('No published release was found (the project may not have one yet).')
        if ex.code == 403:
            if (ex.headers.get('X-RateLimit-Remaining') if ex.headers else None) == '0':
                raise UpdateError('GitHub asked us to slow down (too many checks). Try again in an hour.')
            raise UpdateError('GitHub refused the request (error 403). A firewall or proxy may be blocking it.')
        raise UpdateError('GitHub answered with error %s.' % ex.code)
    except URLError as ex:
        reason = str(getattr(ex, 'reason', ex))
        if 'SSL' in reason or 'TLS' in reason or 'PROTOCOL' in reason.upper():
            raise SecureConnectionError('A secure connection to GitHub could not be made (%s).\n\nThis Python (%s) may be '
                              'too old: online updates need Python 2.7.9 or newer. "Install from File" still '
                              'works.' % (reason, sys.version.split()[0]))
        raise UpdateError('Could not reach GitHub: %s\nCheck your internet connection.' % reason)
    except Exception as ex:
        if 'SSL' in str(ex) or 'TLS' in str(ex):
            raise SecureConnectionError('A secure connection to GitHub could not be made (%s).' % ex)
        raise UpdateError('Could not reach GitHub: %s' % ex)


def latest_release(repo):
    """{'version', 'name', 'notes', 'zip_url', 'zip_name', 'size', 'page'} for owner/repo's newest release."""
    if not repo or '/' not in repo:
        raise UpdateError('No update source is set.')
    try:
        raw = _open(API % repo).read()
    except SecureConnectionError:
        if not _curl_exe():
            raise
        raw = _curl(API % repo, timeout=20)
    data = json.loads(raw.decode('utf-8'))
    assets = [a for a in data.get('assets', []) if a.get('name', '').lower().endswith('.zip')]
    pick = [a for a in assets if 'workbench' in a['name'].lower()] or assets
    # the .exe build updates from the Windows download; the Python version from the plain one
    win = [a for a in pick if 'windows' in a['name'].lower()]
    if getattr(sys, 'frozen', False):
        if not win:
            raise UpdateError('The newest release (%s) has no Windows (.exe) download yet. Try again later, or '
                              'download it from the release page.' % data.get('tag_name', '?'))
        pick = win
    else:
        pick = [a for a in pick if a not in win] or pick
    if not pick:
        raise UpdateError('The newest release (%s) has no .zip attached.' % data.get('tag_name', '?'))
    a = pick[0]
    return {'version': data.get('tag_name', '').lstrip('vV'), 'name': data.get('name') or data.get('tag_name', ''),
            'notes': data.get('body') or '', 'zip_url': a['browser_download_url'], 'zip_name': a['name'],
            'size': a.get('size', 0), 'digest': a.get('digest') or '', 'page': data.get('html_url', '')}


def check_digest(path, digest):
    """GitHub names the checksum of every download ('sha256:...'); a file that differs is damaged or swapped."""
    if not re.match(r'^sha256:[0-9a-f]{64}$', digest or ''):
        raise UpdateError('GitHub gave no checksum for this download, so it was not installed.')
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for part in iter(lambda: fh.read(1 << 20), b''):
            h.update(part)
    if h.hexdigest() != digest[7:]:
        raise UpdateError('The download is not the file GitHub has (its checksum differs), so it was not installed. Try again.')


def download(url, dest, progress=None):
    try:
        resp = _open(url, timeout=60)
    except SecureConnectionError:
        if not _curl_exe():
            raise
        if progress:
            progress(0, 0)
        _curl(url, dest=dest, timeout=300)
        import os
        size = os.path.getsize(dest)
        if progress:
            progress(size, size)
        return dest
    total = int(resp.headers.get('Content-Length') or 0)
    got = 0
    with open(dest, 'wb') as fh:
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            got += len(chunk)
            if progress:
                progress(got, total)
    return dest
