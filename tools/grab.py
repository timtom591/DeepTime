"""True captures of the real app: windows are on screen but almost fully transparent, and Windows itself is asked for
their pixels. grab(widget) -> PIL image; settle(app) lets them paint."""
import ctypes
import time

from PIL import Image

from deepwork import winapi


class _Header(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16),
                ("bits", ctypes.c_uint16), ("comp", ctypes.c_uint32), ("image", ctypes.c_uint32), ("x", ctypes.c_int32),
                ("y", ctypes.c_int32), ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]


def settle(app, seconds=0.35):
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        time.sleep(0.01)


def grab(widget, view=None):
    """What widget really looks like on this screen."""
    bmp, w, h = winapi._capture(widget, view)
    if not bmp:
        raise RuntimeError("could not capture the whole widget")
    u32, g32, handle = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.c_void_p
    u32.GetDC.restype, u32.GetDC.argtypes = handle, [handle]
    u32.ReleaseDC.argtypes = [handle, handle]
    g32.GetDIBits.argtypes = [handle, handle, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    head = _Header(40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    dc = u32.GetDC(None)
    g32.GetDIBits(dc, bmp, 0, h, buf, ctypes.byref(head), 0)
    u32.ReleaseDC(None, dc)
    g32.DeleteObject(bmp)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
