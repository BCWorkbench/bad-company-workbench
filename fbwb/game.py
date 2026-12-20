# -*- coding: utf-8 -*-
"""Finding every archive in a game folder and indexing their contents.
Python 2.7 and 3.x."""
from __future__ import print_function

import json
import os

from . import fbrb

INDEX_VERSION = 1


def find_archives(root):
    """All .fbrb files under root, as paths relative to root (forward slashes), sorted."""
    found = []
    for d, dirs, files in os.walk(root):
        # never index Workbench's own backups (a game at the top of a drive keeps them inside it)
        dirs[:] = sorted(x for x in dirs if not x.lower().startswith('workbench backups'))
        for fn in files:
            if fn.lower().endswith('.fbrb'):
                rel = os.path.relpath(os.path.join(d, fn), root).replace('\\', '/')
                found.append(rel)
    found.sort(key=lambda p: (p.count('/'), p.lower()))
    return found


class GameIndex(object):
    """Index of file names in every archive of a folder, cached on disk.

    Only the small file tables are read, so building it is quick even for
    multi-GB installs; unchanged archives are reused from the cache.
    """

    def __init__(self, root, cache_path=None):
        self.root = os.path.abspath(root)
        self.cache_path = cache_path
        self.archives = {}   # rel path -> list of (name, type, size)
        self.errors = {}     # rel path -> message
        self._stamps = {}
        self.generation = 0  # goes up whenever the file lists change; mods.py keys its lookups on it
        self._by_name = None

    def build(self, progress=None):
        cache = self._load_cache()
        paths = find_archives(self.root)
        for i, rel in enumerate(paths):
            full = os.path.join(self.root, *rel.split('/'))
            try:
                st = os.stat(full)
                stamp = [st.st_size, int(st.st_mtime)]
            except OSError as ex:
                self.errors[rel] = str(ex)
                continue
            hit = cache.get(rel)
            if hit and hit.get('stamp') == stamp:
                self.archives[rel] = [tuple(x) for x in hit['files']]
            else:
                try:
                    arc = fbrb.Archive(full)
                    self.archives[rel] = [(e.name, e.type, e.size) for e in arc.entries]
                except Exception as ex:
                    self.errors[rel] = str(ex)
                    continue
            self._stamps[rel] = stamp
            if progress:
                progress(i + 1, len(paths), rel)
        self._changed()
        self._save_cache()
        return self

    def _changed(self):
        self.generation += 1
        self._by_name = None

    def refresh(self, rels):
        """Re-reads just these archives (after a mod changed them). The on-disk cache isn't rewritten:
        next start-up notices their new size/date and re-reads them anyway."""
        for rel in rels:
            full = self.full_path(rel)
            try:
                st = os.stat(full)
                arc = fbrb.Archive(full)
            except Exception as ex:
                self.errors[rel] = str(ex)
                continue
            self.archives[rel] = [(e.name, e.type, e.size) for e in arc.entries]
            self._stamps[rel] = [st.st_size, int(st.st_mtime)]
            self.errors.pop(rel, None)
        self._changed()

    def _load_cache(self):
        if not self.cache_path or not os.path.exists(self.cache_path):
            return {}
        try:
            fh = open(self.cache_path, 'r')
            data = json.load(fh)
            fh.close()
            if data.get('version') != INDEX_VERSION or data.get('root') != self.root:
                return {}
            return data.get('archives', {})
        except Exception:
            return {}

    def _save_cache(self):
        if not self.cache_path:
            return
        data = {'version': INDEX_VERSION, 'root': self.root,
                'archives': dict((rel, {'stamp': self._stamps[rel], 'files': files})
                                 for rel, files in self.archives.items() if rel in self._stamps)}
        try:
            d = os.path.dirname(self.cache_path)
            if d and not os.path.isdir(d):
                os.makedirs(d)
            fh = open(self.cache_path, 'w')
            json.dump(data, fh)
            fh.close()
        except Exception:
            pass

    def full_path(self, rel):
        return os.path.join(self.root, *rel.split('/'))

    def search(self, text, limit=5000):
        """Case-insensitive substring search over file names. Returns (archive, name, type, size)."""
        t = text.lower().replace('\\', '/')
        hits = []
        for rel in sorted(self.archives):
            for name, typ, size in self.archives[rel]:
                if t in name.lower():
                    hits.append((rel, name, typ, size))
                    if len(hits) >= limit:
                        return hits
        return hits

    def copies_of(self, name):
        """Every archive holding a file with exactly this name (sorted by archive).
        Uses a name table built once per change of the index: a game has ~700,000 files, and
        scanning them all for every file of a mod made installing and deleting mods very slow."""
        if self._by_name is None:
            table = {}
            for rel in sorted(self.archives):
                for n, t, s in self.archives[rel]:
                    table.setdefault(n, []).append((rel, n, t, s))
            self._by_name = table
        return list(self._by_name.get(name, ()))

    @property
    def file_count(self):
        return sum(len(v) for v in self.archives.values())
