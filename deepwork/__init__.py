"""Deep Work tracker: minimal timer, rich data, Anki-style stats."""


import os as _os

if _os.environ.get("DEEPWORK_OFFSCREEN"):
    # Test mode (set by the tools in tools/): every window opens far off-screen with no taskbar button,
    # so automated checks never pop up over your work or take focus. Your normal app is unaffected.
    import re as _re
    import tkinter as _tk

    _OFF = "+-20000+-20000"
    _orig_geometry = _tk.Wm.wm_geometry

    def _offscreen_geometry(self, newGeometry=None):
        if newGeometry:
            newGeometry = _re.sub(r"[+-]-?\d+[+-]-?\d+$", "", newGeometry) + _OFF
        return _orig_geometry(self, newGeometry)

    _SHOTS = _os.environ.get("DEEPWORK_OFFSCREEN") == "shots"   # screenshots must be drawn on screen

    def _hide(w):
        try:
            w.attributes("-toolwindow", True)              # no taskbar button
            if not _SHOTS:
                _orig_geometry(w, _OFF)
        except _tk.TclError:
            pass

    if not _SHOTS:
        _tk.Wm.wm_geometry = _tk.Wm.geometry = _offscreen_geometry
    for _cls in (_tk.Tk, _tk.Toplevel):
        def _wrap(orig):
            def __init__(self, *a, **kw):
                orig(self, *a, **kw)
                _hide(self)
            return __init__
        _cls.__init__ = _wrap(_cls.__init__)

