"""Mod Library: every version of every mod kept in one place, each file stored once.

A mod package (.zip or folder) is taken apart into its files; each file's bytes are stored once under its SHA-1
(blobs/ab/abcdef...), so ten versions of a mod that differ in one file cost little more than one. library.json
lists the mods, their versions and which blob each file of each version is. A version is turned back into a .zip
whenever it is installed or exported. Each mod can carry its Nexus Mods page; with a personal Nexus API key
(Nexus account settings) Workbench can ask Nexus for the newest version.
Python 2.7 and 3.x.
"""
from __future__ import print_function

import hashlib
import io
import json
import os
import re
import shutil
import time
import zipfile

try:
    from urllib.request import Request, urlopen
except ImportError:                     # Python 2
    from urllib2 import Request, urlopen

NEXUS_GAMES = {'bc2': 'battlefieldbadcompany2', 'bc1': 'battlefieldbadcompany', '1943': 'battlefield1943'}
NEXUS_RE = re.compile(r'nexusmods\.com/([a-z0-9]+)/mods/(\d+)', re.I)


class LibraryError(Exception):
    pass


def base_name(name):
    """'MA37 Assault Rifle v3.5' -> 'ma37 assault rifle' (same rule as the Mods tab)."""
    n = name.strip().lower()
    n = re.sub(r'[\s_-]*(\(|\[)?v?(er(sion)?\.?\s*)?\d+(\.\d+)*[a-z]?(\)|\])?$', '', n)
    return n.strip()


def _ver_key(v):
    out = []
    for p in re.split(r'[^0-9]+', v or ''):
        if p:
            out.append(int(p))
    return out


class Library(object):
    def __init__(self, folder):
        self.folder = folder
        self.blobs = os.path.join(folder, 'blobs')
        self.path = os.path.join(folder, 'library.json')
        for d in (folder, self.blobs):
            if not os.path.isdir(d):
                os.makedirs(d)
        self.data = {'mods': {}}
        if os.path.isfile(self.path):
            try:
                with open(self.path) as fh:
                    self.data = json.load(fh)
            except Exception:
                pass
        self.data.setdefault('mods', {})

    def save(self):
        tmp = self.path + '.tmp'
        with open(tmp, 'w') as fh:
            json.dump(self.data, fh, indent=1, sort_keys=True)
        if os.path.exists(self.path):
            os.remove(self.path)
        os.rename(tmp, self.path)

    # ---------------------------------------------------------------- storing
    def _put(self, data):
        h = hashlib.sha1(data).hexdigest()
        d = os.path.join(self.blobs, h[:2])
        p = os.path.join(d, h)
        if not os.path.exists(p):
            if not os.path.isdir(d):
                os.makedirs(d)
            with open(p + '.tmp', 'wb') as fh:
                fh.write(data)
            os.rename(p + '.tmp', p)
        return h

    def _get(self, h):
        with open(os.path.join(self.blobs, h[:2], h), 'rb') as fh:
            return fh.read()

    @staticmethod
    def _read_package(path):
        """{path inside the package: bytes} of a .zip or a folder."""
        out = {}
        if os.path.isdir(path):
            for dp, _dn, fns in os.walk(path):
                for fn in fns:
                    p = os.path.join(dp, fn)
                    rel = os.path.relpath(p, path).replace('\\', '/')
                    with open(p, 'rb') as fh:
                        out[rel] = fh.read()
            return out
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if not n.endswith('/'):
                    out[n] = z.read(n)
        return out

    @staticmethod
    def _modinfo(files):
        names = sorted((n for n in files if n.split('/')[-1].lower() == 'modinfo.ini'), key=len)
        info = {}
        if names:
            for line in files[names[0]].decode('utf-8', 'replace').splitlines():
                if '=' in line:
                    k, v = line.split('=', 1)
                    info[k.strip().lower()] = v.strip()
        return info

    def add(self, path, game='', source=None):
        """Stores a package. Returns (mod key, version entry, True if it was new)."""
        files = self._read_package(path)
        if not files:
            raise LibraryError('The package is empty.')
        info = self._modinfo(files)
        name = info.get('name') or os.path.splitext(os.path.basename(path.rstrip('/\\')))[0]
        key = base_name(name) or name.lower()
        listing = dict((n, self._put(b)) for n, b in files.items())
        sig = hashlib.sha1(json.dumps(sorted(listing.items())).encode('utf-8')).hexdigest()
        mod = self.data['mods'].setdefault(key, {'name': name, 'game': game, 'versions': [], 'nexus': ''})
        if game and not mod.get('game'):
            mod['game'] = game
        link = info.get('link') or ''
        if NEXUS_RE.search(link) and not mod.get('nexus'):
            mod['nexus'] = link
        for v in mod['versions']:
            if v['sig'] == sig:
                return key, v, False
        v = {'version': info.get('version', ''), 'name': name, 'author': info.get('author', ''),
             'summary': info.get('summary', ''), 'added': time.strftime('%Y-%m-%d %H:%M'), 'sig': sig,
             'files': listing, 'size': sum(len(b) for b in files.values()),
             'source': os.path.basename(source or path)}
        mod['versions'].append(v)
        mod['versions'].sort(key=lambda x: (_ver_key(x['version']), x['added']))
        mod['name'] = mod['versions'][-1]['name']
        self.save()
        return key, v, True

    def find(self, key, sig):
        for v in self.data['mods'].get(key, {}).get('versions', []):
            if v['sig'] == sig:
                return v
        return None

    def build_zip(self, key, sig, out_path):
        """Writes a version back out as a .zip."""
        v = self.find(key, sig)
        if v is None:
            raise LibraryError('That version is not in the library.')
        with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, h in sorted(v['files'].items()):
                z.writestr(n, self._get(h))
        return out_path

    def remove_version(self, key, sig):
        mod = self.data['mods'].get(key)
        if not mod:
            return
        mod['versions'] = [v for v in mod['versions'] if v['sig'] != sig]
        if not mod['versions']:
            del self.data['mods'][key]
        self.save()
        self.collect_garbage()

    def collect_garbage(self):
        """Deletes stored files no version uses any more. Returns bytes freed."""
        used = set()
        for mod in self.data['mods'].values():
            for v in mod['versions']:
                used.update(v['files'].values())
        freed = 0
        for d in os.listdir(self.blobs):
            dd = os.path.join(self.blobs, d)
            if not os.path.isdir(dd):
                continue
            for h in os.listdir(dd):
                if h not in used:
                    p = os.path.join(dd, h)
                    freed += os.path.getsize(p)
                    os.remove(p)
        return freed

    def stats(self):
        """(mods, versions, bytes the versions would take as zips' contents, bytes actually stored)."""
        nv = sum(len(m['versions']) for m in self.data['mods'].values())
        logical = sum(v.get('size', 0) for m in self.data['mods'].values() for v in m['versions'])
        stored = 0
        for dp, _dn, fns in os.walk(self.blobs):
            for fn in fns:
                stored += os.path.getsize(os.path.join(dp, fn))
        return len(self.data['mods']), nv, logical, stored

    def versions_of(self, name):
        mod = self.data['mods'].get(base_name(name))
        return (base_name(name), mod) if mod else (None, None)

    # ---------------------------------------------------------------- Nexus
    def set_nexus(self, key, url):
        mod = self.data['mods'].get(key)
        if mod is not None:
            mod['nexus'] = url.strip()
            self.save()

    @staticmethod
    def nexus_latest(url, api_key):
        """(version, name, updated) of a Nexus mod page, using a personal API key."""
        m = NEXUS_RE.search(url or '')
        if not m:
            raise LibraryError('Not a Nexus Mods mod page link.')
        req = Request('https://api.nexusmods.com/v1/games/%s/mods/%s.json' % (m.group(1).lower(), m.group(2)),
                      headers={'apikey': api_key, 'User-Agent': 'BadCompanyWorkbench',
                               'Accept': 'application/json'})
        data = json.loads(urlopen(req, timeout=20).read().decode('utf-8'))
        return data.get('version', ''), data.get('name', ''), data.get('updated_time', '')

    @staticmethod
    def is_newer(remote, local):
        return _ver_key(remote) > _ver_key(local)


def scan_for_packages(folders, limit=400):
    """Mod .zip files (with a ModInfo.ini) in the given folders: [path]."""
    out = []
    for d in folders:
        if not d or not os.path.isdir(d):
            continue
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for fn in names:
            if not fn.lower().endswith('.zip'):
                continue
            p = os.path.join(d, fn)
            try:
                with zipfile.ZipFile(p) as z:
                    if any(n.split('/')[-1].lower() == 'modinfo.ini' for n in z.namelist()):
                        out.append(p)
            except Exception:
                continue
            if len(out) >= limit:
                return out
    return out
