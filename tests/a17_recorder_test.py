"""The voice recorder of LineageOS is installed when its project is in the tree."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RecorderTest(unittest.TestCase):
    def test_installed_only_when_the_project_is_synced(self):
        text = (ROOT / "config/common.mk").read_text()
        m = re.search(r"(?m)^\s+Recorder( \\)?$", text)
        self.assertIsNotNone(m)
        guard = text.rindex("ifneq ($(wildcard packages/apps/Recorder/app/Android.bp),)", 0, m.start())
        self.assertNotIn("\nendif", text[guard:m.start()])
        self.assertTrue(text[m.end():].lstrip().startswith("endif") or "endif" in text[m.end():m.end() + 12])


if __name__ == "__main__":
    unittest.main()
