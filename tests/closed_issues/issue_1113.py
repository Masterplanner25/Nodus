"""An import or re-export of a name that is not exported names the asking file (#1113).

`import { hidden } from "./base"` and `export { hidden } from "./base"`, where
`base.nd` does not export `hidden`, raised an import error whose line and column
were the import statement's but whose path was `base.nd`: `base.nd:3:1` for a
`base.nd` two lines long. The error now points at the file that asked, where
the line and column are, and still names the module it asked.
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.runtime.embedding import NodusRuntime  # noqa: E402

BASE = "export fn shown() { return 1i }\nfn hidden() { return 2i }\n"


def _error(files: dict, entry: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        for name, text in files.items():
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(text)
        entry_path = os.path.join(tmp, entry)
        for run in (1, 2):  # the second run may take the bytecode cache
            result = NodusRuntime(timeout_ms=None).run_file(entry_path)
            assert not result["ok"], f"run {run} succeeded"
        err = result["error"]
        err["file"] = os.path.basename(err.get("path") or "")
        return err


# closes: #1113
class TheErrorNamesTheAskingFile(unittest.TestCase):
    def test_a_reexport(self):
        err = _error({
            "base.nd": BASE,
            "facade.nd": '\n\nexport { hidden } from "./base"\n',
            "main.nd": 'import "./facade" as f\nprint(1)\n',
        }, "main.nd")
        self.assertEqual((err["file"], err["line"], err["column"]), ("facade.nd", 3, 1))
        self.assertIn("Re-export failed", err["message"])
        self.assertIn("base.nd does not export hidden", err["message"])

    def test_a_named_import(self):
        err = _error({
            "base.nd": BASE,
            "main.nd": '\nimport { hidden } from "./base"\nprint(1)\n',
        }, "main.nd")
        self.assertEqual((err["file"], err["line"], err["column"]), ("main.nd", 2, 1))
        self.assertIn("base.nd does not export hidden", err["message"])


if __name__ == "__main__":
    unittest.main()
