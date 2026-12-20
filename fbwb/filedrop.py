"""Drag and drop of files from Windows Explorer onto a Tk widget, with nothing but ctypes (works on Python 2.7
and 3; Tk itself has no file drop). Elsewhere it does nothing.

    keep = enable(widget, callback)    # callback(list of paths) is called on the Tk thread
Keep the returned object alive (store it on the app): it holds the window hook.
"""
import os
import sys

WM_DROPFILES = 0x0233


def enable(widget, callback):
    if not sys.platform.startswith('win'):
        return None
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        set_long = user32.SetWindowLongPtrW
    else:
        set_long = user32.SetWindowLongW
    set_long.restype = ctypes.c_void_p
    set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
    call_proc = user32.CallWindowProcW
    call_proc.restype = LRESULT
    call_proc.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    query = shell32.DragQueryFileW
    query.restype = wintypes.UINT
    query.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
    finish = shell32.DragFinish
    finish.argtypes = [ctypes.c_void_p]
    accept = shell32.DragAcceptFiles
    accept.argtypes = [wintypes.HWND, wintypes.BOOL]

    hwnd = widget.winfo_id()
    accept(hwnd, True)
    try:
        # let a normal Explorer window drop onto Workbench even when Workbench runs as administrator
        f = user32.ChangeWindowMessageFilterEx
        f.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.DWORD, ctypes.c_void_p]
        for msg in (WM_DROPFILES, 0x004A, 0x0049):
            f(hwnd, msg, 1, None)
    except Exception:
        pass
    old = [None]

    def proc(h, msg, wp, lp):
        if msg == WM_DROPFILES:
            paths = []
            try:
                hdrop = ctypes.c_void_p(wp)
                n = query(hdrop, 0xFFFFFFFF, None, 0)
                for i in range(n):
                    size = query(hdrop, i, None, 0) + 1
                    buf = ctypes.create_unicode_buffer(size)
                    query(hdrop, i, buf, size)
                    paths.append(buf.value)
                finish(hdrop)
            except Exception:
                pass
            if paths:
                widget.after(0, lambda p=paths: callback(p))   # leave the window procedure before doing work
            return 0
        return call_proc(old[0], h, msg, wp, lp)

    hook = WNDPROC(proc)
    old[0] = set_long(hwnd, -4, ctypes.cast(hook, ctypes.c_void_p))   # GWL_WNDPROC
    return (hook, old)
