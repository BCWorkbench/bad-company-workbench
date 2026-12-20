# -*- coding: utf-8 -*-
"""Online updates from GitHub Releases. Python 2.7.9+ and 3.x, standard library only."""
from __future__ import print_function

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
            raise UpdateError('A secure connection to GitHub could not be made (%s).\n\nThis Python (%s) may be '
                              'too old: online updates need Python 2.7.9 or newer. "Install from File" still '
                              'works.' % (reason, sys.version.split()[0]))
        raise UpdateError('Could not reach GitHub: %s\nCheck your internet connection.' % reason)
    except Exception as ex:
        raise UpdateError('Could not reach GitHub: %s' % ex)


def latest_release(repo):
    """{'version', 'name', 'notes', 'zip_url', 'zip_name', 'size', 'page'} for owner/repo's newest release."""
    if not repo or '/' not in repo:
        raise UpdateError('No update source is set.')
    data = json.loads(_open(API % repo).read().decode('utf-8'))
    assets = [a for a in data.get('assets', []) if a.get('name', '').lower().endswith('.zip')]
    pick = [a for a in assets if 'workbench' in a['name'].lower()] or assets
    if not pick:
        raise UpdateError('The newest release (%s) has no .zip attached.' % data.get('tag_name', '?'))
    a = pick[0]
    return {'version': data.get('tag_name', '').lstrip('vV'), 'name': data.get('name') or data.get('tag_name', ''),
            'notes': data.get('body') or '', 'zip_url': a['browser_download_url'], 'zip_name': a['name'],
            'size': a.get('size', 0), 'page': data.get('html_url', '')}


def download(url, dest, progress=None):
    resp = _open(url, timeout=60)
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
