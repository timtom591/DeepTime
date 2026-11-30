"""Windows-only bits. Nothing here observes what you do on your PC."""
import ctypes
import sys

IS_WIN = sys.platform == "win32"


def enable_dpi_awareness():
    """Crisp text on high-DPI screens. Must run before the first window is created."""
    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def flash_taskbar(root, count=6):
    """Flash the window's taskbar button (e.g. when a countdown ends)."""
    if not IS_WIN:
        return
    try:
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                        ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), int(root.wm_frame(), 16), 0x3 | 0xC, count, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        pass
