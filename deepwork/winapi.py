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
