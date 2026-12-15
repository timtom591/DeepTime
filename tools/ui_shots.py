import os
os.environ.setdefault("DEEPWORK_OFFSCREEN", "shots")   # must be on screen to be captured; no taskbar button
import sys, shutil, ctypes, ctypes.wintypes as W; sys.path.insert(0, r"C:\Users\gaksa\Deepwork")
from pathlib import Path
from PIL import Image
from deepwork.winapi import enable_dpi_awareness
from deepwork.app import App

def capture(widget, path):
    """Window contents via PrintWindow (works even when the display is asleep)."""
    widget.update()
    u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
    u32.GetParent.restype = W.HWND
    hwnd = u32.GetParent(widget.winfo_id()) or widget.winfo_id()
    r = W.RECT(); u32.GetWindowRect(W.HWND(hwnd), ctypes.byref(r)); w, h = r.right - r.left, r.bottom - r.top
    hdc = u32.GetWindowDC(W.HWND(hwnd)); mdc = g32.CreateCompatibleDC(hdc); bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    g32.SelectObject(mdc, bmp); u32.PrintWindow(W.HWND(hwnd), mdc, 2)
    class BIH(ctypes.Structure):
        _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD), ("biBitCount", W.WORD),
                    ("biCompression", W.DWORD), ("biSizeImage", W.DWORD), ("biXPelsPerMeter", W.LONG), ("biYPelsPerMeter", W.LONG),
                    ("biClrUsed", W.DWORD), ("biClrImportant", W.DWORD)]
    bi = BIH(); bi.biSize = ctypes.sizeof(BIH); bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = w, -h, 1, 32
    buf = ctypes.create_string_buffer(w * h * 4); g32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).save(path)
    g32.DeleteObject(bmp); g32.DeleteDC(mdc); u32.ReleaseDC(W.HWND(hwnd), hdc)

if __name__ == "__main__":
    D = Path(r"C:\Users\gaksa\AppData\Local\Temp\dw_ui"); shutil.rmtree(D, ignore_errors=True); D.mkdir()
    shutil.copy(r"C:\Users\gaksa\Deepwork\data\deepwork.db", D / "copy.db")
    enable_dpi_awareness(); app = App(db_path=D / "copy.db"); app.set_setting("hotkey", "off"); app.withdraw()
    spots = sys.argv[1].split(",") if len(sys.argv) > 1 else ["top", "today", "review", "calendar", "focus_time", "when", "badges"]
    app._open_stats(); sw = app.stats_win; sw.geometry(f"{int(900 * app.k)}x{int(640 * app.k)}+0+0")
    for _ in range(5): sw.update()
    for j, s in enumerate(spots):
        sw.c.yview_moveto(0) if s == "top" else sw._jump_to(s)
        for _ in range(3): sw.update()
        capture(sw, rf"C:\Users\gaksa\Desktop\ui_{j}.png")
    app._close(); print("captured", len(spots))
