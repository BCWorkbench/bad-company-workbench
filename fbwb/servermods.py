"""The player's own mods in an offline match: the server gets the values they changed.

The server counts bullets, damage and so on from its own copy of the gun data (its .dbx files), so a bigger magazine in the
game alone does nothing in a match. Only plain values (numbers, yes/no, names of a choice) are carried over, never models,
sounds or links to other files: the server does not have those. One kind of link is: how a weapon fires and what it fires
(LINK), when the server has that file too, or when the mod put a copy of it into the gun's own file (embed), so that one gun can
have other values than the rest that share the file: the server's gun then gets a copy of the server's own. The server's archives are changed from a copy of the
original that stays beside them, and undo() puts that back.
"""
import copy
import hashlib
import json
import os
import re
import shutil
import uuid
import zipfile

from . import dbx, dbxedit, fbrb, mods

KEPT = '.workbench-original'                                   # added to the name of the server's own archive
MARK = 'workbench_mods.json'                                   # in the server folder: what was put in
FIELD = re.compile(r'^(\s*<field name="([^"]+)">)([^<]*)(</field>\s*)$')
LINK = re.compile(r'^(\s*<field ref=")([^"]*)(" name="(WeaponFiring|ProjectileData)" ?/>\s*)$')
LOOKS = re.compile(r'^(Crosshair|Render|Fov|Zoom.*Fov|Visual|Lod|MinScreenArea)')     # only drawn: nothing the server has to know
MP_LEVEL = re.compile(r'(?i)(?:^|/)levels/((?!sp_)[^/]+)/level-00\.fbrb$')


def _lines(data):
    t = dbx.to_xml(data)
    return (t if not isinstance(t, bytes) else t.decode('utf-8', 'replace')).split('\n')


EMBED = '@embed'                                               # a row of edits: [EMBED, the dbx whose instances go into this one first]
GUID = re.compile(r'<instance guid="([^"]+)"')
FIRING = re.compile(r'ref="([^"/]+/[^"]*)/[0-9a-fA-F-]{36}" name="(?:WeaponFiring|ProjectileData)"')


def own_id(weapon, instance):
    """The id of an instance's copy inside a gun's file: the same on every PC and on the server."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'bcworkbench/embed/%s/%s' % (weapon.lower(), instance.lower())))


def embed(weapon, firing):
    """The gun's dbx with a copy of everything in the firing dbx at its end, under ids of its own."""
    w, f = dbxedit.Doc(weapon), dbxedit.Doc(firing)
    me = re.search(r'primaryInstance="([^"]+)"', w.xml()).group(1)
    ids = dict((g.lower(), own_id(me, g)) for g in GUID.findall(f.xml()))

    def text(i):
        t = f.strings[i]
        n = ids.get(t.lower())
        return w.sidx((n.upper() if t == t.upper() else n) if n else t)
    level, block = 0, []
    for nd in f.nodes:                                        # the partition is level 1, its instances begin there
        if nd.kind == 'close':
            level -= 1
            if level >= 1:
                block.append(copy.deepcopy(nd))
            continue
        if level >= 1:
            c = copy.deepcopy(nd)
            c.prefix, c.attrs = text(nd.prefix), [(text(a), text(b)) for a, b in nd.attrs]
            if nd.kind == 'string':
                c.value = text(nd.value)
            block.append(c)
        if nd.kind == 'open':
            level += 1
    end = max(i for i, nd in enumerate(w.nodes) if nd.kind == 'close')
    w.nodes[end:end] = block
    return w.to_bytes()


def edits(before, after):
    """The plain values that differ between two versions of a dbx: [[field, which one of that name, how many, value]]."""
    a, b = _lines(before), _lines(after)
    fa = [m for m in (FIELD.match(x) for x in a) if m]
    fb = [m for m in (FIELD.match(x) for x in b) if m]
    if [m.group(2) for m in fa] != [m.group(2) for m in fb]:
        return []                                             # another structure: more than values changed
    total, seen, out = {}, {}, []
    for m in fa:
        total[m.group(2)] = total.get(m.group(2), 0) + 1
    for x, y in zip(fa, fb):
        n = x.group(2)
        k = seen[n] = seen.get(n, -1) + 1
        if x.group(3) != y.group(3) and not LOOKS.match(n):
            out.append([n, k, total[n], y.group(3)])
    la, lb = [m for m in (LINK.match(x) for x in a) if m], [m for m in (LINK.match(x) for x in b) if m]
    if [m.group(4) for m in la] == [m.group(4) for m in lb]:
        for n in ('WeaponFiring', 'ProjectileData'):
            pa, pb = [m.group(2) for m in la if m.group(4) == n], [m.group(2) for m in lb if m.group(4) == n]
            out += [[n, k, len(pa), y, 'link'] for k, (x, y) in enumerate(zip(pa, pb)) if x != y]
    return out


def with_edits(data, todo, known=()):
    """(the server's dbx with these values, how many were set). known: the names of the files a link may lead to. A field the server's copy has a different number of times
    is left alone: then it is not clear which one is meant."""
    doc = dbxedit.Doc(data)
    text = doc.xml().split('\n')
    at, links = {}, {}
    inside = set(g.lower() for g in GUID.findall('\n'.join(text)))
    for i, l in enumerate(text):
        m = FIELD.match(l)
        if m:
            at.setdefault(m.group(2), []).append((i, m))
        m = LINK.match(l)
        if m:
            links.setdefault(m.group(4), []).append((i, m))
    done = 0
    for row in todo:
        name, k, total, value = row[:4]
        if row[4:]:                                           # a link: its file has to be there ("path/guid", or a guid in this file)
            have = links.get(name, [])
            there = value.rsplit('/', 1)[0].lower() + '.dbx' in known if '/' in value else value.lower() in inside
            if len(have) == total and have[k][1].group(2) != value and there:
                i, m = have[k]
                text[i] = m.group(1) + value + m.group(3)
                done += 1
            continue
        have = at.get(name, [])
        if len(have) == total and have[k][1].group(3) != value:
            i, m = have[k]
            text[i] = m.group(1) + value + m.group(4)
            done += 1
    if not done:
        return data, 0
    doc.apply_xml('\n'.join(text))
    return doc.to_bytes(), done


def _copies(before, after):
    """Does this version carry more things than the one before (see embed)?"""
    was = '\n'.join(_lines(before))
    return '<instance' in was and len(set(g.lower() for g in GUID.findall('\n'.join(_lines(after))))) > len(GUID.findall(was))


def _with_copies(before, after, firing):
    """The edits of a gun that carries copies of its firing files (see embed), or []."""
    was = '\n'.join(_lines(before))
    have = set(g.lower() for g in GUID.findall('\n'.join(_lines(after))))
    if '<instance' not in was or len(have) <= len(GUID.findall(was)):
        return []
    me, rows, todo, seen = re.search(r'primaryInstance="([^"]+)"', was).group(1), [], [r.lower() + '.dbx' for r in FIRING.findall(was)], set()
    while todo:
        n = todo.pop(0)
        if n in seen or n not in firing:
            continue
        seen.add(n)
        t = '\n'.join(_lines(firing[n]))
        todo += [r.lower() + '.dbx' for r in FIRING.findall(t)]
        if all(own_id(me, g) in have for g in GUID.findall(t)):
            before = embed(before, firing[n])
            rows.append([EMBED, n])
    return rows + edits(before, after) if rows else []


def _dbx_files(path):
    arc = fbrb.Archive(path)
    want = [e for e in arc.entries if e.name.lower().endswith('.dbx') and not e.is_deleted]
    got = arc.read_many(want)
    return dict((e.name.lower(), got[e]) for e in want if e in got)


def _stamp(path):
    st = os.stat(path)
    return [st.st_size, int(st.st_mtime)]


def collect(manager, cache_path=None, tell=None):
    """What the installed mods changed in the multiplayer levels: {level: {dbx name: edits}}, all lower case."""
    extra = extras(manager)                                   # patches the server gets too: values are compared after them
    patches = [(n, mods.parse_patch(t), t) for n, t in extra['patches']] if extra else []
    rels = []
    for rel in manager.applied:
        m = MP_LEVEL.search(rel.replace('\\', '/'))
        old = os.path.join(manager.backup_root, *rel.split('/'))
        if m and os.path.isfile(old):
            rels.append((0 if rel.lower().startswith('dist') else 1, rel, m.group(1).lower(), old, manager.index.full_path(rel)))
    rels.sort()                                               # Package after Dist: the game takes that one
    fixes = {}                                                # {archive: {dbx name: patches for it}}
    for r in rels:
        for n, ops, t in patches:
            if mods.patch_wanted(ops, r[1]):
                fixes.setdefault(r[1], {}).setdefault(n, []).append((ops, t))

    def stamps_of(rel, old, live):
        s = [_stamp(old), _stamp(live)]
        if rel in fixes:
            s.append(hashlib.sha1(json.dumps(sorted((n, [t for o, t in v]) for n, v in fixes[rel].items())).encode('utf-8')).hexdigest())
        return s

    rules = ['no cull trees', 'embed', LOOKS.pattern, LINK.pattern]                    # other rules: look again
    kept = {}                                                 # what was found in each archive the last time
    if cache_path:
        try:
            with open(cache_path) as fh:
                c = json.load(fh)
            if c['rules'] == rules:
                kept = c['archives']
        except (IOError, OSError, ValueError, KeyError, TypeError):
            pass
    out, orig, now, pairs, unread = {}, {}, {}, {}, []

    def firing():
        """The original firing files, for the rare gun that carries copies of them."""
        while unread:
            orig.update((n, d) for n, d in _dbx_files(unread.pop(0)).items() if 'firing' in n and n not in orig)
        return orig

    fresh = [r[1] for r in rels if (kept.get(r[1]) or [0])[0] != stamps_of(r[1], r[3], r[4])]
    for _o, rel, level, old, live in rels:
        if tell and rel in fresh:
            tell('Reading what your mods changed: %d of %d game archives...' % (fresh.index(rel) + 1, len(fresh)))
        stamps = stamps_of(rel, old, live)
        c = kept.get(rel)
        if c and c[0] == stamps:                              # not touched since: nothing to read (these are gigabytes)
            found = c[1]
            unread.append(old)
        else:
            a, b = _dbx_files(old), _dbx_files(live)
            for n, todo in fixes.get(rel, {}).items():
                if n in a:
                    try:
                        for ops, t in todo:
                            a[n] = mods.apply_patch(a[n], ops)
                    except mods.PatchError:
                        pass
            orig.update((n, d) for n, d in a.items() if 'firing' in n)
            found = {}
            for n in b:
                if 'staticculltree' in n:                      # the game and the server sort these lists differently
                    continue
                if n in a and a[n] != b[n]:
                    k = (n, hashlib.sha1(a[n]).digest(), hashlib.sha1(b[n]).digest())      # the same file is in many maps
                    if k not in pairs:
                        pairs[k] = edits(a[n], b[n]) or _with_copies(a[n], b[n], orig) or (
                            unread and _copies(a[n], b[n]) and _with_copies(a[n], b[n], firing())) or []
                    if pairs[k]:
                        found[n] = pairs[k]
        now[rel] = [stamps, found]
        if found:
            out.setdefault(level, {}).update(found)
    if cache_path:
        with open(cache_path, 'w') as fh:
            json.dump({'rules': rules, 'archives': now}, fh)
    return out


def extras(manager):
    """What the mods that are on bring for the server itself ("Server/<level> FbRB/<file>" in the mod): whole new files, such as
    guns the server does not know. Those mods' patches go to the server's copies too. None, or
    {'files': {level: {stored name: (type, bytes)}}, 'patches': [[dbx name, patch text]]}."""
    files, patches = {}, []
    for m in manager.installed:
        if not manager.is_enabled(m):
            continue
        with zipfile.ZipFile(m['package']) as z:
            if not any('server/' in n.lower() for n in z.namelist()):
                continue
        pkg = mods.Package(m['package'])
        if not pkg.server:
            continue
        types = mods.known_types(manager.index)
        for (level, disp), data in pkg.server.items():
            stored, typ = mods.display_to_stored(disp, types)
            files.setdefault(level, {})[stored] = (typ, data)
        patches += [[n.lower(), t] for n, t in sorted(pkg.patches.items())]
    return {'files': files, 'patches': patches} if files else None


def _archives(server_dir):
    """The server's level archives: {level: path}."""
    out = {}
    base = os.path.join(server_dir, 'dist', 'linux', 'levels')
    if os.path.isdir(base):
        for n in os.listdir(base):
            p = os.path.join(base, n, 'level-00.fbrb')
            if os.path.isfile(p) and not n.lower().startswith('sp_'):
                out[n.lower()] = p
    return out


def _read_mark(server_dir):
    try:
        with open(os.path.join(server_dir, MARK)) as fh:
            return json.load(fh)
    except (IOError, OSError, ValueError):
        return {}


def undo(server_dir):
    """Puts the server's own files back. Returns how many there were."""
    n = 0
    for p in _archives(server_dir).values():
        if os.path.isfile(p + KEPT):
            os.remove(p)
            os.rename(p + KEPT, p)
            n += 1
    if os.path.isfile(os.path.join(server_dir, MARK)):
        os.remove(os.path.join(server_dir, MARK))
    return n


def is_applied(server_dir):
    return os.path.isfile(os.path.join(server_dir, MARK)) or any(os.path.isfile(p + KEPT) for p in _archives(server_dir).values())


def apply(server_dir, changes, log=None, tell=None, extra=None):
    """Gives the server these values. Returns {dbx name: values set}. Does nothing when they are in already, and leaves
    the archives alone that have theirs."""
    print_ = hashlib.sha1(json.dumps(changes, sort_keys=True).encode('utf-8')).hexdigest()
    bring, patches, xsum = {}, [], ''
    if extra:
        bring = extra['files']
        patches = [(n, mods.parse_patch(t), t) for n, t in extra['patches']]
        xsum = hashlib.sha1(repr([sorted((l, n, hashlib.sha1(d).hexdigest()) for l, f in bring.items() for n, (t, d) in f.items()),
                                  extra['patches']]).encode('utf-8')).hexdigest()
        print_ += xsum
    mark = _read_mark(server_dir)
    if mark.get('print') == print_ and all(os.path.isfile(p) and _stamp(p) == s for p, s in mark.get('files', [])):
        return mark.get('set', {})
    if not changes and not extra:
        undo(server_dir)
        return {}
    any_level = {}                                            # the common copy counts for levels with a copy of their own
    for level in sorted(changes, key=lambda l: l == 'mp_common'):
        any_level.update(changes[level])
    before = dict((p, s) for p, s in mark.get('files', []))
    parts = mark.get('parts', {})                             # {archive: [what went into it, values set]}
    done, files, now = {}, [], {}
    everywhere, base = set(), {}                              # what is loaded on every map; the firing files that go into a gun's file
    try:
        with open(os.path.join(server_dir, MARK), 'w') as fh:    # cut short here: the next time does every archive again
            json.dump({}, fh)
        common = _archives(server_dir).get('mp_common')
        if common:
            arc = fbrb.Archive(common + KEPT if os.path.isfile(common + KEPT) else common)
            everywhere = set(e.name.lower() for e in arc.entries if not e.is_deleted)
            need = set(row[1] for rows in any_level.values() for row in rows if row[0] == EMBED)
            base = dict((e.name.lower(), d) for e, d in arc.read_many(
                [e for e in arc.entries if e.name.lower() in need and not e.is_deleted]).items())
        sums = sorted((n, hashlib.sha1(d).hexdigest()) for n, d in base.items())
        todo = sorted(_archives(server_dir).items())
        for at, (level, path) in enumerate(todo):
            own = path + KEPT if os.path.isfile(path + KEPT) else path      # the server's own file
            arc = fbrb.Archive(own)
            fix = {}                                          # {dbx name: patches for this level's copy}
            for n, ops, t in patches:
                if mods.patch_wanted(ops, 'package/levels/%s/level-00.fbrb' % level):
                    fix.setdefault(n, []).append(ops)
            more = bring.get(level, {})
            want = [e for e in arc.entries if (e.name.lower() in any_level or e.name.lower() in fix) and not e.is_deleted]
            rows_of = dict((n, changes.get(level, {}).get(n) or any_level.get(n, [])) for n in (e.name.lower() for e in want))
            part = hashlib.sha1(json.dumps([rows_of, _stamp(own), sums] + ([xsum] if more or any(n in fix for n in rows_of) else []),
                                           sort_keys=True).encode('utf-8')).hexdigest()
            was = parts.get(path)
            if (want or more) and own != path and was and was[0] == part and before.get(path) == _stamp(path):
                now[path] = was                               # has exactly this already
                files.append([path, before[path]])
                for n, k in was[1].items():
                    done[n] = max(done.get(n, 0), k)
                continue
            new, sets = {}, {}
            if want:
                if tell:
                    tell("Giving the server your mods' values: %s (%d of %d)..." % (level, at + 1, len(todo)))
                got = arc.read_many(want)
                known = everywhere | set(e.name.lower() for e in arc.entries if not e.is_deleted)
                for e in want:
                    n = e.name.lower()
                    try:
                        data, rows = got[e], rows_of[n]
                        fixed = 0
                        for ops in fix.get(n, ()):           # first the patches: the values were compared after them
                            try:
                                data, fixed = mods.apply_patch(data, ops), fixed + 1
                            except mods.PatchError as ex:
                                if log:
                                    log('Private Match: %s (%s) stays as it is on the server (%s).' % (e.name, level, ex))
                        for row in rows:
                            if row[0] == EMBED:
                                data = embed(data, base[row[1]])
                        data, k = with_edits(data, [row for row in rows if row[0] != EMBED], known)
                        k += fixed
                    except Exception as ex:                   # a file that cannot be changed stays as it is
                        if log:
                            log('Private Match: %s stays as it is on the server (%s).' % (e.name, ex))
                        continue
                    if k:
                        new[e.name] = data
                        sets[n] = k
            if not new and not more:
                if own != path:                               # nothing for this one any more
                    os.remove(path)
                    os.rename(own, path)
                continue
            if more:
                sets['new files.dbx'] = len(more)
            for n, k in sets.items():
                done[n] = max(done.get(n, 0), k)
            tmp = path + '.new'
            if more:
                have = dict((e.name.lower(), e.name) for e in arc.entries if not e.is_deleted)
                new.update((have[n.lower()], d) for n, (t, d) in more.items() if n.lower() in have)
                fbrb.modify_archive(own, tmp, new, [(n, t, d) for n, (t, d) in sorted(more.items()) if n.lower() not in have])
            else:
                fbrb.replace_files(own, tmp, new)
            if own == path:
                os.rename(path, path + KEPT)
            else:
                os.remove(path)
            os.rename(tmp, path)
            files.append([path, _stamp(path)])
            now[path] = [part, sets]
        with open(os.path.join(server_dir, MARK), 'w') as fh:
            json.dump({'print': print_, 'files': files, 'set': done, 'parts': now}, fh, indent=1)
    except Exception:
        undo(server_dir)
        raise
    return done
