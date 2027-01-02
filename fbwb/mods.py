# -*- coding: utf-8 -*-
"""Mod packages: create, install and uninstall. Python 2.7 and 3.x.

A mod package is a .zip holding:
    ModInfo.ini                      name, author, version, summary (BFBC2 Mod Loader format)
    Replace/<path inside archives>   replaces that file in EVERY archive that holds a copy
                                     (e.g. Replace/Objects/Weapons/Handheld/RU_rgl_AEK971/RU_rgl_AEK971_Mesh.skinnedmeshset)
    <archive path> FbRB/<path>       replaces or adds the file in that one archive only
                                     (e.g. levels/sp_common/level-00 FbRB/Objects/...; same layout as
                                     BFBC2 Mod Loader mods, so their folders work here too)
File names use the BFBC2 Toolkit names (.skinnedmeshset, .meshdata, .itexture, .dbx ...).

Installing backs up each archive before its first change. Uninstalling puts the
original back and re-applies every other installed mod that touches it, in order.
"""
from __future__ import print_function

import io
import json
import hashlib
import os
import re
import shutil
import sys
import time
import zipfile

try:
    from ConfigParser import RawConfigParser
except ImportError:
    from configparser import RawConfigParser

from . import fbrb, segarc

NON_RES_EXT = ('.dbx', '.bin', '.dbmanifest')


class ModError(Exception):
    pass


# ---------------------------------------------------------------- names
_DISPLAY = {}      # (stored name, type) -> display name; names repeat a lot across archives


def _cached(index, key, build):
    """Keeps one result per index generation on the index itself."""
    store = index.__dict__.setdefault('_mods_cache', {})
    gen = getattr(index, 'generation', None)
    hit = store.get(key)
    if hit is not None and hit[0] == gen and gen is not None:
        return hit[1]
    value = build(index)
    store[key] = (gen, value)
    return value


def known_types(index):
    return _cached(index, 'types', _known_types)


def _known_types(index):
    """{lowercase type: proper type} for every resource type seen in the game."""
    types = {}
    for files in index.archives.values():
        for _n, t, _s in files:
            if t not in ('<non-resource>', '*deleted*'):
                types[t.lower()] = t
    return types


def display_to_stored(path, types):
    """Toolkit-style name -> (stored name, type)."""
    base, ext = os.path.splitext(path)
    low = ext.lower()
    if low in NON_RES_EXT:
        return path, '<non-resource>'
    if low == '.nonres':
        return base + '.res', '<non-resource>'
    t = types.get(low[1:])
    if not t:
        raise ModError('Unknown file type "%s" for %s' % (ext, path))
    return base + '.res', t


def _stored_lookup(index):
    return _cached(index, 'lookup', _build_lookup)


def _build_lookup(index):
    """{display name: stored name, type} built from the game index."""
    table = {}
    for rel in sorted(index.archives):
        for n, t, s in index.archives[rel]:
            if t == '*deleted*':
                continue
            key = (n, t)
            d = _DISPLAY.get(key)
            if d is None:
                d = _DISPLAY[key] = fbrb.Entry(n, t, 0, 0, s).display_name.lower()
            if d not in table:
                table[d] = key
    return table


# ---------------------------------------------------------------- packages
def read_modinfo(text):
    cp = RawConfigParser()
    try:
        cp.read_string(text)
    except AttributeError:
        cp.readfp(io.BytesIO(text.encode('utf-8')))
    info = {}
    if cp.has_section('ModInfo'):
        for k, v in cp.items('ModInfo'):
            info[k.lower()] = v.strip()
    return info


def modinfo_text(name, author='', version='1.00', summary='', link=''):
    return ('[ModInfo]\r\nName = %s\r\nSummary = %s\r\nAuthor = %s\r\nVersion = %s\r\n'
            'Type = mod\r\nMapID = \r\nImage = \r\nLink = %s\r\n') % (name, summary, author, version, link)


class Removed(bytes):
    """Plan value for a file a mod takes out of an archive (Remove/<archive>.txt)."""


REMOVED_TYPE = '*removed by mod*'


class Package(object):
    """A mod: a .zip, or a loose folder with ModInfo.ini (BFBC2 Mod Loader layout)."""

    def __init__(self, path):
        self.path = path
        self.skipped = []      # files that cannot be installed, with the reason
        if os.path.isdir(path):
            names, read = self._from_folder(path)
        else:
            z = zipfile.ZipFile(path)
            try:
                data = dict((n.replace('\\', '/'), z.read(n)) for n in z.namelist() if not n.endswith('/'))
            finally:
                z.close()   # close now so Windows can delete or move the zip later
            names = sorted(data)
            read = data.__getitem__
        info_name = [n for n in names if n.split('/')[-1].lower() == 'modinfo.ini']
        if not info_name:
            raise ModError('No ModInfo.ini in %s' % os.path.basename(path))
        info_name.sort(key=lambda n: n.count('/'))
        self.prefix = info_name[0][:-len('ModInfo.ini')]
        self.info = read_modinfo(read(info_name[0]).decode('utf-8', 'replace'))
        self.everywhere = {}   # display path -> bytes
        self.some = {}         # (words, display path) -> bytes ("Replace (package not nam_)/...": not every copy)
        self.server = {}       # (level, stored name) -> bytes ("Server/<level> FbRB/...": new files for our own server)
        self.targeted = {}     # (archive path, display path) -> bytes
        self.patches = {}      # dbx display path -> patch text (Patch/<path>.dbx.patch)
        self.removals = {}     # archive path -> [display paths] (Remove/<archive path>.txt: files to take out)
        for n in names:
            if not n.startswith(self.prefix):
                continue
            rel = n[len(self.prefix):]
            low = rel.lower()
            if low == 'modinfo.ini' or low.startswith('_docs/') or '/' not in rel:
                continue
            parts = rel.split('/')
            if parts[0].lower() == 'remove' and low.endswith('.txt') and len(parts) > 1:
                arc = '/'.join(parts[1:])[:-4] + '.fbrb'
                lines = read(n).decode('utf-8', 'replace').splitlines()
                self.removals[arc] = [x.strip().replace('\\', '/') for x in lines
                                      if x.strip() and not x.strip().startswith('#')]
                continue
            if parts[0].lower() == 'replace':
                self.everywhere['/'.join(parts[1:])] = read(n)
                continue
            m = re.match(r'(?i)replace \((.+)\)$', parts[0])
            if m:
                self.some[(m.group(1).lower(), '/'.join(parts[1:]))] = read(n)
                continue
            if parts[0].lower() == 'server' and len(parts) > 2 and parts[1].endswith(' FbRB'):
                self.server[(parts[1][:-5].lower(), '/'.join(parts[2:]))] = read(n)
                continue
            if parts[0].lower() == 'patch' and low.endswith('.patch'):
                self.patches['/'.join(parts[1:])[:-len('.patch')]] = read(n).decode('utf-8')
                continue
            for i, p in enumerate(parts[:-1]):
                if p.endswith(' FbRB'):
                    inner = '/'.join(parts[i + 1:])
                    if inner.lower().endswith('.xml'):
                        self.skipped.append((rel, 'XML text file; it needs converting to a binary .dbx first'))
                    else:
                        arc = '/'.join(parts[:i] + [p[:-5]]) + '.fbrb'
                        self.targeted[(arc, inner)] = read(n)
                    break
            else:
                self.skipped.append((rel, 'not inside a "Replace" or "... FbRB" folder'))
        kind = self.info.get('type', 'mod').lower()
        if kind not in ('', 'mod'):
            raise ModError('"%s" is a %s, which Bad Company Workbench cannot install yet. Keep using the '
                           'BFBC2 Mod Loader for it.' % (self.name, kind))
        if not self.everywhere and not self.some and not self.targeted and not self.patches and not self.removals:
            raise ModError('%s has no files that can be installed.' % os.path.basename(path))

    @staticmethod
    def _from_folder(path):
        names = []
        for d, dirs, files in os.walk(path):
            for fn in files:
                names.append(os.path.relpath(os.path.join(d, fn), path).replace('\\', '/'))

        def read(n):
            fh = open(os.path.join(path, *n.split('/')), 'rb')
            data = fh.read()
            fh.close()
            return data
        return names, read

    @property
    def name(self):
        return self.info.get('name') or os.path.splitext(os.path.basename(self.path.rstrip('/\\')))[0]


def find_mods(folder, depth=3):
    """Mods under a folder: any folder holding a ModInfo.ini (searched a few levels deep, so the
    Mod Loader folder itself, its Mods folder or a Client/Server subfolder all work), and .zip files."""
    found = []
    if any(f.lower() == 'modinfo.ini' for f in os.listdir(folder)):
        return [folder]

    def walk(d, level):
        for entry in sorted(os.listdir(d)):
            full = os.path.join(d, entry)
            if os.path.isdir(full):
                try:
                    inside = os.listdir(full)
                except OSError:
                    continue
                if any(f.lower() == 'modinfo.ini' for f in inside):
                    found.append(full)
                elif level < depth:
                    walk(full, level + 1)
            elif entry.lower().endswith('.zip'):
                try:
                    z = zipfile.ZipFile(full)
                    ok = any(n.replace('\\', '/').split('/')[-1].lower() == 'modinfo.ini' for n in z.namelist())
                    z.close()
                except Exception:
                    ok = False
                if ok:
                    found.append(full)
    walk(folder, 1)
    return found


def folder_to_zip(folder, zip_path):
    z = zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED)
    try:
        for d, dirs, files in os.walk(folder):
            for fn in files:
                full = os.path.join(d, fn)
                z.write(full, os.path.relpath(full, folder).replace('\\', '/'))
    finally:
        z.close()


def export_modloader(manager, pkg_path, out_zip, progress=None):
    """Writes a Workbench mod in BFBC2 Mod Loader's layout: ModInfo.ini plus "<archive> FbRB/<file>" folders.

    Everything Workbench-only is resolved against this game: "Replace" files go into a folder for every archive
    that holds them, and patches become the finished dbx files. Mod Loader only knows archives by file name, so
    when copies of one file in same-named archives (e.g. many level-00) would differ, one version is kept: the one
    from the Package folder (newer game patch, which the game loads) or else the most common one.
    Returns (number of files, [notes])."""
    pkg = Package(pkg_path)
    plan, missing = manager.plan(pkg)
    if not plan:
        raise ModError('None of the files in this mod match anything in this game, so there is nothing to export.')
    groups = {}            # (archive name, display path) -> {sha1: [bytes, [rels]]}
    for rel, files in plan.items():
        arc = os.path.basename(rel)
        if arc.lower().endswith('.fbrb'):
            arc = arc[:-5]
        for stored, (typ, data) in files.items():
            if typ == REMOVED_TYPE:
                continue
            disp = fbrb.Entry(stored, typ, 0, 0, len(data)).display_name
            v = groups.setdefault((arc, disp), {})
            h = hashlib.sha1(data).hexdigest()
            v.setdefault(h, [data, []])[1].append(rel)
    notes = ['%s (not exported)' % m for m in missing]
    notes += list(getattr(manager, 'redirected', []))
    z = zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED)
    try:
        info = dict(pkg.info)
        summary = info.get('summary', '')
        z.writestr('ModInfo.ini', modinfo_text(info.get('name') or pkg.name, info.get('author', ''),
                                               info.get('version', '1.00'), summary, info.get('link', '')))
        archives = set()
        for i, ((arc, disp), versions) in enumerate(sorted(groups.items())):
            if len(versions) == 1:
                data = list(versions.values())[0][0]
            else:
                def rank(item):
                    _h, (_d, rels) = item
                    in_pkg = sum(1 for r in rels if r.lower().startswith('package/'))
                    return (in_pkg, len(rels))
                data, rels = max(versions.items(), key=rank)[1]
                notes.append('%s: %d different versions across the %s archives; kept the one from %s'
                             % (disp, len(versions), arc, rels[0]))
            z.writestr('%s FbRB/%s' % (arc, disp), data)
            archives.add(arc)
            if progress:
                progress(i + 1, len(groups), disp)
        readme = ['%s - exported for BFBC2 Mod Loader by Bad Company Workbench.' % pkg.name, '',
                  'Install it with BFBC2 Mod Loader ("Install Mod"). It changes files in these archives:']
        readme += ['  %s' % a for a in sorted(archives)]
        if notes:
            readme += ['', 'Notes:'] + ['  ' + n for n in notes]
        z.writestr('_Docs/readme.txt', '\r\n'.join(readme) + '\r\n')
    finally:
        z.close()
    return len(groups), notes


def create_package(zip_path, name, files, author='', version='1.00', summary=''):
    """files: list of (display path inside archives, local file path) -> Replace/ entries."""
    z = zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED)
    try:
        z.writestr('ModInfo.ini', modinfo_text(name, author, version, summary))
        for inner, local in files:
            z.write(local, 'Replace/' + inner.replace('\\', '/'))
    finally:
        z.close()


# ---------------------------------------------------------------- dbx patches
class PatchError(Exception):
    pass


def parse_patch(text):
    """A .dbx.patch file: edits to apply to a dbx's XML, so a mod changes values without shipping the whole file.

    replace: <text>          then the next line   with: <new text>     every occurrence must exist
    add after: <text>        then the next line   line: <new line>     adds a line below each line containing <text>
    set: <field name>        then the next line   to: <value>          sets <field name="...">value</field>
    add after block: <text>  then several lines   line: <xml line>     adds a whole list entry (e.g. a <complex>
                             block) after the last entry containing <text>; it must look like that entry
    remove block: <text>     takes out the list entry (e.g. a <complex> block) with <text>, when there is one
    except: <text>           never applies the patch to copies in archives whose path contains <text>
    only: <text>             applies the patch only to copies in archives whose path contains <text> (e.g.
                             "levels/sp_" for the campaign); several only: lines mean any of them
    Blank lines and lines starting with # are ignored.
    """
    ops, pending = [], None
    for raw in text.splitlines():
        line = raw.rstrip('\r')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        key, _, val = line.partition(':')
        key = key.strip().lower()
        val = val[1:] if val.startswith(' ') else val
        if key in ('only', 'except') and not pending:
            ops.append((key, val.strip().lower().replace('\\', '/'), None))
            continue
        if key == 'remove block' and not pending:
            ops.append((key, val.strip(), None))
            continue
        if key in ('replace', 'add after', 'set', 'add after block'):
            if pending:
                raise PatchError('"%s:" has no matching next line' % pending[0])
            pending = (key, val)
        elif key == 'line' and ops and ops[-1][0] == 'add after block' and not pending:
            ops[-1] = (ops[-1][0], ops[-1][1], ops[-1][2] + [val])      # more lines of the same block
        elif key == 'line' and pending and pending[0] == 'add after block':
            ops.append((pending[0], pending[1], [val]))
            pending = None
        elif key in ('with', 'line', 'to') and pending:
            if (pending[0], key) not in (('replace', 'with'), ('add after', 'line'), ('set', 'to')):
                raise PatchError('"%s:" cannot follow "%s:"' % (key, pending[0]))
            ops.append((pending[0], pending[1], val))
            pending = None
        else:
            raise PatchError('cannot read this patch line: %s' % line)
    if pending:
        raise PatchError('"%s:" has no matching next line' % pending[0])
    if not [o for o in ops if o[0] not in ('only', 'except')]:
        raise PatchError('the patch has no edits')
    return ops


def patch_wanted(ops, rel):
    """Is this patch meant for the copy in this archive (only: and except: lines)?"""
    rel = rel.lower()
    only = [o[1] for o in ops if o[0] == 'only']
    return (not only or any(o in rel for o in only)) and not any(o[0] == 'except' and o[1] in rel for o in ops)


class Patched(bytes):
    """Bytes of a patched file that also remember the patch edits (.ops), so edits from several mods to the
    same file can be stacked instead of the last mod's version replacing the others."""


def _single_line_tag(l):
    return l.endswith('/>') or '</' in l


def apply_patch(data, ops):
    """Returns the patched binary dbx."""
    from . import dbxedit
    doc = dbxedit.Doc(data)
    text = doc.xml()
    for kind, find, new in ops:
        if kind in ('only', 'except'):
            continue
        if kind == 'remove block':
            doc.apply_xml(text)
            while True:                                       # every entry with <text>; none is fine too
                body = dbxedit._body_lines(doc.xml())
                at = [k for k, l in enumerate(body) if find in l]
                if not at:
                    break
                doc.remove_block(at[0])
            text = doc.xml()
            continue
        if kind == 'set':
            pat = re.compile(r'(<field name="%s">)[^<]*(</field>)' % re.escape(find.strip()))
            if not pat.search(text):
                raise PatchError('field "%s" not found' % find.strip())
            text = pat.sub(lambda m: m.group(1) + new.strip() + m.group(2), text)
            continue
        if find not in text:
            raise PatchError('"%s" not found' % (find if len(find) < 60 else find[:57] + '...'))
        if kind == 'add after block':
            # done on the file's structure, not by matching text: lists of look-alike entries would confuse that
            doc.apply_xml(text)
            body = dbxedit._body_lines(doc.xml())
            at = [k for k, l in enumerate(body) if find in l]
            doc.insert_block_after(at[-1], [l.strip() for l in new])   # the last entry containing <text>
            text = doc.xml()
            continue
        if kind == 'replace':
            text = text.replace(find, new)
        else:
            out = []
            for line in text.split('\n'):
                out.append(line)
                if find in line:
                    indent = line[:len(line) - len(line.lstrip())]
                    out.append(indent + new.strip())
            text = '\n'.join(out)
    doc.apply_xml(text)
    return doc.to_bytes()


# ---------------------------------------------------------------- install state
class ModManager(object):
    def __init__(self, index, state_dir, backup_root, log=None):
        self.index = index
        self.state_dir = state_dir
        self.backup_root = backup_root
        self.log = log or (lambda m: None)
        self.state_path = os.path.join(state_dir, 'installed.json')
        self.store = os.path.join(state_dir, 'packages')
        # compressed-segment caches for fast rebuilds (kept beside, not inside, the backups)
        self.seg_root = backup_root.rstrip('/\\') + '_segments'
        # unmodded copies of patched files (small), so patches don't re-read big archives every time
        self.orig_cache = os.path.join(state_dir, 'originals')
        for d in (state_dir, self.store):
            if not os.path.isdir(d):
                os.makedirs(d)
        self.skipped = 0
        self.installed = self._load()

    def _load(self):
        try:
            fh = open(self.state_path)
            data = json.load(fh)
            fh.close()
            self.applied = data.get('applied', {})
            return data.get('mods', [])
        except Exception:
            self.applied = {}
            return []

    def _save(self):
        fh = open(self.state_path, 'w')
        json.dump({'game': self.index.root, 'mods': self.installed, 'applied': self.applied}, fh, indent=1)
        fh.close()

    def _stamp(self, path):
        try:
            st = os.stat(path)
            return [st.st_size, int(st.st_mtime)]
        except OSError:
            return None

    @staticmethod
    def _fingerprint(bak_stamp, merged):
        h = hashlib.sha1(repr(bak_stamp).encode('ascii'))
        for n in sorted(merged):
            t, d = merged[n]
            h.update(('%s|%s|' % (n, t)).encode('utf-8'))
            h.update(hashlib.sha1(d).digest())
        return h.hexdigest()

    # plan ---------------------------------------------------------------
    def plan(self, pkg):
        """Returns ({archive rel: {stored name: (type, bytes)}}, [names not found])."""
        lookup = _stored_lookup(self.index)
        types = known_types(self.index)
        plan = {}
        missing = []
        self.redirected = []
        for disp, data in sorted(pkg.everywhere.items()):
            hit = lookup.get(disp.lower())
            if not hit:
                missing.append(disp)
                continue
            stored, typ = hit
            for rel, n, t, s in self.index.copies_of(stored):
                if t == typ:
                    plan.setdefault(rel, {})[stored] = (typ, data)
        for (words, disp), data in sorted(pkg.some.items()):
            hit = lookup.get(disp.lower())
            ops, yes = [], True
            for w in words.split():                           # "package not nam_ not napi"
                if w == 'not':
                    yes = False
                else:
                    ops.append(('only' if yes else 'except', w, None))
                    yes = True
            rels = [r for r, n, t, s in self.index.copies_of(hit[0]) if t == hit[1] and patch_wanted(ops, r)] if hit else []
            if not rels:
                missing.append(disp)
            for rel in rels:
                plan.setdefault(rel, {})[hit[0]] = (hit[1], data)
        for (arc, disp), data in sorted(pkg.targeted.items()):
            rel = self._match_archive(arc)
            if not rel:
                # This game has no such archive (e.g. no top-level level-00.fbrb in a Dist/Package layout):
                # put the file into every archive that holds a copy of it instead.
                hit = lookup.get(disp.lower())
                copies = [c for c in self.index.copies_of(hit[0]) if c[2] == hit[1]] if hit else []
                if not copies:
                    missing.append('%s -> wants archive "%s", which this game folder does not have, and no '
                                   'other archive holds this file' % (disp, arc))
                    continue
                self.redirected.append('%s: no %s here, used every copy (%d archives)' % (disp, arc, len(copies)))
                for c in copies:
                    plan.setdefault(c[0], {})[hit[0]] = (hit[1], data)
                continue
            hit = lookup.get(disp.lower())
            stored, typ = hit if hit else display_to_stored(disp, types)
            # the same file may be spelled differently in this archive (e.g. Package ".../Shaders/" vs Dist
            # ".../shaders/"): use this archive's own spelling, so the file is replaced and not added twice
            low = stored.lower()
            for n, t, sz in self.index.archives.get(rel, ()):
                if n.lower() == low and t == typ:
                    stored = n
                    break
            plan.setdefault(rel, {})[stored] = (typ, data)
        want = []
        for disp in pkg.patches:
            hit = lookup.get(disp.lower())
            if hit:
                want += [(rel, hit[0]) for rel, n, t, s in self.index.copies_of(hit[0]) if t == hit[1]]
        self._prefetch_originals(want)
        for disp, text in sorted(pkg.patches.items()):
            hit = lookup.get(disp.lower())
            if not hit:
                missing.append(disp + ' (patch)')
                continue
            stored, typ = hit
            ops = parse_patch(text)
            done = 0
            same = {}                     # copies are usually identical: patch each distinct original once
            for rel, n, t, s in self.index.copies_of(stored):
                if t != typ or not patch_wanted(ops, rel):
                    continue
                try:
                    orig = self._original_bytes(rel, stored)
                    key = hashlib.sha1(orig).digest()
                    if key not in same:
                        same[key] = apply_patch(orig, ops)
                    data = Patched(same[key])
                    data.ops = ops
                except (PatchError, Exception) as ex:
                    self.redirected.append('%s in %s: patch not applied (%s)' % (disp, rel, ex))
                    continue
                plan.setdefault(rel, {})[stored] = (typ, data)
                done += 1
            if not done:
                missing.append('%s (patch did not match any copy)' % disp)
        for arc, names in sorted(pkg.removals.items()):
            tail = '/' + arc.lower().lstrip('/')
            rels = [r for r in self.index.archives if ('/' + r.lower()).endswith(tail)]
            if not rels:
                missing.append('Remove: this game has no %s' % arc)
                continue
            want = set(n.lower() for n in names)
            for rel in rels:
                for n, t, s in self.index.archives[rel]:
                    if t == '*deleted*':
                        continue
                    d = _DISPLAY.get((n, t))
                    if d is None:
                        d = _DISPLAY[(n, t)] = fbrb.Entry(n, t, 0, 0, s).display_name.lower()
                    if d.lower() in want or n.lower() in want:
                        plan.setdefault(rel, {})[n] = (REMOVED_TYPE, Removed(b''))
        return plan, missing

    def _original_bytes(self, rel, stored):
        """A file as it is before any mod: from the backup when there is one, else from the game.
        Kept in a small on-disk cache (keyed to the source archive's size and date), because reading
        one file out of a big level archive means unpacking it up to that file."""
        cpath, path = self._orig_paths(rel, stored)
        try:
            fh = open(cpath, 'rb')
            data = fh.read()
            fh.close()
            return data
        except (IOError, OSError):
            pass
        a = fbrb.Archive(path)
        try:
            data = a.read(a.find(stored))
        except Exception:
            # not in the unmodded game: a file another installed mod added (for example a weapon copy a mod
            # makes), so the patch goes on top of that mod's version as it is in the game now
            live = self.index.full_path(rel)
            if os.path.abspath(live) == os.path.abspath(path):
                raise
            a = fbrb.Archive(live)
            return a.read(a.find(stored))
        self._store_orig(cpath, data)
        return data

    def _orig_paths(self, rel, stored):
        """(cache file, archive to read it from) for the unmodded copy of one file."""
        bak = os.path.join(self.backup_root, *rel.split('/'))
        path = bak if os.path.exists(bak) else self.index.full_path(rel)
        st = os.stat(path)
        key = hashlib.sha1(('%s|%s|%d|%d' % (rel.lower(), stored, st.st_size, int(st.st_mtime)))
                           .encode('utf-8')).hexdigest()
        return os.path.join(self.orig_cache, key + '.bin'), path

    def _prefetch_originals(self, wanted):
        """Reads every not-yet-cached original in wanted [(rel, stored)] with ONE pass per archive (a few
        archives at a time). Reading files one by one would unpack a big level archive once per file."""
        import threading
        todo = {}
        for rel, stored in set(wanted):
            try:
                cpath, path = self._orig_paths(rel, stored)
            except OSError:
                continue
            if not os.path.exists(cpath):
                todo.setdefault(path, []).append((stored, cpath))
        if not todo:
            return
        jobs = sorted(todo.items(), key=lambda kv: -os.path.getsize(kv[0]))
        lock = threading.Lock()

        def worker():
            while True:
                with lock:
                    if not jobs:
                        return
                    path, items = jobs.pop(0)
                try:
                    a = fbrb.Archive(path)
                    ents = dict((stored, a.find(stored)) for stored, _c in items)
                    got = a.read_many([e for e in ents.values() if e is not None])
                    for stored, cpath in items:
                        e = ents.get(stored)
                        if e is not None and e in got:
                            self._store_orig(cpath, got[e])
                except Exception:
                    pass                                   # those files are read one by one later

        n = max(1, min(4 if sys.version_info[0] >= 3 else 2, len(jobs)))
        threads = [threading.Thread(target=worker) for _ in range(n)]
        for t in threads:
            t.daemon = True
            t.start()
        for t in threads:
            t.join()

    def _store_orig(self, cpath, data):
        try:
            os.makedirs(self.orig_cache)
        except OSError:
            pass                                           # already there (or made by another thread)
        try:
            tmp = cpath + '.tmp'
            fh = open(tmp, 'wb')
            fh.write(data)
            fh.close()
            if os.path.exists(cpath):
                os.remove(cpath)
            os.rename(tmp, cpath)
        except (IOError, OSError):
            pass

    def _match_archive(self, arc):
        """Finds the archive a mod folder means. 'level-00.fbrb' is the one in the game's data folder;
        the Package copy wins when there is one, because that is the copy the game loads."""
        arc = arc.lower().lstrip('/')
        names = dict((r.lower(), r) for r in self.index.archives)
        for base in ('package/', 'dist/win32/', 'win32/', ''):
            if base + arc in names:
                return names[base + arc]
        # Mod Loader names archives by file name only (e.g. "sp_rgl_aek971-00 FbRB"): use the one archive with
        # that name, wherever it is. Names shared by many archives (level-00) are handled by the caller.
        if '/' not in arc:
            hits = [r for low, r in names.items() if low.rsplit('/', 1)[-1] == arc]
            if len(hits) == 1:
                return hits[0]
        return None

    # apply --------------------------------------------------------------
    def _backup(self, rel):
        bak = os.path.join(self.backup_root, *rel.split('/'))
        if not os.path.exists(bak):
            if not os.path.isdir(os.path.dirname(bak)):
                os.makedirs(os.path.dirname(bak))
            shutil.copy2(self.index.full_path(rel), bak)
            self.log('Backed up %s' % rel)
        return bak

    def _apply(self, rel, change):
        """change: {stored name: (type, bytes)}; existing files are replaced, others added."""
        full = self.index.full_path(rel)
        present = set(e.name for e in fbrb.Archive(full).entries if e.type != '*deleted*')
        gone = [n for n, (t, d) in change.items() if t == REMOVED_TYPE]
        replace = dict((n, d) for n, (t, d) in change.items() if n in present and t != REMOVED_TYPE)
        add = [(n, t, d) for n, (t, d) in sorted(change.items()) if n not in present and t != REMOVED_TYPE]
        fbrb.modify_archive(full, full, replace, add, level=self._level(full), remove=gone)

    def install(self, pkg_path, progress=None):
        pkg = Package(pkg_path)
        plan, missing = self.plan(pkg)
        if not plan:
            raise ModError('None of the files in this mod match anything in the game.\n' + '\n'.join(missing[:10]))
        stamp = time.strftime('%Y%m%d-%H%M%S')
        keep = os.path.join(self.store, re.sub(r'[^A-Za-z0-9._-]+', '_', pkg.name) + '_' + stamp + '.zip')
        if os.path.isdir(pkg_path):
            folder_to_zip(pkg_path, keep)
        else:
            shutil.copy2(pkg_path, keep)
        rels = sorted(plan)
        for rel in rels:
            self._backup(rel)
        self.installed.append({'name': pkg.name, 'version': pkg.info.get('version', ''),
                               'author': pkg.info.get('author', ''), 'summary': pkg.info.get('summary', ''),
                               'package': keep, 'archives': rels,
                               'installed': time.strftime('%Y-%m-%d %H:%M')})
        self._save()
        try:
            self._rebuild_all(rels, progress)
        except Exception:
            self.installed.pop()
            self._save()
            self._rebuild_all(rels)          # put those archives back as they were
            raise
        return rels, missing

    # rebuild ----------------------------------------------------------
    @staticmethod
    def is_enabled(mod):
        return mod.get('enabled', True)

    def _plan_for(self, mod, cache):
        key = mod['package']
        if key not in cache:
            cache[key] = self.plan(Package(key))[0]
        return cache[key]

    def rebuild(self, rel, cache=None):
        """Rebuilds one archive from its original plus every enabled mod that touches it, in list order.
        All mods are merged first (later ones win) and written in ONE pass straight from the backup."""
        cache = {} if cache is None else cache
        full = self.index.full_path(rel)
        bak = os.path.join(self.backup_root, *rel.split('/'))
        users = [m for m in self.installed if self.is_enabled(m) and rel in m['archives']]
        seg = os.path.join(self.seg_root, *rel.split('/'))
        if not users:
            if os.path.exists(bak):
                try:
                    if os.path.exists(full):
                        os.remove(full)
                    os.rename(bak, full)          # instant when the backup is on the game's drive
                except OSError:
                    shutil.copy2(bak, full)
                    os.remove(bak)
            segarc.drop_cache(seg)
            self.applied.pop(rel, None)
            return
        self._backup(rel)
        merged = {}
        for m in users:
            for name, (typ, data) in self._plan_for(m, cache).get(rel, {}).items():
                prev = merged.get(name)
                ops = getattr(data, 'ops', None)
                if prev is not None and ops is not None:
                    # two mods patch the same file: apply this mod's edits on top of the earlier result
                    try:
                        stacked = Patched(apply_patch(prev[1], ops))
                        stacked.ops = ops
                        merged[name] = (typ, stacked)
                        continue
                    except Exception as ex:
                        self.log('%s: "%s" could not be applied on top of the mod above it in the list (%s); '
                                 'its own version is used.' % (name, m['name'], ex))
                merged[name] = (typ, data)
        # Nothing to do when the archive already holds exactly this result (for example after swapping
        # one version of a mod for another, or toggling a mod that shares a patch with another one).
        fp = self._fingerprint(self._stamp(bak), merged)
        done = self.applied.get(rel)
        if done and done.get('fp') == fp and done.get('stamp') == self._stamp(full):
            self.skipped += 1
            return
        self.applied.pop(rel, None)
        self._write(rel, full, bak, seg, merged)
        self.applied[rel] = {'fp': fp, 'stamp': self._stamp(full)}

    def _write(self, rel, full, bak, seg, merged):
        present = set(e.name for e in fbrb.Archive(bak).entries if e.type != '*deleted*')
        gone = [n for n, (t, d) in merged.items() if t == REMOVED_TYPE]
        replace = dict((n, d) for n, (t, d) in merged.items() if n in present and t != REMOVED_TYPE)
        add = [(n, t, d) for n, (t, d) in sorted(merged.items()) if n not in present and t != REMOVED_TYPE]
        if gone:
            fbrb.modify_archive(bak, full, replace, add, level=self._level(bak), remove=gone)
            return
        if os.path.getsize(bak) > 32 * 1024 * 1024:
            try:
                if segarc.rebuild(bak, full, seg, replace, add):
                    return
            except Exception as ex:
                self.log('Fast rebuild of %s failed (%s); using the normal way.' % (rel, ex))
                segarc.drop_cache(seg)
        fbrb.modify_archive(bak, full, replace, add, level=self._level(bak))

    @staticmethod
    def _level(path):
        # big level archives: fastest compression (the game doesn't care, it only costs a little disk space)
        return 1 if os.path.getsize(path) > 64 * 1024 * 1024 else 6

    def _rebuild_all(self, rels, progress=None):
        """Rebuilds archives a few at a time (one per CPU core, up to 4): each rebuild mostly waits on
        zlib, which runs outside Python's lock, so this scales with cores."""
        import threading
        rels = sorted(set(rels))
        self.skipped = 0
        if not rels:
            return rels
        cache = {}
        for m in self.installed:                      # plan every mod once, before the threads start
            if self.is_enabled(m) and set(m['archives']) & set(rels):
                self._plan_for(m, cache)
        try:
            import multiprocessing
            cores = multiprocessing.cpu_count()
        except Exception:
            cores = 2
        # Python 2's lock makes extra threads fight each other (and the window): use two at most there
        workers = max(1, min(4 if sys.version_info[0] >= 3 else 2, cores, len(rels)))
        # biggest archives first so the long ones don't end up last on a single thread
        todo = sorted(rels, key=lambda r: -self._size(r))
        lock = threading.Lock()
        state = {'done': 0, 'error': None}

        def worker():
            while True:
                with lock:
                    if not todo or state['error']:
                        return
                    rel = todo.pop(0)
                try:
                    self.rebuild(rel, cache)
                except Exception as ex:
                    import traceback
                    with lock:
                        state['error'] = (rel, ex, traceback.format_exc())
                    return
                with lock:
                    state['done'] += 1
                    n = state['done']
                if progress:
                    progress(n, len(rels), rel)

        threads = [threading.Thread(target=worker) for _ in range(workers)]
        for t in threads:
            t.daemon = True
            t.start()
        for t in threads:
            t.join()
        try:
            self._save()
        except (IOError, OSError):
            pass
        if self.skipped:
            self.log('%d of %d archives already had the right contents, left as they were.'
                     % (self.skipped, len(rels)))
        if state['error']:
            rel, ex, tb = state['error']
            raise ModError('Rebuilding %s failed: %s\n%s' % (rel, ex, tb))
        return rels

    def _size(self, rel):
        try:
            return os.path.getsize(self.index.full_path(rel))
        except OSError:
            return 0

    def set_enabled(self, idx, enabled, progress=None):
        mod = self.installed[idx]
        if self.is_enabled(mod) == enabled:
            return []
        rels = list(mod['archives'])
        if enabled:
            plan, _ = self.plan(Package(mod['package']))   # pick up archives that are new since install
            rels = sorted(set(rels) | set(plan))
            mod['archives'] = sorted(plan) or mod['archives']
        mod['enabled'] = enabled
        self._save()
        return self._rebuild_all(rels, progress)

    def uninstall(self, idx, progress=None):
        mod = self.installed.pop(idx)
        self._save()
        # a disabled mod is already out of the game files: nothing to rebuild
        rels = self._rebuild_all(mod['archives'], progress) if self.is_enabled(mod) else []
        try:
            os.remove(mod['package'])
        except OSError:
            pass
        return rels

    def update(self, idx, pkg_path, progress=None):
        """Replaces installed mod idx with a new version in ONE rebuild: same place in the list, same on/off
        state. Archives whose result doesn't change are skipped, so usually only a few are rewritten."""
        old = self.installed[idx]
        pkg = Package(pkg_path)
        plan, missing = self.plan(pkg)
        if not plan:
            raise ModError('None of the files in this mod match anything in the game.\n' + '\n'.join(missing[:10]))
        stamp = time.strftime('%Y%m%d-%H%M%S')
        keep = os.path.join(self.store, re.sub(r'[^A-Za-z0-9._-]+', '_', pkg.name) + '_' + stamp + '.zip')
        if os.path.isdir(pkg_path):
            folder_to_zip(pkg_path, keep)
        else:
            shutil.copy2(pkg_path, keep)
        new = {'name': pkg.name, 'version': pkg.info.get('version', ''),
               'author': pkg.info.get('author', ''), 'summary': pkg.info.get('summary', ''),
               'package': keep, 'archives': sorted(plan),
               'installed': time.strftime('%Y-%m-%d %H:%M')}
        if not self.is_enabled(old):
            new['enabled'] = False
        rels = sorted(set(old['archives']) | set(plan)) if self.is_enabled(old) else []
        for rel in plan:
            if self.is_enabled(old):
                self._backup(rel)
        self.installed[idx] = new
        self._save()
        try:
            self._rebuild_all(rels, progress)
        except Exception:
            self.installed[idx] = old
            self._save()
            self._rebuild_all(rels)
            try:
                os.remove(keep)
            except OSError:
                pass
            raise
        try:
            os.remove(old['package'])
        except OSError:
            pass
        return rels, missing

    @staticmethod
    def base_name(name):
        """'MA37 Assault Rifle v3.5' -> 'ma37 assault rifle': for spotting a newer version of an installed mod."""
        n = name.strip().lower()
        n = re.sub(r'[\s_-]*(\(|\[)?v?(er(sion)?\.?\s*)?\d+(\.\d+)*[a-z]?(\)|\])?$', '', n)
        return n.strip()

    def find_older(self, pkg):
        """Index of an installed mod that this package looks like a newer/other version of, or None."""
        want = self.base_name(pkg.name)
        if not want:
            return None
        for i, m in enumerate(self.installed):
            if self.base_name(m['name']) == want and m['name'] != pkg.name or \
                    m['name'] == pkg.name and m.get('version', '') != pkg.info.get('version', ''):
                return i
        return None

    def move(self, i, j, progress=None):
        """Moves installed mod i to place j (next to it). Only archives both mods change can come out
        different, so only those are rebuilt (and any that would come out the same are skipped)."""
        if i == j or not (0 <= i < len(self.installed)) or not (0 <= j < len(self.installed)):
            return []
        a, b = self.installed[i], self.installed[j]
        self.installed[i], self.installed[j] = b, a
        self._save()
        rels = []
        if self.is_enabled(a) and self.is_enabled(b):
            rels = sorted(set(a['archives']) & set(b['archives']))
        try:
            self._rebuild_all(rels, progress)
        except Exception:
            self.installed[i], self.installed[j] = a, b
            self._save()
            self._rebuild_all(rels)
            raise
        return rels

    def uninstall_many(self, idxs, progress=None):
        """Removes several mods and rebuilds each affected archive only once."""
        idxs = sorted(set(idxs), reverse=True)
        gone = [self.installed.pop(i) for i in idxs]
        self._save()
        rels = set()
        for m in gone:
            if self.is_enabled(m):
                rels.update(m['archives'])
        done = self._rebuild_all(rels, progress) if rels else []
        for m in gone:
            try:
                os.remove(m['package'])
            except OSError:
                pass
        return [m['name'] for m in gone], done

    def forget_all(self):
        """Called after every backup was restored by hand."""
        shutil.rmtree(self.seg_root, ignore_errors=True)
        shutil.rmtree(self.orig_cache, ignore_errors=True)
        for m in self.installed:
            try:
                os.remove(m['package'])
            except OSError:
                pass
        self.installed = []
        self.applied = {}
        self._save()
