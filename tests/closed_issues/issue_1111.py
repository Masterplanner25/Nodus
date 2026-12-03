"""A named retry policy resolves to nodus-retry's policy of that name (#1111).

`retry.call(f, {"name": "..."})` and `@retry(name: "...")` called
`resolve_retry_policy(name.upper())`. That function is keyword-only and takes an
execution type, not a policy name, so every named policy failed with
`resolve_retry_policy() takes 0 positional arguments but 1 was given`.

A name now selects one of nodus-retry's named policies (`FLOW_NODE_DEFAULT`,
`NO_RETRY`, ...), read from the package, case-insensitively. An unknown name is
refused with the known ones listed, and a name given with other fields is
refused rather than the fields being ignored.

nodus-retry is an optional extra CI does not install, so the lookup is tested
against a stand-in policy module; the end-to-end class runs where it is
installed.
"""

import dataclasses
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from nodus.builtins import retry_module  # noqa: E402
from nodus.runtime.embedding import NodusRuntime  # noqa: E402


@dataclasses.dataclass(frozen=True)
class _Policy:
    max_attempts: int = 1
    backoff_ms: int = 0
    exponential_backoff: bool = False
    high_risk_immediate_fail: bool = False


_FAKE_MODULE = types.SimpleNamespace(
    FLOW_NODE_DEFAULT=_Policy(max_attempts=3, backoff_ms=200, exponential_backoff=True),
    NO_RETRY=_Policy(),
    _PRIVATE=_Policy(max_attempts=9),          # not upper-case public: not a name
    SOMETHING_ELSE="not a policy",              # not a RetryPolicy: not a name
)


def _patched():
    return mock.patch.multiple(
        retry_module,
        _RETRY_AVAILABLE=True,
        RetryPolicy=_Policy,
        _retry_policy_module=_FAKE_MODULE,
        create=True,
    )


# closes: #1111
class ANamedPolicyResolves(unittest.TestCase):
    def test_a_name_selects_that_policy_case_insensitively(self):
        with _patched():
            for name in ("flow_node_default", "FLOW_NODE_DEFAULT", "Flow_Node_Default"):
                with self.subTest(name):
                    self.assertIs(retry_module._policy_from_map({"name": name}),
                                  _FAKE_MODULE.FLOW_NODE_DEFAULT)
            self.assertIs(retry_module._policy_from_map({"name": "no_retry"}), _FAKE_MODULE.NO_RETRY)

    def test_only_public_policies_are_names(self):
        with _patched():
            self.assertEqual(sorted(retry_module._named_policies()), ["flow_node_default", "no_retry"])

    def test_an_unknown_name_lists_the_known_ones(self):
        with _patched():
            with self.assertRaises(ValueError) as raised:
                retry_module._policy_from_map({"name": "standard"})
        self.assertIn("unknown policy name 'standard'", str(raised.exception))
        self.assertIn("flow_node_default, no_retry", str(raised.exception))

    def test_a_non_string_name_is_refused(self):
        with _patched():
            with self.assertRaises(ValueError):
                retry_module._policy_from_map({"name": 3})

    def test_a_name_with_fields_is_refused(self):
        with _patched():
            with self.assertRaises(ValueError) as raised:
                retry_module._policy_from_map({"name": "no_retry", "max_attempts": 5})
        self.assertIn("got max_attempts", str(raised.exception))

    def test_fields_without_a_name_are_unchanged(self):
        with _patched():
            policy = retry_module._policy_from_map({"max_attempts": 4, "backoff_ms": 10})
        self.assertEqual((policy.max_attempts, policy.backoff_ms), (4, 10))


# closes: #1111
@unittest.skipUnless(retry_module._RETRY_AVAILABLE, "needs nodus-lang[retry]")
class EndToEndWithNodusRetry(unittest.TestCase):
    def _run(self, source: str) -> dict:
        return NodusRuntime(timeout_ms=None).run_source(source)

    def test_retry_call_and_the_annotation(self):
        result = self._run("""
import "std:retry" as retry
let n = {"c": 0i}
print(retry.call(fn() {
    n["c"] = n["c"] + 1i
    if (n["c"] < 3i) { throw "flaky" }
    return "ok after \\(n["c"])"
}, {"name": "flow_node_default"}))
@retry(name: "no_retry")
fn once() { return "annotated" }
print(once())
""")
        self.assertTrue(result["ok"], result.get("error"))
        self.assertEqual(result["stdout"].split("\n")[:2], ["ok after 3", "annotated"])

    def test_an_unknown_name_is_a_nodus_error(self):
        result = self._run('import "std:retry" as retry\nretry.call(fn() { return 1i }, {"name": "standard"})\n')
        self.assertFalse(result["ok"])
        self.assertIn("unknown policy name 'standard'", result["error"]["message"])
        self.assertNotIn("positional", result["error"]["message"])


if __name__ == "__main__":
    unittest.main()
