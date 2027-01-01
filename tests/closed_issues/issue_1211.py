"""`nodus.services.api` is gone, and nothing else took up its habit (#1211).

It was a second HTTP app over the same runner, kept one `last_vm`, and answered
`/memory`, `/tool/call` and the rest from whatever program ran last, whoever had
sent it. `services/server.py` stopped doing that in 6.7.0.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "src"))  # noqa: E402

import nodus  # noqa: E402

_PKG = Path(nodus.__path__[0]).resolve()  # src/ in development, the wheel in installed mode


# closes: #1211
class OneHttpApp(unittest.TestCase):
    def test_the_module_is_gone(self):
        self.assertIsNone(importlib.util.find_spec("nodus.services.api"))

    def test_only_the_server_builds_an_http_app(self):
        """A second app is a second answer to whose VM a request runs on."""
        scanned = list(_PKG.rglob("*.py"))
        self.assertGreater(len(scanned), 100, "scanned nothing: the package was not found")
        apps = [p.relative_to(_PKG).as_posix() for p in scanned
                if "FastAPI(" in p.read_text(encoding="utf-8-sig")]
        self.assertEqual(apps, ["services/server.py"])


if __name__ == "__main__":
    unittest.main()
