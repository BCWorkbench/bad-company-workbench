"""Run by the build on Windows: can Workbench tell a running program its match number (fbwb/serverid.py)?"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from fbwb import serverid

if len(sys.argv) > 1:                                       # the stand-in server: holds the code, then shows it
    import ctypes
    buf = ctypes.create_string_buffer(serverid.OLD, 6)
    print(ctypes.addressof(buf), flush=True)
    sys.stdin.readline()
    print(buf.raw.hex(), flush=True)
    sys.exit()

p = subprocess.Popen([sys.executable, os.path.abspath(__file__), 'server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     universal_newlines=True)
at = int(p.stdout.readline())
why = [serverid.set_number(p.pid, [at], n) for n in (1003, 1041)] + [serverid.set_number(p.pid, [at + 1], 7)]
got = p.communicate('go\n')[0].strip()
print(why, got)
if why[:2] != [None, None] or not why[2] or got != serverid.new(1041).hex():
    sys.exit('The join check failed.')

# the black windows: started the way Private Match starts them, on real Windows
if os.name == 'nt':
    from fbwb import privmatch
    class Fake(object):
        procs = []
    q = privmatch.Match._start(Fake(), [sys.executable, '-c', 'import time; time.sleep(3)'], os.getcwd(), first=True)
    print('started', q.pid, q.wait())
    if q.returncode:
        sys.exit('A program could not be started.')
