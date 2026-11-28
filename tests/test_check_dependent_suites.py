"""The dependent-suite gate must say what to look at when it goes red (#528).

This gate stands between a build and PyPI. Its one instruction is "do not
publish", and until it named the failing test that instruction could neither be
acted on nor dismissed without leaving the tool and re-running the companion by
hand — the manual step the gate exists to replace.

The load-bearing assertion here is `test_a_recorded_flake_never_turns_red_green`.
Classifying a flake is a triage aid; letting one pass the gate would rebuild
"re-run until green" one level up.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # noqa: E402

from tools.check_dependent_suites import (  # noqa: E402
    FLAKES_MANIFEST,
    SuiteResult,
    classify,
    parse_failures,
)

# Verbatim from `pytest -q --tb=short -rfE`, captured on this platform.
PYTEST_FAILED = """\
.FF                                                                      [100%]
=========================== short test summary info ===========================
FAILED test_demo.py::test_bad - assert 1 == 2
FAILED test_demo.py::TestGroup::test_also_bad - ValueError: boom
2 failed, 1 passed in 0.09s
"""

PYTEST_COLLECTION_ERROR = """\
=========================== short test summary info ===========================
ERROR test_broken.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.93s
"""

PYTEST_FIXTURE_ERROR = """\
E                                                                        [100%]
=========================== short test summary info ===========================
ERROR test_fixerr.py::test_uses - RuntimeError: fixture blew up
1 error in 0.04s
"""

PYTEST_CLEAN = """\
...........                                                              [100%]
363 passed in 79.42s
"""


class ParseTests(unittest.TestCase):
    def test_failed_lines_yield_node_ids(self):
        self.assertEqual(
            parse_failures(PYTEST_FAILED),
            ["test_demo.py::test_bad", "test_demo.py::TestGroup::test_also_bad"],
        )

    def test_the_reason_suffix_is_stripped(self):
        for node in parse_failures(PYTEST_FAILED):
            self.assertNotIn(" - ", node)

    def test_collection_errors_are_reported_as_the_file(self):
        """No `::test` to name, and the file that would not import is the point."""
        self.assertEqual(parse_failures(PYTEST_COLLECTION_ERROR), ["test_broken.py"])

    def test_fixture_errors_are_reported(self):
        self.assertEqual(
            parse_failures(PYTEST_FIXTURE_ERROR), ["test_fixerr.py::test_uses"]
        )

    def test_a_clean_run_yields_nothing(self):
        self.assertEqual(parse_failures(PYTEST_CLEAN), [])

    def test_duplicates_are_collapsed(self):
        doubled = PYTEST_FAILED + "FAILED test_demo.py::test_bad - assert 1 == 2\n"
        self.assertEqual(len(parse_failures(doubled)), 2)

    def test_prose_mentioning_failed_is_not_parsed_as_a_node(self):
        noise = "some test FAILED earlier but was retried\n"
        self.assertEqual(parse_failures(noise), [])


class ClassifyTests(unittest.TestCase):
    PATTERNS = [{"match": "test_phase_m.py", "why": "port conflicts"}]

    def test_a_matching_node_is_known(self):
        known, new = classify(["tests/test_phase_m.py::test_x"], self.PATTERNS)
        self.assertEqual(known, ["tests/test_phase_m.py::test_x"])
        self.assertEqual(new, [])

    def test_an_unmatched_node_is_new(self):
        known, new = classify(["tests/test_other.py::test_y"], self.PATTERNS)
        self.assertEqual(known, [])
        self.assertEqual(new, ["tests/test_other.py::test_y"])

    def test_a_mixed_run_splits(self):
        known, new = classify(
            ["tests/test_phase_m.py::test_x", "tests/test_other.py::test_y"],
            self.PATTERNS,
        )
        self.assertEqual(len(known), 1)
        self.assertEqual(len(new), 1)

    def test_an_empty_match_pattern_matches_nothing(self):
        """A blank `match` would otherwise silence the entire suite."""
        known, new = classify(["anything::at_all"], [{"match": "", "why": "oops"}])
        self.assertEqual(known, [])
        self.assertEqual(new, ["anything::at_all"])

    def test_no_patterns_means_everything_is_new(self):
        known, new = classify(["a::b"], [])
        self.assertEqual(known, [])
        self.assertEqual(new, ["a::b"])


class ExitCodeTests(unittest.TestCase):
    """Exit status drives the release decision, so each path is pinned."""

    def _run(self, results: list[SuiteResult]) -> int:
        import tools.check_dependent_suites as mod

        original = mod.run_suite
        queue = list(results)
        mod.run_suite = lambda name, path, patterns, retry=False: queue.pop(0)

        # The registry and the unregistered-checkout sweep are the real
        # filesystem's business (#810); these tests are about exit codes, so
        # both are stubbed. Leaving the sweep live would make the verdict depend
        # on which companion directories happen to exist on the machine.
        original_checkouts = mod.checkouts
        original_sweep = mod.unregistered_nearby
        original_roots = mod.readable_roots
        mod.checkouts = lambda: {r.name: "." for r in results}
        mod.unregistered_nearby = lambda: []
        mod.readable_roots = lambda: (1, 1)
        try:
            import contextlib
            import io

            with contextlib.redirect_stdout(io.StringIO()):
                return mod.main([])
        finally:
            mod.run_suite = original
            mod.checkouts = original_checkouts
            mod.unregistered_nearby = original_sweep
            mod.readable_roots = original_roots

    def test_all_passing_exits_zero(self):
        self.assertEqual(self._run([SuiteResult("a", "PASS")]), 0)

    def test_a_new_failure_exits_one(self):
        red = SuiteResult("a", "FAIL", failures=["t::x"], new=["t::x"])
        self.assertEqual(self._run([red]), 1)

    def test_a_missing_checkout_exits_two(self):
        self.assertEqual(self._run([SuiteResult("a", "MISSING")]), 2)

    def test_a_timeout_exits_two(self):
        """An unrun suite is not a passing one."""
        self.assertEqual(self._run([SuiteResult("a", "TIMEOUT")]), 2)

    # closes: #528
    def test_a_recorded_flake_never_turns_red_green(self):
        """Classification changes the advice, never the verdict.

        Exit 3, not 0. A listed test passing the gate would rebuild
        're-run until green' one level up.
        """
        flaky = SuiteResult("a", "FAIL", failures=["t::x"], known=["t::x"])
        self.assertEqual(self._run([flaky]), 3)

    def test_a_new_failure_outranks_a_known_one(self):
        mixed = SuiteResult(
            "a", "FAIL", failures=["t::x", "t::y"], known=["t::x"], new=["t::y"]
        )
        self.assertEqual(self._run([mixed]), 1)

    def test_a_red_suite_naming_no_test_is_treated_as_new(self):
        """Non-zero exit with no FAILED line is a config or collection problem.

        Reporting it as 'no new failures' would be the dangerous direction.
        """
        opaque = SuiteResult("a", "FAIL", failures=[], summary="exited 4")
        self.assertEqual(self._run([opaque]), 1)

    def test_a_new_failure_outranks_a_missing_checkout(self):
        results = [
            SuiteResult("a", "FAIL", failures=["t::x"], new=["t::x"]),
            SuiteResult("b", "MISSING"),
        ]
        self.assertEqual(self._run(results), 1)


class ManifestTests(unittest.TestCase):
    def test_the_shipped_manifest_parses(self):
        payload = json.loads(Path(FLAKES_MANIFEST).read_text(encoding="utf-8"))
        self.assertIn("known_flaky", payload)

    def test_every_entry_names_a_known_companion(self):
        """A recorded flake for a companion no gate runs classifies nothing.

        Reads the registry (#810) rather than a list in the tool, which is now
        the only place the set of dependents is written down.
        """
        from tools.nodus_lang_dependents import checkouts

        dependents = checkouts()
        payload = json.loads(Path(FLAKES_MANIFEST).read_text(encoding="utf-8"))
        for name in payload["known_flaky"]:
            self.assertIn(name, dependents, f"{name} is not a tracked dependent")

    def test_every_entry_has_a_match_and_a_reason(self):
        """An entry with no stated reason is a way to lose a real break."""
        payload = json.loads(Path(FLAKES_MANIFEST).read_text(encoding="utf-8"))
        for name, entries in payload["known_flaky"].items():
            for entry in entries:
                self.assertTrue(entry.get("match"), f"{name}: entry with no match")
                self.assertTrue(entry.get("why"), f"{name}: {entry['match']} has no why")

    def test_a_missing_manifest_is_not_fatal(self):
        """The gate's job is running suites; a triage aid must not block that."""
        import tools.check_dependent_suites as mod

        original = mod.FLAKES_MANIFEST
        mod.FLAKES_MANIFEST = str(ROOT / "tools" / "does-not-exist.json")
        try:
            self.assertEqual(mod.load_known_flaky(), {})
        finally:
            mod.FLAKES_MANIFEST = original


class IsolatedRunStateTests(unittest.TestCase):
    """A suite runs against empty run state of its own, not its checkout's.

    At the 6.0.0 cut, nodus-mcp-server failed six tests because its checkout
    held 215 JSON run records, which the new default store refuses (#797). The
    gate read leftover state as a code break; it passed 78/78 with run state
    redirected.
    """

    def test_suite_env_points_run_state_at_the_given_root(self):
        import os

        from tools import check_dependent_suites as mod

        saved = {k: os.environ.get(k) for k in mod.STORE_OVERRIDE_ENVS}
        try:
            for name in mod.STORE_OVERRIDE_ENVS:
                os.environ[name] = "set-by-the-shell"
            env = mod.suite_env("ROOT")
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
        self.assertEqual(env[mod.RUN_STATE_ROOT_ENV], "ROOT")
        self.assertEqual(env["PYTHONPATH"], mod.SRC)
        for name in mod.STORE_OVERRIDE_ENVS:
            self.assertNotIn(name, env, f"{name} would override the isolated root")

    def test_the_names_are_the_packages_own(self):
        """Literals in the tool, so a rename in the package must fail here."""
        sys.path.insert(0, str(ROOT / "src"))
        from nodus.runtime.state_paths import RUN_STATE_ROOT_ENV, WORKFLOW_STORE_ROOT_ENV
        from nodus_lang_workflow.store import (
            WORKFLOW_STORE_BACKEND_ENV,
            WORKFLOW_STORE_PATH_ENV,
        )

        from tools import check_dependent_suites as mod

        self.assertEqual(mod.RUN_STATE_ROOT_ENV, RUN_STATE_ROOT_ENV)
        self.assertEqual(
            set(mod.STORE_OVERRIDE_ENVS),
            {WORKFLOW_STORE_ROOT_ENV, WORKFLOW_STORE_PATH_ENV, WORKFLOW_STORE_BACKEND_ENV},
        )

    def test_a_suite_sees_an_empty_root_of_its_own(self):
        """End to end through `run_suite`, against a throwaway companion whose
        checkout already holds run state, as nodus-mcp-server's did."""
        import tempfile

        from tools import check_dependent_suites as mod

        probe = (
            "import os\n"
            "def test_isolated():\n"
            "    root = os.environ['NODUS_RUN_STATE_ROOT']\n"
            "    assert os.path.isdir(root) and os.listdir(root) == [], root\n"
            "    assert os.path.abspath(root) != os.path.abspath('.nodus')\n"
            "    assert 'NODUS_WORKFLOW_STORE_ROOT' not in os.environ\n"
        )
        with tempfile.TemporaryDirectory() as checkout:
            runs = Path(checkout) / ".nodus" / "workflow_framework" / "runs"
            runs.mkdir(parents=True)
            (runs / "g_left_behind.json").write_text("{}", encoding="utf-8")
            (Path(checkout) / "test_probe.py").write_text(probe, encoding="utf-8")
            result = mod.run_suite("probe-companion", checkout, [])
        self.assertEqual(result.verdict, "PASS", result.summary)


if __name__ == "__main__":
    unittest.main()
