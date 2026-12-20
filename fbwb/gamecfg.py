# -*- coding: utf-8 -*-
"""Bad Company 2 settings.ini: find, read and write it without disturbing anything we don't know about."""
from __future__ import print_function

import os
import re
import subprocess
import sys

# (section, key, label, kind, choices or (min, max), tooltip)
QUALITY = ['low', 'medium', 'high']
FIELDS = [
    # Display
    ('WindowSettings', 'Fullscreen', 'Fullscreen', 'bool', None, 'Off runs the game in a window.'),
    ('WindowSettings', 'VSync', 'VSync (lock frame rate to refresh rate)', 'bool', None,
     'Stops tearing and caps the frame rate at the refresh rate. BC2 has no other frame-rate limit setting.'),
    ('Graphics', 'Fov', 'Field of view', 'int', (45, 90), 'Vertical field of view. The game default is 55.'),
    ('Graphics', 'DxVersion', 'DirectX version', 'choice', ['auto', '9', '10', '11'],
     'auto picks the best your card supports. 9 can help on old cards or Linux/Wine.'),
    ('Graphics', 'RenderAheadLimit', 'Frames rendered ahead', 'choice', ['0', '1', '2', '3'],
     'Lower means less input lag, higher can be smoother. Game default is 2.'),
    # Quality
    ('Graphics', 'MainQuality', 'Overall preset', 'choice', ['low', 'medium', 'high', 'custom'],
     'Set to custom automatically when you change any single option below.'),
    ('Graphics', 'Texture', 'Texture quality', 'choice', QUALITY, ''),
    ('Graphics', 'Shadows', 'Shadow quality', 'choice', QUALITY, ''),
    ('Graphics', 'Effects', 'Effects quality', 'choice', QUALITY, 'Explosions, smoke, particles.'),
    ('Graphics', 'Detail', 'Mesh detail', 'choice', QUALITY, ''),
    ('Graphics', 'Terrain', 'Terrain quality', 'choice', QUALITY, ''),
    ('Graphics', 'Water', 'Water quality', 'choice', QUALITY, ''),
    ('Graphics', 'Overgrowth', 'Trees and large plants', 'choice', QUALITY, ''),
    ('Graphics', 'Undergrowth', 'Grass and small plants', 'choice', QUALITY, ''),
    ('Graphics', 'StaticObjects', 'Buildings and props', 'choice', QUALITY, ''),
    ('Graphics', 'Soldiers', 'Soldier detail', 'choice', QUALITY, ''),
    ('Graphics', 'Vehicles', 'Vehicle detail', 'choice', QUALITY, ''),
    ('Graphics', 'MSAA', 'Anti-aliasing (MSAA)', 'choice', ['0', '2', '4', '8'], '0 is off.'),
    ('Graphics', 'Aniso', 'Texture filtering (anisotropic)', 'choice', ['1', '2', '4', '8', '16'],
     'Sharper textures at an angle. 16 costs very little on modern cards.'),
    ('Graphics', 'HSAO', 'Ambient occlusion (HBAO)', 'bool', None, 'Soft shadows in corners. Costs some speed.'),
    ('Graphics', 'Bloom', 'Bloom', 'bool', None, 'Glow around bright light.'),
    # Sound
    ('Sound', 'Quality', 'Sound quality', 'choice', QUALITY, ''),
    ('Sound', 'VoipEnable', 'Voice chat', 'bool', None, ''),
]
PRESET_KEYS = set(k for s, k, _l, kind, c, _t in FIELDS if s == 'Graphics' and c is QUALITY)


def documents_folder():
    """The real Documents folder on Windows (follows OneDrive / moved folders), else ~/Documents."""
    if sys.platform.startswith('win'):
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def default_path():
    return os.path.join(documents_folder(), 'BFBC2', 'settings.ini')


class SettingsFile(object):
    """Keeps every line as it was; only the values we set are changed or added."""

    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            raw = f.read()
        self.newline = '\r\n' if b'\r\n' in raw else '\n'
        self.lines = raw.decode('latin-1').splitlines()

    def _find(self, section, key):
        cur = None
        for i, line in enumerate(self.lines):
            s = line.strip()
            m = re.match(r'^\[(.+)\]$', s)
            if m:
                cur = m.group(1)
                continue
            if cur and cur.lower() == section.lower() and '=' in s:
                k = s.split('=', 1)[0].strip()
                if k.lower() == key.lower():
                    return i
        return None

    def get(self, section, key, default=None):
        i = self._find(section, key)
        if i is None:
            return default
        return self.lines[i].split('=', 1)[1].strip()

    def set(self, section, key, value):
        i = self._find(section, key)
        if i is not None:
            self.lines[i] = '%s=%s' % (self.lines[i].split('=', 1)[0].strip(), value)
            return
        # add to the end of the section, or a new section at the end of the file
        sec_start = None
        for j, line in enumerate(self.lines):
            if line.strip().lower() == '[%s]' % section.lower():
                sec_start = j
                break
        if sec_start is None:
            while self.lines and not self.lines[-1].strip():
                self.lines.pop()
            self.lines += ['[%s]' % section, '%s=%s' % (key, value)]
            return
        end = sec_start + 1
        while end < len(self.lines) and not self.lines[end].strip().startswith('['):
            end += 1
        while end > sec_start + 1 and not self.lines[end - 1].strip():
            end -= 1
        self.lines.insert(end, '%s=%s' % (key, value))

    def text(self):
        return self.newline.join(self.lines) + self.newline

    def save(self, path=None):
        path = path or self.path
        tmp = path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(self.text().encode('latin-1'))
        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp, path)


def display_modes():
    """[(width, height, refresh)] the main monitor supports, largest first. Windows only; else a common list."""
    modes = set()
    if sys.platform.startswith('win'):
        try:
            import ctypes
            from ctypes import wintypes

            class DEVMODE(ctypes.Structure):
                _fields_ = [('dmDeviceName', wintypes.WCHAR * 32), ('dmSpecVersion', wintypes.WORD),
                            ('dmDriverVersion', wintypes.WORD), ('dmSize', wintypes.WORD),
                            ('dmDriverExtra', wintypes.WORD), ('dmFields', wintypes.DWORD),
                            ('dmPositionX', ctypes.c_long), ('dmPositionY', ctypes.c_long),
                            ('dmDisplayOrientation', wintypes.DWORD), ('dmDisplayFixedOutput', wintypes.DWORD),
                            ('dmColor', ctypes.c_short), ('dmDuplex', ctypes.c_short),
                            ('dmYResolution', ctypes.c_short), ('dmTTOption', ctypes.c_short),
                            ('dmCollate', ctypes.c_short), ('dmFormName', wintypes.WCHAR * 32),
                            ('dmLogPixels', wintypes.WORD), ('dmBitsPerPel', wintypes.DWORD),
                            ('dmPelsWidth', wintypes.DWORD), ('dmPelsHeight', wintypes.DWORD),
                            ('dmDisplayFlags', wintypes.DWORD), ('dmDisplayFrequency', wintypes.DWORD),
                            ('dmICMMethod', wintypes.DWORD), ('dmICMIntent', wintypes.DWORD),
                            ('dmMediaType', wintypes.DWORD), ('dmDitherType', wintypes.DWORD),
                            ('dmReserved1', wintypes.DWORD), ('dmReserved2', wintypes.DWORD),
                            ('dmPanningWidth', wintypes.DWORD), ('dmPanningHeight', wintypes.DWORD)]
            dm = DEVMODE()
            dm.dmSize = ctypes.sizeof(DEVMODE)
            i = 0
            while ctypes.windll.user32.EnumDisplaySettingsW(None, i, ctypes.byref(dm)):
                if dm.dmBitsPerPel >= 32 and dm.dmPelsWidth >= 800:
                    modes.add((dm.dmPelsWidth, dm.dmPelsHeight, dm.dmDisplayFrequency))
                i += 1
        except Exception:
            modes = set()
    if not modes:
        for w, h in [(3840, 2160), (2560, 1440), (1920, 1200), (1920, 1080), (1680, 1050), (1600, 900),
                     (1440, 900), (1366, 768), (1280, 1024), (1280, 720), (1024, 768)]:
            for r in (60, 75, 120, 144):
                modes.add((w, h, r))
    return sorted(modes, reverse=True)


def game_running():
    if not sys.platform.startswith('win'):
        return False
    try:
        out = subprocess.check_output(['tasklist', '/FI', 'IMAGENAME eq BFBC2Game.exe'],
                                      creationflags=0x08000000)  # CREATE_NO_WINDOW
        return b'BFBC2Game.exe' in out
    except Exception:
        return False
