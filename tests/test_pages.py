"""Every page opens inside its window, fits, and closes (runs off-screen in its own process)."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PagesTest(unittest.TestCase):
    def test_pages_open_inside_their_window(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "pages_check.py"), "--quick"], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        self.assertEqual(r.returncode, 0, "\n" + r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
