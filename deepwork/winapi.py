"""Windows-only bits, all optional: foreground-window probe and DPI awareness."""
import ctypes
import os
import sys

IS_WIN = sys.platform == "win32"
if IS_WIN:
    from ctypes import wintypes
    _u32, _k32 = ctypes.windll.user32, ctypes.windll.kernel32
    _u32.GetForegroundWindow.restype = wintypes.HWND
    _k32.OpenProcess.restype = wintypes.HANDLE


def foreground_window():
    """(exe name, window title) of the app currently in front."""
    if not IS_WIN:
        return None, None
    try:
        hwnd = _u32.GetForegroundWindow()
        n = _u32.GetWindowTextLengthW(hwnd)
        title = ctypes.create_unicode_buffer(n + 1)
        _u32.GetWindowTextW(hwnd, title, n + 1)
        pid = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = None
        h = _k32.OpenProcess(0x1000, False, pid.value)   # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
            if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                exe = os.path.basename(buf.value)
            _k32.CloseHandle(h)
        return exe, title.value[:300]
    except Exception:
        return None, None


def enable_dpi_awareness():
    """Crisp text on high-DPI screens. Must run before the first window is created."""
    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
