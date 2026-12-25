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
# offset, bytes in the game, bytes instead: the color under the mouse, the color of the chosen server, search on every tab
CHANGES = ((0x289cf, 'ae0a594ea212ae0a5a4ea213ae0ab5024e', 'b5645917a212b5555917a213b523b50017'),
           (0x28aa7, 'ae0a594ea212ae0a5a4ea213ae0ab5024e', 'b5645917a212b5375917a213b505b50017'),
           (0x34a0c, '5967', '175a'))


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
    path = os.path.join(folder, 'Server_List_Fixes_v1.0.zip')
    z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED)
    try:
        z.writestr('ModInfo.ini', mods.modinfo_text(NAME, 'Magoo', '1.0', 'The multiplayer server list searches by itself when '
                                                    'you open it, and the chosen server is orange, the one under the mouse yellow.'))
        z.writestr(ARCHIVE[:-5] + ' FbRB/' + INSIDE, changed(data))
    finally:
        z.close()
    return path


def installed(manager):
    return any(m['name'] == NAME for m in manager.installed)
