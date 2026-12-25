# -*- coding: utf-8 -*-
"""Server List Fix: the game's multiplayer server list searches by itself, and the chosen server stands out. The mod is made
from the user's own menu file (a few changed bytes), so no game file comes with Workbench."""
import hashlib
import os
import zipfile

from . import mods

NAME = 'Server List Fixes'
ARCHIVE = 'Package/menu/main/mainmenu-00.fbrb'
INSIDE = 'Menu/server_browser.swfmovie'
STORED = ('Menu/server_browser.res', INSIDE)
SHA256 = '8dd1ee7834490700'                                   # how the file of the last game version (R11) starts
VERSION = '1.3'
# (offset, bytes in the game, bytes instead)
CHANGES = (
    # the new layer comes above the white one
    (0x2e84, 'cc5200000c53',
     '0c530000cc52'),
    # the layer "selected_layer", which the list switches on and off but nobody had put there:
    (0x5338, '05000000280000000000803f',
     '080000001700000010e21641'),
    # made from a marker that this list never uses
    (0x534d, '00803f',
     'cc4c3e'),
    # orange
    (0x5359, 'ffff',
     '961e'),
    # opening: one frame later the same search as the Refresh button (doSearch), instead of a leftover test. updateList(0), which
    # 1.2 called, does not fill in the name filter: it is still `false` then, and the game looks for a favourite named "false"
    (0xa9b7, '9601000000244e0300af097649129d000018000000a20a269601000000284e0300a20959a20b404f9903000000a20c2659ae0db20e59ae0daf0fb20e',
     '59ae0db20e59ae0daf0fb20eae0da20a9bd8e6030000000000dce603000d0000003254769878563412ae0da20a754f59ae0daf0fb20b4fb500175917'),
    # double click: half a second instead of a quarter
    (0x1a5e3, '0f',
     '20'),
    # (its name)
    (0x28810, '706c617965725f6d61726b657200',
     '73656c65637465645f6c61796572'),
    # under the mouse: yellow
    (0x289cf, 'ae0a594ea212ae0a5a4ea213ae0ab5024e',
     'b6ff004aa212b6de004aa213b66e004a4a'),
    # chosen: orange
    (0x28aa7, 'ae0a594ea212ae0a5a4ea213ae0ab5024e',
     'b6ff004aa212b696004aa213b61e004a4a'),
    # search on every tab
    (0x34a0c, '5967',
     '175a'),
    # (names for the search: onEnterFrame, doSearch)
    (0x34e3c, '0a0000000b00',
     '34050000e127'),
)


def changed(data):
    if hashlib.sha256(data).hexdigest()[:16] != SHA256:
        raise mods.ModError('The server list in this game is not the one Workbench knows, so it was left alone.')
    out = bytearray(data)
    for at, old, new in CHANGES:
        old, new = bytes(bytearray.fromhex(old)), bytes(bytearray.fromhex(new))
        if bytes(out[at:at + len(old)]) != old:
            raise mods.ModError('The server list in this game is not the one Workbench knows, so it was left alone.')
        out[at:at + len(old)] = new
    return bytes(out)


def make(manager, folder):
    """Writes the mod package into folder and returns its path."""
    data = None
    for stored in STORED:
        try:
            data = manager._original_bytes(ARCHIVE, stored)
            break
        except Exception:
            continue
    if data is None:
        raise mods.ModError('The menu file with the server list was not found in this game.')
    path = os.path.join(folder, 'Server_List_Fixes_v%s.zip' % VERSION)
    z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED)
    try:
        z.writestr('ModInfo.ini', mods.modinfo_text(NAME, 'Magoo', VERSION, 'The multiplayer server list searches by itself when '
                                                    'you open it, the chosen server is orange, the one under the mouse yellow, and a double click may take half a second.'))
        z.writestr(ARCHIVE[:-5] + ' FbRB/' + INSIDE, changed(data))
    finally:
        z.close()
    return path


def installed(manager):
    return any(m['name'] == NAME for m in manager.installed)


def outdated(manager):
    """An older version of the mod is installed."""
    have = [str(m.get('version', '')) for m in manager.installed if m['name'] == NAME]
    return bool(have) and VERSION not in have
