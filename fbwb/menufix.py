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
VERSION = '1.1'
# offset, bytes in the game, bytes instead. 1.0 had only the middle three, and the list neither searched when it was opened
# (only when another tab was clicked) nor showed the chosen server (the game colors a layer that is not there: 'selected_layer')
CHANGES = ((0xa9b7, '9601000000244e0300af097649129d000018000000a20a269601000000284e0300a20959a20b404f9903000000a20c2659ae0db20e59ae0daf0fb20e',
            '59ae0db20e59ae0daf0fb20e595aae0db20a' + '5917' * 21),                 # opening: search, instead of a leftover test
           (0x34e3c, '0a00', '9b21'),                                             # (its name: updateList)
           (0x3e888, '241e', '171c'),                                             # chosen: color the layer that is there
           (0x289cf, 'ae0a594ea212ae0a5a4ea213ae0ab5024e', 'b5645917a212b5555917a213b523b50017'),
           (0x28aa7, 'ae0a594ea212ae0a5a4ea213ae0ab5024e', 'b5645917a212b5375917a213b505b50017'),
           (0x34a0c, '5967', '175a'))                                             # and on every tab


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
                                                    'you open it, and the chosen server is orange, the one under the mouse yellow.'))
        z.writestr(ARCHIVE[:-5] + ' FbRB/' + INSIDE, changed(data))
    finally:
        z.close()
    return path


def installed(manager):
    return any(m['name'] == NAME for m in manager.installed)


def outdated(manager):
    """An older version of the mod is installed (1.0 did not work)."""
    have = [str(m.get('version', '')) for m in manager.installed if m['name'] == NAME]
    return bool(have) and VERSION not in have
