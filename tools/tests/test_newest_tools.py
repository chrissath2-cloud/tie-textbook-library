"""Stops the publishing when an old library package was uploaded over a newer one.

The ZIP of version 1.0 holds its own, weaker checks. Uploading it again would replace the newer checks with them.
This file is not in that ZIP, so it stays in the repository, and both versions of the checks run it.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
HELP = ("The files of an OLDER library package were uploaded over newer ones. Nothing was published. "
        "Upload everything inside the NEWEST package again, and delete the ZIP of version 1.0 from your computer.")


class NewestTools(unittest.TestCase):
    def test_no_older_package_was_uploaded(self):
        import library
        version = tuple(int(x) for x in getattr(library, "LIBRARY_VERSION", "1.0.0").split("."))
        self.assertGreaterEqual(version, (1, 0, 1), HELP)
        self.assertIn("def check_records", (ROOT / "tools/validate.py").read_text(encoding="utf-8"), HELP)
        self.assertIn("withdrawals.py guard", (ROOT / ".github/workflows/publish.yml").read_text(encoding="utf-8"), HELP)


if __name__ == "__main__":
    unittest.main()
