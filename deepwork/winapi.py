"""Windows-only bits. Nothing here observes what you do on your PC."""
import ctypes
import os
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
        # Tk is not thread-safe: the listener thread only counts presses; the Tk thread picks them up.
        self.pending, self.stopped = 0, False
        self._job = root.after(100, self._poll)
        if IS_WIN:
            import threading
            threading.Thread(target=self._run, daemon=True).start()
        else:
            self.ok = False

    def _poll(self):
        if self.stopped:
            return
        n, self.pending = self.pending, 0
        for _ in range(n):
            try:
                self.callback()
            except Exception:
                pass
        try:
            self._job = self.root.after(100, self._poll)
        except Exception:
            pass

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
                self.pending += 1
        u32.UnregisterHotKey(None, 1)

    def stop(self):
        self.stopped = True
        try:
            self.root.after_cancel(self._job)
        except Exception:
            pass
        if IS_WIN and self.tid:
            ctypes.windll.user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)   # WM_QUIT ends the loop


_u32 = None


def _user32():
    """A private user32 handle with proper 64-bit argument types (HWND_TOPMOST is -1 as a pointer)."""
    global _u32
    if _u32 is None:
        W = ctypes.wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.GetParent.argtypes, u.GetParent.restype = [W.HWND], W.HWND
        u.GetWindow.argtypes, u.GetWindow.restype = [W.HWND, W.UINT], W.HWND
        u.IsIconic.argtypes = u.IsWindowVisible.argtypes = [W.HWND]
        u.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
        u.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
        u.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
        u.SetWindowPos.restype = W.BOOL
        u.GetForegroundWindow.restype = W.HWND
        u.SetForegroundWindow.argtypes = [W.HWND]
        u.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
        u.GetWindowLongW.argtypes = [W.HWND, ctypes.c_int]
        _u32 = u
    return _u32


def pin_topmost(widget):
    """Keep a Tk window above every other window, including other always-on-top ones, and
    un-minimise it. Does nothing while nothing covers it, and never takes focus, so typing
    in another app is not interrupted."""
    try:
        u32 = _user32()
        h = u32.GetParent(widget.winfo_id()) or widget.winfo_id()
        if u32.IsIconic(h):
            u32.ShowWindow(h, 4)                          # SW_SHOWNOACTIVATE
        if not _covered(u32, h):
            return
        # HWND_TOPMOST with SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE: back to the top of the band, focus untouched
        u32.SetWindowPos(h, ctypes.wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception:
        pass


def _covered(u32, h):
    """True if a real window of another program lies above h and overlaps it
    (ignores invisible, minimised, see-through, cloaked and zero-size windows)."""
    W = ctypes.wintypes
    me = W.RECT()
    if not u32.GetWindowRect(h, ctypes.byref(me)):
        return False
    my_pid = W.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(my_pid))
    dwm = ctypes.windll.dwmapi
    above = u32.GetWindow(h, 3)                          # GW_HWNDPREV: the window just above
    while above:
        r, pid, cloaked = W.RECT(), W.DWORD(), ctypes.c_int(0)
        u32.GetWindowThreadProcessId(above, ctypes.byref(pid))
        ex = u32.GetWindowLongW(above, -20)               # GWL_EXSTYLE
        if (pid.value != my_pid.value and u32.IsWindowVisible(above) and not u32.IsIconic(above)
                and not ex & 0x20                          # WS_EX_TRANSPARENT (click-through overlays)
                and u32.GetWindowRect(above, ctypes.byref(r))
                and r.right - r.left > 40 and r.bottom - r.top > 40
                and r.left < me.right and r.right > me.left and r.top < me.bottom and r.bottom > me.top):
            dwm.DwmGetWindowAttribute(above, 14, ctypes.byref(cloaked), 4)   # DWMWA_CLOAKED
            if not cloaked.value:
                return True
        above = u32.GetWindow(above, 3)
    return False


def own_window_active(widget):
    """True if the foreground window is another window of this app (stats, settings...), i.e. you are
    using it, so a paused, always-on-top timer should not cover it."""
    try:
        u32 = _user32()
        fg = u32.GetForegroundWindow()
        if not fg:
            return False
        me = u32.GetParent(widget.winfo_id()) or widget.winfo_id()
        pid = ctypes.wintypes.DWORD()
        u32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        return pid.value == os.getpid() and fg != me
    except Exception:
        return False



def style_window(widget):
    """Windows 11: a dark title bar (instead of white) and rounded window corners. No effect elsewhere."""
    def apply():
        try:
            if not widget.winfo_exists():                 # closed before the frame was styled
                return
            u32 = _user32()
            hwnd = u32.GetParent(widget.winfo_id()) or widget.winfo_id()
            dwm = ctypes.windll.dwmapi
            for attr, value in ((20, 1), (33, 2)):        # DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_WINDOW_CORNER_PREFERENCE=round
                v = ctypes.c_int(value)
                dwm.DwmSetWindowAttribute(ctypes.wintypes.HWND(hwnd), attr, ctypes.byref(v), 4)
            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED: repaint the frame now
            u32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        except Exception:
            pass
    root = widget._root()                               # scheduled on the main window: survives this one closing
    for delay in (10, 300, 1500):                       # again once Windows has finished creating the frame
        try:
            root.__dict__.setdefault("_style_jobs", []).append(root.after(delay, apply))
        except Exception:
            pass



def enable_maximize(widget):
    """Bring back the maximise button on a fixed-size window (Tk greys it out); the app turns a
    maximise into full screen. The window still can't be dragged to another size."""
    if not IS_WIN:
        return
    try:
        u32 = _user32()
        hwnd = int(widget.wm_frame(), 16)
        style = u32.GetWindowLongW(hwnd, -16)                   # GWL_STYLE
        if not style & 0x00010000:                               # WS_MAXIMIZEBOX
            u32.SetWindowLongW(hwnd, -16, style | 0x00010000)
            u32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass



_instance_mutex = None


def already_running(title="Deep Work"):
    """True if another copy of the app is open; that copy's window is brought to the front."""
    global _instance_mutex
    if not IS_WIN:
        return False
    try:
        k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
        _instance_mutex = k32.CreateMutexW(None, False, "Local\\DeepWorkTimerSingleInstance")
        if k32.GetLastError() != 183:                          # ERROR_ALREADY_EXISTS
            return False
        hwnd = u32.FindWindowW(None, title)
        if hwnd:
            u32.ShowWindow(hwnd, 9)                            # SW_RESTORE
            u32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False



def _strips(widget, view):
    """Bring every row of widget into view in turn. Yields (first row, last row) visible each time; with no
    scrolling view, everything at once."""
    h = widget.winfo_height()
    if view is None:
        yield 0, h
        return
    start = view.yview()[0]
    total = max(1.0, float(str(view.cget("scrollregion")).split()[3]))
    offset = widget.winfo_rooty() - view.winfo_rooty() + view.canvasy(0)      # where widget starts in the page
    done = 0
    try:
        while done < h:
            view.yview_moveto((offset + done) / total)
            widget.update()
            gap = view.winfo_rooty() - widget.winfo_rooty()                  # rows scrolled off the top
            y0, y1 = max(0, gap), min(h, gap + view.winfo_height())
            if y1 <= done or y0 > done:                                      # can't get any further
                break
            yield y0, y1
            done = y1
    finally:
        view.yview_moveto(start)


def _capture(widget, view=None):
    """What widget shows, as (Windows bitmap, width, height): captured through Windows itself, so no image library
    is needed. view: the scrolling canvas it sits in, if it can be taller than the window."""
    import ctypes.wintypes as W
    u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
    H = ctypes.c_void_p
    for fn, args, res in ((u32.GetWindowDC, [H], H), (u32.ReleaseDC, [H, H], ctypes.c_int),
                          (u32.PrintWindow, [H, H, ctypes.c_uint], ctypes.c_bool),
                          (u32.GetWindowRect, [H, ctypes.POINTER(W.RECT)], ctypes.c_bool),
                          (g32.CreateCompatibleDC, [H], H), (g32.CreateCompatibleBitmap, [H, ctypes.c_int, ctypes.c_int], H),
                          (g32.SelectObject, [H, H], H), (g32.DeleteObject, [H], ctypes.c_bool), (g32.DeleteDC, [H], ctypes.c_bool),
                          (g32.BitBlt, [H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, H, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_uint], ctypes.c_bool)):
        fn.argtypes, fn.restype = args, res
    widget.update_idletasks()
    hwnd = int(widget.winfo_toplevel().wm_frame(), 16)
    rect = W.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = widget.winfo_width(), widget.winfo_height()
    hdc = u32.GetWindowDC(hwnd)
    mem, mem2 = g32.CreateCompatibleDC(hdc), g32.CreateCompatibleDC(hdc)
    full = g32.CreateCompatibleBitmap(hdc, rect.right - rect.left, rect.bottom - rect.top)
    crop = g32.CreateCompatibleBitmap(hdc, w, h)
    o1, o2 = g32.SelectObject(mem, full), g32.SelectObject(mem2, crop)
    rows = 0
    for y0, y1 in _strips(widget, view):
        u32.PrintWindow(hwnd, mem, 2)                                   # PW_RENDERFULLCONTENT
        g32.BitBlt(mem2, 0, y0, w, y1 - y0, mem, widget.winfo_rootx() - rect.left,
                   widget.winfo_rooty() - rect.top + y0, 0x00CC0020)    # SRCCOPY: just the widget's visible rows
        rows = y1
    g32.SelectObject(mem, o1)
    g32.SelectObject(mem2, o2)
    g32.DeleteObject(full)
    g32.DeleteDC(mem)
    g32.DeleteDC(mem2)
    u32.ReleaseDC(hwnd, hdc)
    if rows < h:                                                        # never hand over half a picture
        g32.DeleteObject(crop)
        return None, w, h
    return crop, w, h


def copy_widget_image(widget, view=None):
    """Copy what a widget shows to the clipboard as a picture (paste it into LinkedIn, WhatsApp, Notion...).
    True on success."""
    if not IS_WIN:
        return False
    H = ctypes.c_void_p
    try:
        u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
        bmp, _, _ = _capture(widget, view)
        if not bmp:
            return False
        u32.OpenClipboard.argtypes, u32.OpenClipboard.restype = [H], ctypes.c_bool
        u32.SetClipboardData.argtypes, u32.SetClipboardData.restype = [ctypes.c_uint, H], H
        ok = False
        if u32.OpenClipboard(int(widget.winfo_toplevel().wm_frame(), 16)):
            u32.EmptyClipboard()
            ok = bool(u32.SetClipboardData(2, bmp))                     # CF_BITMAP: the clipboard owns it now
            u32.CloseClipboard()
        if not ok:
            g32.DeleteObject(bmp)
        return ok
    except Exception:
        return False


def keep_awake(on):
    """Ask Windows to keep the screen on and the PC awake (on), or go back to normal (off)."""
    if not IS_WIN:
        return
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED = 0x80000000, 0x00000001, 0x00000002
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(
            ES_CONTINUOUS | (ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED if on else 0))
    except Exception:
        pass



def idle_seconds():
    """Seconds since the last keyboard or mouse input anywhere in Windows (what is typed is never read)."""
    if not IS_WIN:
        return 0.0
    import ctypes.wintypes as W

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    try:
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        return max(0.0, ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:
        return 0.0


def autostart(on=None):
    """Start with Windows, for this user only: on=True/False changes it. Returns whether it is on now."""
    if not IS_WIN:
        return False
    import sys
    import winreg
    path, name = r"Software\Microsoft\Windows\CurrentVersion\Run", "DeepTime"
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            if on:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, f'"{sys.executable}"')
            elif on is not None:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            try:
                winreg.QueryValueEx(key, name)
                return True
            except FileNotFoundError:
                return False
    except OSError:
        return False


def monitor_heights(win):
    """(whole, usable) height in pixels of the screen the window is on. Usable leaves out the taskbar and the title bar."""
    whole = win.winfo_screenheight()
    if not IS_WIN:
        return whole, whole - 80
    try:
        import ctypes.wintypes as W

        class Info(ctypes.Structure):
            _fields_ = [("size", W.DWORD), ("screen", W.RECT), ("work", W.RECT), ("flags", W.DWORD)]
        u32 = ctypes.windll.user32
        u32.MonitorFromWindow.restype, u32.MonitorFromWindow.argtypes = ctypes.c_void_p, [ctypes.c_void_p, W.DWORD]
        u32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(Info)]
        info = Info(ctypes.sizeof(Info))
        if not u32.GetMonitorInfoW(u32.MonitorFromWindow(win.winfo_id(), 2), ctypes.byref(info)):
            return whole, whole - 80
        bar = u32.GetSystemMetrics(4) + 2 * (u32.GetSystemMetrics(33) + u32.GetSystemMetrics(92))      # caption + frame
        return info.screen.bottom - info.screen.top, info.work.bottom - info.work.top - bar
    except Exception:
        return whole, whole - 80
