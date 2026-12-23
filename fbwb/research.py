"""Send files to a private GitHub repository ("research archive") so they can be read later without
uploading them by hand. Uses the GitHub sign-in of the GitHub CLI (gh), which publish\\Publish Release.bat
sets up; the sign-in token is only kept in memory.

Files bigger than PART_SIZE are stored as pieces: name.part001, name.part002, ... plus name.parts.json
(size, sha256, piece count) so they can be joined again. Files already there with the same content are
skipped, so sending again only uploads what changed.
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import time

try:
    from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
    from urllib.error import HTTPError, URLError
    from urllib.parse import quote, urlparse
except ImportError:
    from urllib2 import Request, urlopen, HTTPError, URLError, HTTPRedirectHandler, build_opener
    from urllib import quote
    from urlparse import urlparse

API = os.environ.get('BCWB_GITHUB_API', 'https://api.github.com')
REPO_NAME = 'bc-research'
PART_SIZE = 20 * 1024 * 1024
README = """# Bad Company research archive (private)

Files sent from Bad Company Workbench ("Send to Claude", Ctrl+Shift+A) for modding research.
Keep this repository **private**: it can hold game files.

Big files are split into `name.partNNN` pieces with a `name.parts.json` that lists them.
"""


class ResearchError(Exception):
    pass


def find_gh():
    names = ['gh.exe', 'gh'] if os.name == 'nt' else ['gh']
    for d in os.environ.get('PATH', '').split(os.pathsep):
        for n in names:
            p = os.path.join(d.strip('"'), n)
            if os.path.isfile(p):
                return p
    for p in (r'C:\Program Files\GitHub CLI\gh.exe', r'C:\Program Files (x86)\GitHub CLI\gh.exe',
              os.path.expandvars(r'%LOCALAPPDATA%\Programs\GitHub CLI\gh.exe')):
        if os.path.isfile(p):
            return p
    return None


def get_token(gh=None):
    gh = gh or find_gh()
    if os.environ.get('BCWB_GITHUB_TOKEN'):          # for testing
        return os.environ['BCWB_GITHUB_TOKEN']
    if not gh:
        raise ResearchError('The GitHub CLI (gh) is not installed. Run publish\\Publish Release.bat once '
                            '(it installs it), or click "Sign In to GitHub".')
    flags = 0x08000000 if os.name == 'nt' else 0          # CREATE_NO_WINDOW
    try:
        p = subprocess.Popen([gh, 'auth', 'token'], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=flags)
        out, _err = p.communicate()
    except OSError as ex:
        raise ResearchError('Could not run the GitHub CLI: %s' % ex)
    tok = out.decode('ascii', 'replace').strip() if isinstance(out, bytes) else out.strip()
    if p.returncode != 0 or not tok:
        raise ResearchError('Not signed in to GitHub yet. Click "Sign In to GitHub".')
    return tok


def sign_in(gh=None):
    """Open a console window that signs in to GitHub in the browser (no password is typed in Workbench)."""
    gh = gh or find_gh()
    if os.name != 'nt':
        raise ResearchError('Run "gh auth login --web" in a terminal.')
    if gh:
        cmd = '"%s" auth login --hostname github.com --git-protocol https --web & pause' % gh
    else:
        cmd = ('winget install --id GitHub.cli -e --accept-source-agreements --accept-package-agreements & '
               'echo. & echo Close this window and click "Sign In to GitHub" again. & pause')
    subprocess.Popen('start "GitHub sign-in" cmd /c "%s"' % cmd, shell=True)


class Client(object):
    def __init__(self, token):
        self.token = token

    def call(self, method, path, body=None, ok404=False):
        data = json.dumps(body).encode('utf-8') if body is not None else None
        req = Request(API + path, data=data, headers={
            'Authorization': 'Bearer ' + self.token, 'Accept': 'application/vnd.github+json',
            'User-Agent': 'BC-Workbench', 'Content-Type': 'application/json'})
        req.get_method = lambda: method
        for attempt in range(6):
            try:
                r = urlopen(req, timeout=300)
                txt = r.read()
                return json.loads(txt.decode('utf-8')) if txt else {}
            except HTTPError as ex:
                if ex.code == 404 and ok404:
                    return None
                try:
                    msg = json.loads(ex.read().decode('utf-8')).get('message', '')
                except Exception:
                    msg = ''
                busy = ex.code in (429, 502, 503) or (ex.code == 403 and 'rate limit' in msg.lower())
                if busy and attempt < 5:               # GitHub asks us to slow down: wait and try again
                    wait = ex.headers.get('Retry-After') if ex.headers else None
                    time.sleep(min(int(wait) if wait and wait.isdigit() else 30 * (attempt + 1), 300))
                    continue
                raise ResearchError('GitHub answered %s %s' % (ex.code, msg))
            except URLError as ex:
                if attempt < 2:
                    time.sleep(10)
                    continue
                raise ResearchError('Could not reach GitHub: %s' % getattr(ex, 'reason', ex))

    def login(self):
        return self.call('GET', '/user')['login']

    def ensure_repo(self, owner):
        """Make the private research repository if it is not there; refuse to use it if it is public."""
        r = self.call('GET', '/repos/%s/%s' % (owner, REPO_NAME), ok404=True)
        if r is None:
            r = self.call('POST', '/user/repos', {'name': REPO_NAME, 'private': True, 'auto_init': False,
                                                  'description': 'Bad Company Workbench research files (private)'})
            self.put('%s/%s' % (owner, REPO_NAME), 'README.md', README.encode('utf-8'), 'Start the research archive')
        if not r.get('private'):
            raise ResearchError('%s/%s is public. Make it private on GitHub first (it can hold game files).'
                                % (owner, REPO_NAME))
        return '%s/%s' % (owner, REPO_NAME)

    def remote_sha(self, repo, path):
        r = self.call('GET', '/repos/%s/contents/%s' % (repo, quote(path)), ok404=True)
        return r.get('sha') if isinstance(r, dict) else None

    def put(self, repo, path, data, message):
        content = base64.b64encode(data).decode('ascii')
        for attempt in range(8):
            sha = self.remote_sha(repo, path)
            if sha == git_sha(data):
                return False                                  # already there, same content
            body = {'message': message, 'content': content}
            if sha:
                body['sha'] = sha
            try:
                self.call('PUT', '/repos/%s/contents/%s' % (repo, quote(path)), body)
                return True
            except ResearchError as ex:
                # 409/422: someone else wrote to the archive at the same moment (another upload, or Claude).
                # Read it again and retry instead of stopping the whole upload.
                txt = str(ex)
                if attempt < 7 and (' 409 ' in txt + ' ' or ' 422 ' in txt + ' '):
                    time.sleep(3 + 4 * attempt)
                    continue
                raise


def builds_index(client, owner):
    """Mod builds Claude put in the research archive (builds/index.json): [entry], or [] if there are none.
    Each entry: name, version, game, file (path in the repository), sha (git blob), size, date, summary."""
    repo = '%s/%s' % (owner, REPO_NAME)
    r = client.call('GET', '/repos/%s/contents/builds/index.json' % repo, ok404=True)
    if not isinstance(r, dict) or not r.get('content'):
        return []
    data = json.loads(base64.b64decode(r['content']).decode('utf-8'))
    return [e for e in data.get('builds', []) if e.get('file') and e.get('sha')]


def fetch_build(client, owner, entry, dest):
    """Downloads one build (by its git blob, so files over 1 MB work too) to dest and checks it."""
    repo = '%s/%s' % (owner, REPO_NAME)
    r = client.call('GET', '/repos/%s/git/blobs/%s' % (repo, entry['sha']))
    data = base64.b64decode(r['content'])
    if git_sha(data) != entry['sha']:
        raise ResearchError('The download of %s is damaged; try again.' % entry['file'])
    tmp = dest + '.part'
    with open(tmp, 'wb') as fh:
        fh.write(data)
    if os.path.exists(dest):
        os.remove(dest)
    os.rename(tmp, dest)
    return dest


def packs_index(client, owner):
    """Server packs in the research archive (packs/index.json): [entry]. Each entry: id, name, kind ('server' or
    'emulator'), folder, version, size, sha256, summary and pieces: [git blob sha of each piece, in order]."""
    repo = '%s/%s' % (owner, REPO_NAME)
    r = client.call('GET', '/repos/%s/contents/packs/index.json' % repo, ok404=True)
    if not isinstance(r, dict) or not r.get('content'):
        return []
    data = json.loads(base64.b64decode(r['content']).decode('utf-8'))
    return [e for e in data.get('packs', []) if e.get('pieces') and e.get('sha256') and e.get('folder')]


def fetch_pack(client, owner, entry, dest, progress=None):
    """Downloads a pack piece by piece to dest (a zip) and checks every piece and the whole."""
    repo = '%s/%s' % (owner, REPO_NAME)
    h = hashlib.sha256()
    tmp = dest + '.part'
    try:
        with open(tmp, 'wb') as fh:
            for i, sha in enumerate(entry['pieces']):
                if progress:
                    progress(i, len(entry['pieces']))
                data = base64.b64decode(client.call('GET', '/repos/%s/git/blobs/%s' % (repo, sha))['content'])
                if git_sha(data) != sha:
                    raise ResearchError('Piece %d of %s is damaged; try again.' % (i + 1, entry['name']))
                h.update(data)
                fh.write(data)
        if h.hexdigest() != entry['sha256']:
            raise ResearchError('The download of %s is damaged; try again.' % entry['name'])
        if os.path.exists(dest):
            os.remove(dest)
        os.rename(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return dest


def git_sha(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


def clean_path(p):
    p = p.replace('\\', '/').strip('/')
    return '/'.join(x for x in p.split('/') if x not in ('', '.', '..'))


def upload_item(client, repo, dest, read, size, progress=None):
    """Upload one item. read(offset, n) -> bytes. Returns 'sent', 'same' or 'pieces'."""
    dest = clean_path(dest)
    if size <= PART_SIZE:
        data = read(0, size)
        return 'sent' if client.put(repo, dest, data, 'Add %s' % dest) else 'same'
    count = (size + PART_SIZE - 1) // PART_SIZE
    h = hashlib.sha256()
    changed = False
    for i in range(count):
        if progress:
            progress(i, count)
        chunk = read(i * PART_SIZE, PART_SIZE)
        h.update(chunk)
        changed |= client.put(repo, '%s.part%03d' % (dest, i + 1), chunk,
                              'Add %s (piece %d of %d)' % (dest, i + 1, count))
    manifest = {'file': os.path.basename(dest), 'size': size, 'sha256': h.hexdigest(), 'pieces': count,
                'piece_size': PART_SIZE}
    changed |= client.put(repo, dest + '.parts.json', json.dumps(manifest, indent=1).encode('utf-8'),
                          'Add %s (list)' % dest)
    return 'pieces' if changed else 'same'


def file_reader(path):
    def read(off, n):
        with open(path, 'rb') as fh:
            fh.seek(off)
            return fh.read(n)
    return read


def bytes_reader(data):
    return lambda off, n: data[off:off + n]


class _NoAuthOnOtherHost(HTTPRedirectHandler):
    """GitHub sends file downloads to another server: don't pass the sign-in token along."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)
        if new is not None and urlparse(newurl).netloc != urlparse(req.get_full_url()).netloc:
            for k in list(new.headers):
                if k.lower() == 'authorization':
                    del new.headers[k]
        return new


def download_private(token, url, dest, progress=None):
    """Download a file from the GitHub API that needs the sign-in (a build artifact)."""
    req = Request(url, headers={'Authorization': 'Bearer ' + token, 'User-Agent': 'BC-Workbench',
                                'Accept': 'application/vnd.github+json'})
    try:
        r = build_opener(_NoAuthOnOtherHost()).open(req, timeout=300)
    except HTTPError as ex:
        raise ResearchError('GitHub answered %s while downloading the build' % ex.code)
    except URLError as ex:
        raise ResearchError('Could not reach GitHub: %s' % getattr(ex, 'reason', ex))
    total = int(r.headers.get('Content-Length') or 0)
    got = 0
    with open(dest, 'wb') as fh:
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            got += len(chunk)
            if progress:
                progress(got, total)
    return dest


def prebuilt_zip(client, repo, version, windows, workdir, progress=None):
    """The finished test build of `version` from GitHub Actions, as a path to the update zip, or None.
    windows: the .exe build (else the Python one)."""
    import zipfile
    sha = client.call('GET', '/repos/%s/commits/main' % repo)['sha']
    runs = client.call('GET', '/repos/%s/actions/workflows/build-exe.yml/runs?head_sha=%s&status=success&per_page=5'
                       % (repo, sha)).get('workflow_runs') or []
    for run in runs:
        arts = client.call('GET', '/repos/%s/actions/runs/%s/artifacts' % (repo, run['id'])).get('artifacts') or []
        for a in arts:
            if a.get('name') != 'windows-exe' or a.get('expired'):
                continue
            outer = os.path.join(workdir, 'bcwb_build_%s.zip' % version)
            download_private(client.token, a['archive_download_url'], outer, progress)
            z = zipfile.ZipFile(outer)
            for n in z.namelist():
                low = n.lower()
                if low.endswith('.zip') and version in n and (('windows' in low) == bool(windows)):
                    inner = os.path.join(workdir, os.path.basename(n))
                    with open(inner, 'wb') as fh:
                        fh.write(z.read(n))
                    z.close()
                    try:
                        os.remove(outer)
                    except OSError:
                        pass
                    return inner
            z.close()
    return None
