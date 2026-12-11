"""Everything the timer and stats window show must stay the same unless a change is intended.
Runs tools/snapshot.py in its own process (it freezes the clock, which must not leak into other tests)."""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SnapshotTest(unittest.TestCase):
    def test_screens_unchanged(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "snapshot.py"), "check"], capture_output=True,
                           text=True, encoding="utf-8", timeout=180, cwd=ROOT)
        self.assertEqual(r.returncode, 0, "\n" + r.stdout + r.stderr +
                         "\nIf this change is intended: python tools/snapshot.py record")


if __name__ == "__main__":
    unittest.main()
