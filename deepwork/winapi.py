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


HOTKEYS = {"insert": 0x2D, "pause": 0x13, "scroll": 0x91, "f8": 0x77}


class GlobalHotkey:
    """A system-wide key (no modifiers) that calls callback on the Tk thread, whichever app is in
    front. .ok is None until registered, then True, or False if another program owns the key."""

    def __init__(self, root, vk, callback):
        self.root, self.vk, self.callback = root, vk, callback
        self.ok, self.tid = None, None
        if IS_WIN:
            import threading
            threading.Thread(target=self._run, daemon=True).start()
        else:
            self.ok = False

    def _run(self):
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        self.tid = ctypes.windll.kernel32.GetCurrentThreadId()
        self.ok = bool(u32.RegisterHotKey(None, 1, 0x4000, self.vk))      # MOD_NOREPEAT
        if not self.ok:
            return
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:                                     # WM_HOTKEY
                try:
                    self.root.after(0, self.callback)
                except Exception:
                    pass
        u32.UnregisterHotKey(None, 1)

    def stop(self):
        if IS_WIN and self.tid:
            ctypes.windll.user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)   # WM_QUIT ends the loop
