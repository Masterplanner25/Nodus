"""`check_publish_drift` does not report line endings as drift.

At the 6.3.0 cut it reported nodus-sdk (7 files) and nodus-workflow-ai as
drifting from what they had published that day. Every file was identical once
`\\r` was removed: the sdists were built on Windows with CRLF, the checkouts had
LF. The sweep's question is whether users can `import` code the checkout has and
PyPI lacks, and a line ending is not that. Both sides now hash through
`_digest`, which normalises CRLF to LF.

`_compare` is driven end to end against an in-memory sdist, with PyPI's JSON and
the download stubbed, so the test needs no network.
"""

import hashlib
import inspect
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_REPO = Path(__file__).parents[1]
sys.path.insert(0, str(_REPO))  # noqa: E402

from tools import check_publish_drift as drift  # noqa: E402

LF = b"def f():\n    return 1\n"
CRLF = LF.replace(b"\n", b"\r\n")


def _sdist(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel, data in files.items():
            info = tarfile.TarInfo(f"pkg-1.0/{rel}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _compare_against(published: dict[str, bytes], local: dict[str, bytes]):
    meta = {
        "info": {"version": "1.0", "requires_dist": []},
        "releases": {"1.0": [{"packagetype": "sdist", "url": "https://example.invalid/pkg.tgz"}]},
    }
    blob = _sdist(published)
    with tempfile.TemporaryDirectory() as root:
        for rel, data in local.items():
            path = Path(root, rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        with mock.patch.object(drift, "_fetch_json", return_value=meta), \
                mock.patch.object(drift.urllib.request, "urlopen",
                                  side_effect=lambda *a, **k: _Response(blob)):
            return drift._compare("pkg", root, "pkg")


class LineEndingsAreNotDrift(unittest.TestCase):

    def test_a_crlf_sdist_matches_an_lf_checkout(self):
        verdict, notes = _compare_against({"pkg/m.py": CRLF}, {"pkg/m.py": LF})
        self.assertEqual(verdict, "ok", notes)

    def test_an_lf_sdist_matches_a_crlf_checkout(self):
        verdict, notes = _compare_against({"pkg/m.py": LF}, {"pkg/m.py": CRLF})
        self.assertEqual(verdict, "ok", notes)

    def test_a_real_change_is_still_drift(self):
        changed = LF.replace(b"return 1", b"return 2")
        verdict, notes = _compare_against({"pkg/m.py": CRLF}, {"pkg/m.py": changed})
        self.assertEqual(verdict, "DRIFT")
        self.assertIn("differs:           pkg/m.py", notes)

    def test_a_lone_carriage_return_is_content(self):
        # Only the CRLF pair is a line ending; a bare `\r` inside a line is a byte
        # of the file and still counts.
        self.assertNotEqual(drift._digest(b"a\rb\n"), drift._digest(b"ab\n"))


class OneDigestForBothSides(unittest.TestCase):

    def test_every_hash_in_the_tool_goes_through_digest(self):
        # The fix is one function both sides call. A fourth hashing site written
        # with `hashlib.sha256` directly would bring raw bytes back.
        source = inspect.getsource(drift)
        body = source.replace(inspect.getsource(drift._digest), "")
        self.assertNotIn("hashlib.sha256(", body)
        self.assertEqual(len(re.findall(r"\b_digest\(", body)), 3)

    def test_the_local_side_normalises_too(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "pkg").mkdir()
            Path(root, "pkg", "m.py").write_bytes(CRLF)
            digests = drift._local_files(root, "pkg")
        self.assertEqual(digests, {"pkg/m.py": hashlib.sha256(LF).hexdigest()})


if __name__ == "__main__":
    unittest.main()
