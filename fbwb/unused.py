"""Find unused and cut content in Frostbite 1.x archives (Bad Company 1 and 2).

Every dbx (and every small resource) is read once; all the names and references in it are collected. Then:
  * unreferenced: files no OTHER file refers to (by reference, by name, or a model's level-of-detail data whose
    model is referred to). Candidates for unused content: some are loaded by the game directly (a level's
    main file, for example), so this is a list to look through, not proof.
  * missing: references to files that are in none of the scanned archives. These often point at cut content
    (a removed weapon, level or sound), or at files that live in archives that weren't scanned.

Works on Python 2.7 and 3.
"""
import json
import os
import re

from . import fbrb, dbxedit

GUID = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
PRINTABLE = re.compile(br'[\x20-\x7e]{6,}')
WAVE_DATA = re.compile(r'_wavedata\w*$')   # a sound's streamed data (X_waveDataSns_1) belongs to X_wave
LEVEL_COPY = re.compile(r'^levels/[^/]+/(emitters/.*)$')   # a level's own copy of a shared effect
LEVEL_TOP = re.compile(r'^levels/[^/]+(/[^/]+|_description)$')  # a level's own main files: loaded with the level
LOD = re.compile(r'_lod\d+_(data|soot)$')     # a model's detail levels and their soot (scorch) meshes
# resource types whose contents are worth scanning for names (small, and they name other files)
NAMING_TYPES = set(['SkinnedMeshSet', 'RigidMeshSet', 'CompositeMeshSet', 'TreeMeshSet', 'AnimTreeInfo',
                    'SootMesh', 'OccluderMesh', 'GrannyModel', 'IrradianceVolume', 'HavokPhysicsData'])
# compiled shader databases name the textures materials use (Bad Company 1 keeps them in the level archives)
SHADER_DB_TYPES = set(['Dx9ShaderDatabase', 'Dx10ShaderDatabase', 'Ps3ShaderDatabase', 'XenonShaderDatabase'])
TEXTURE_TYPES = set(['ITexture', 'XenonTexture', 'Ps3Texture'])
CACHE_VERSION = 2
# loaded by the engine by convention (shaders, terrain, water, AI paths, light volumes, ...), not referred to
ENGINE_TYPES = set(['XenonPixelShader', 'XenonVertexShader', 'Dx9ShaderDatabase', 'Dx10ShaderDatabase',
                    'Dx10PixelShader', 'Dx10VertexShader', 'Ps3ShaderDatabase', 'TerrainHeightfield',
                    'VisualTerrain', 'WaterMesh', 'VisualWater', 'PathDataDefinition', 'IrradianceVolume',
                    'OccluderMesh', 'TerrainLayerCombinations', 'TerrainMaterialMap'])


def _key(name):
    """'Objects/Foo/Bar.dbx' -> 'objects/foo/bar' (how references spell names)."""
    n = name.replace('\\', '/').lower()
    for ext in ('.dbx', '.res'):
        if n.endswith(ext):
            return n[:-len(ext)]
    return n


def _strings_of(name, typ, data):
    """Every name-like string in one file."""
    out = set()
    if name.lower().endswith('.dbx') and data[:8] == b'{binary}':
        try:
            doc = dbxedit.Doc(data)
            strs = doc.strings
        except Exception:
            strs = [m.group().decode('latin-1') for m in PRINTABLE.finditer(data)]
    else:
        strs = [m.group().decode('latin-1') for m in PRINTABLE.finditer(data)]
    for s in strs:
        if not isinstance(s, str):
            try:
                s = s.decode('latin-1')
            except Exception:
                continue
        s = s.strip().replace('\\', '/')
        if '/' not in s or len(s) > 300:
            continue
        low = s.lower()
        out.add(low)
        head, _, tail = low.rpartition('/')
        if GUID.match(tail):
            out.add(head)                      # a reference: partition/guid -> the partition (a dbx file)
        if low.endswith('.res') or low.endswith('.dbx'):
            out.add(low[:-4])
    return out


def scan_archive(path, cache_dir=None, log=None):
    """{'files': [[name, type, size]], 'strings': {file key: [strings]}} for one archive (cached by size/date)."""
    st = os.stat(path)
    cfile = None
    if cache_dir:
        import hashlib
        h = hashlib.sha1(('%s|%d|%d|%d' % (os.path.abspath(path).lower(), st.st_size, int(st.st_mtime),
                                            CACHE_VERSION)).encode('utf-8')).hexdigest()
        cfile = os.path.join(cache_dir, h + '.json')
        if os.path.exists(cfile):
            try:
                with open(cfile) as fh:
                    return json.load(fh)
            except Exception:
                pass
    a = fbrb.Archive(path)
    files = [[e.name, e.type, e.size] for e in a.entries if e.type != '*deleted*']
    shader_dbs = sum(1 for e in a.entries if e.type in SHADER_DB_TYPES)
    want = [e for e in a.entries if e.type != '*deleted*' and
            (e.name.lower().endswith('.dbx') or (e.type in NAMING_TYPES and e.size < 4 * 1024 * 1024) or
             (e.type in SHADER_DB_TYPES and e.size < 64 * 1024 * 1024))]
    got = a.read_many(want) if want else {}
    strings = {}
    for e in want:
        d = got.get(e)
        if d is None:
            continue
        s = _strings_of(e.name, e.type, d)
        if s:
            strings[_key(e.name)] = sorted(s)
    res = {'files': files, 'strings': strings, 'shader_dbs': shader_dbs}
    if cfile:
        try:
            if not os.path.isdir(cache_dir):
                os.makedirs(cache_dir)
            with open(cfile, 'w') as fh:
                json.dump(res, fh)
        except (IOError, OSError):
            pass
    return res


def analyze(scans):
    """scans: {archive rel path: scan_archive(...)}. Returns the report dict."""
    where = {}            # file key -> (display name, type, [archives])
    for rel, sc in scans.items():
        for name, typ, size in sc['files']:
            k = _key(name)
            w = where.get(k)
            if w is None:
                where[k] = w = [name, typ, size, []]
            w[3].append(rel)
    users = {}            # string -> set of file keys that contain it
    for rel, sc in scans.items():
        for fk, strs in sc['strings'].items():
            for s in strs:
                users.setdefault(s, set()).add(fk)

    def referenced(k):
        cands = [k]
        if LOD.search(k):
            cands.append(LOD.sub('', k))         # model data is used through its model
        m = LEVEL_COPY.match(k)
        if m:
            cands.append(m.group(1))             # referred to by its shared name
        if WAVE_DATA.search(k):
            cands.append(WAVE_DATA.sub('_wave', k))  # streamed sound data is used through its sound
        for c in cands:
            u = users.get(c)
            if u and (len(u) > 1 or k not in u):  # someone OTHER than the file itself names it
                return True
        return False

    # a resource with a dbx of the same name is used when that dbx is
    have_shader_dbs = any(sc.get('shader_dbs') for sc in scans.values())
    unref, engine, textures = [], [], []
    for k, (name, typ, size, rels) in where.items():
        if referenced(k):
            continue
        row = {'name': name, 'type': typ, 'size': size, 'archives': sorted(set(rels))}
        if typ in ENGINE_TYPES or LEVEL_TOP.match(k):
            engine.append(row)
        elif typ in TEXTURE_TYPES and not have_shader_dbs:
            textures.append(row)          # materials name textures inside compiled shaders we couldn't read
        else:
            unref.append(row)
    unref.sort(key=lambda r: r['name'].lower())
    engine.sort(key=lambda r: r['name'].lower())
    textures.sort(key=lambda r: r['name'].lower())

    # material names inside compiled shader databases ("<mesh>/<shader name>" strings): a mesh's reference to
    # one of these is found, even though there is no file of that name
    shader_names = set()
    for rel, sc in scans.items():
        for fk, strs in sc['strings'].items():
            w = where.get(fk + '.res') or where.get(fk)
            if w is None or w[1] not in SHADER_DB_TYPES:
                continue
            for x in strs:
                i = x.find('/')
                while i >= 0:
                    shader_names.add(x[i + 1:])
                    i = x.find('/', i + 1)
    known = set(where)
    known.update(m.group(1) for m in (LEVEL_COPY.match(k) for k in where) if m)
    missing = {}
    for s, us in users.items():
        if s in known or ' ' in s or s.startswith(('http', 'c:/', 'd:/', '//', '/')):
            continue
        head, _, tail = s.rpartition('/')
        if GUID.match(tail):
            if head in known or '/' not in head:
                continue
            target = head
        elif s.endswith(('.res', '.dbx')):
            target = s[:-4]
            if target in known:
                continue
        else:
            continue                              # plain strings are not always file names
        if target in shader_names:
            continue
        missing.setdefault(target, set()).update(us)
    miss = [{'name': t, 'referenced_by': sorted(missing[t])[:20], 'count': len(missing[t])}
            for t in sorted(missing)]
    return {'files': len(where), 'archives': len(scans), 'unreferenced': unref, 'engine': engine,
            'textures': textures, 'missing': miss}


def write_report(rep, path, title='Unused content report'):
    """A plain text report, grouped by folder."""
    lines = [title, '=' * len(title), '',
             '%d files in %d archives.' % (rep['files'], rep['archives']), '',
             'MISSING: referenced, but not in any scanned archive (%d)' % len(rep['missing']),
             '  Often cut content; or the file is in an archive that wasn\'t scanned.', '']
    for m in rep['missing']:
        lines.append('  %s   <- %s%s' % (m['name'], ', '.join(m['referenced_by'][:3]),
                                         ' (+%d more)' % (m['count'] - 3) if m['count'] > 3 else ''))
    lines += ['', 'UNREFERENCED: nothing else refers to these (%d)' % len(rep['unreferenced']),
              '  Candidates for unused content. Some are loaded by the game directly (a level\'s main file, for',
              '  example), so check before calling them unused.', '']
    folder = None
    for u in rep['unreferenced']:
        f = u['name'].rsplit('/', 1)[0] if '/' in u['name'] else ''
        if f.lower() != (folder or '').lower():
            folder = f
            lines.append('  [%s]' % f)
        lines.append('    %-60s %-18s %9d  %s' % (u['name'].rsplit('/', 1)[-1], u['type'], u['size'],
                                                   ', '.join(u['archives'][:2])))
    if rep.get('textures'):
        lines += ['', 'TEXTURES NOTHING NAMES (%d)' % len(rep['textures']),
                  '  This game keeps material settings in compiled shader files outside the archives, so many of',
                  '  these are used after all. Treat as weak candidates.', '']
        lines += ['    %-70s %9d' % (u['name'], u['size']) for u in rep['textures']]
    lines += ['', 'LOADED BY THE ENGINE: types the game loads by convention, not by reference (%d)'
              % len(rep.get('engine', [])), '  (shaders, terrain, water, AI paths, ...) - listed for completeness.', '']
    lines += ['    %-70s %s' % (u['name'], u['type']) for u in rep.get('engine', [])]
    with open(path, 'w') as fh:
        fh.write('\n'.join(lines) + '\n')
