"""Gate 10b: probe what the release *claims*, not what its code does.

Run this **before tagging**. Every other gate reads the code; this one reads the
sentences shipped alongside it, and those are the artifacts nothing else covers.
At 5.1.0 it caught four documents describing a task-status vocabulary the release
did not have -- one of them `README.md`, which `readme = "README.md"` makes the
permanent PyPI page. Run after the tag, that correction is impossible.

Two kinds of check, deliberately:

* **behaviour** -- exercise each thing the release says it added, through the
  package that actually resolves. Answers "does the claim hold".
* **prose** -- read the repo's own artifacts and compare them against the
  runtime's vocabulary. Answers "does anything still describe the previous
  release". That is the half that has caught things.

Usage::

    python tests/eval/release_claims_probe.py [--repo PATH]

Exits non-zero if any probe fails. Prints the resolved package path and version
first, because validating the wrong tree is the failure mode Gate 10 has already
had once -- 5.0.3 passed with 32 green probes against a tree that was not the one
being shipped.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import contextlib
import re
import subprocess
import sys
from pathlib import Path

RESULTS: list[tuple[bool, str, str]] = []

#: Prose asserting that a fold policy is *unavailable* -- the claim this cycle
#: kept invalidating as `STATE_MERGE_POLICIES` grew from (any, once) to
#: (+ sum, append) to (+ union) across three PRs.
#:
#: Deliberately about unavailability, not refusal. An earlier version used a bare
#: "is refused" and flagged the *correct* sentence "under a fold policy, `+=`
#: contributes and `=` is refused" -- where what is refused is the assignment
#: form, not the policy. A probe that cries wolf on true prose gets switched off.
#: `_selfcheck()` holds it to both directions.
STALE_FOLD_CLAIM = (
    r"(fold(ing)?|merge:|`sum`|`append`|`union`)[^.\n]{0,80}"
    r"(not available|deliberately absent|is refused where|not yet available)"
    r"|union[^.\n]{0,60}(deliberately absent|not available)"
)

#: Sentences the pattern must catch, and sentences it must leave alone. Kept
#: beside the pattern so tightening it cannot quietly stop catching anything.
_STALE_EXAMPLES = [
    "Folding (`sum`, `append`, `union`) is **not available**. A fold needs a branch",
    'Writing `merge: "sum"` is refused where you write it rather than quietly behaving',
    "`union` is deliberately absent. It needs an element-equality story Nodus lacks",
]
_LIVE_EXAMPLES = [
    "**Under a fold policy, `+=` contributes and `=` is refused.**",
    "`counter += 1i` means *contribute one*, folded at the join.",
    "**Records are refused in a union contribution.** Records compare by identity,",
    '| `"union"` | concurrent writes concatenate, **dropping duplicates** |',
]


def probe(name: str):
    def wrap(fn):
        def run(*args, **kwargs):
            try:
                detail = fn(*args, **kwargs)
                RESULTS.append((True, name, detail or ""))
            except AssertionError as exc:
                RESULTS.append((False, name, str(exc)))
            except Exception as exc:  # a probe that errors is a failed probe
                RESULTS.append((False, name, f"{type(exc).__name__}: {exc}"))
        return run
    return wrap


def run_nd(source: str) -> dict:
    from nodus.runtime.embedding import NodusRuntime

    return NodusRuntime(timeout_ms=None, max_steps=None).run_source(
        source, filename="<probe>"
    )


def cli(argv: list[str]) -> tuple[int, str]:
    from nodus.cli.cli import main

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


# ---------------------------------------------------------------- behaviour


@probe("fold: sum combines concurrent contributions")
def probe_sum():
    result = run_nd(
        """
workflow race {
    state counter = 0i with { merge: "sum" }
    step a { sleep(20i); counter += 1i; return 1i }
    step b { sleep(20i); counter += 1i; return 2i }
    step j after a, b { return 0i }
}
fn main() { let r = run_workflow(race); print("C=\\(r["state"]["counter"])") }
"""
    )
    assert result.get("ok"), result.get("errors")
    out = result.get("stdout") or ""
    assert "C=2" in out, f"expected C=2, got {out.strip()!r}"
    return "the #485 reproduction now totals 2"


@probe("fold: append and union both land, union deduplicates")
def probe_append_union():
    result = run_nd(
        """
workflow g {
    state log = [] with { merge: "append" }
    state seen = [] with { merge: "union" }
    step a { sleep(10i); log += ["a"]; seen += ["x", "y"]; return 1i }
    step b { sleep(10i); log += ["b"]; seen += ["y", "z"]; return 2i }
    step j after a, b { return 0i }
}
fn main() {
    let r = run_workflow(g)
    print("LOG=\\(len(r["state"]["log"])) SEEN=\\(len(r["state"]["seen"]))")
}
"""
    )
    assert result.get("ok"), result.get("errors")
    out = (result.get("stdout") or "").strip()
    assert "LOG=2 SEEN=3" in out, out
    return "append keeps both, union drops the shared element"


@probe("fold: `=` on a folded cell is refused at compile time")
def probe_assign_refused():
    result = run_nd(
        """
workflow bad {
    state counter = 0i with { merge: "sum" }
    step a { counter = 5i; return 1i }
}
fn main() { run_workflow(bad) }
"""
    )
    assert not result.get("ok"), "a plain assignment to a folded cell was accepted"
    message = (result.get("errors") or [{}])[0].get("message", "")
    assert "+=" in message, message
    assert result.get("stage") != "execute" or "final value" in message, message
    return "refused before the program runs"


@probe("fold: union deduplicates records by value (#545, 6.0.0)")
def probe_union_record():
    result = run_nd(
        """
workflow tags {
    state seen = [] with { merge: "union", durable: false }
    step a { sleep(10i); seen += [record {id: 1i}]; return 1i }
    step b { sleep(10i); seen += [record {id: 1i}, record {id: 2i}]; return 2i }
    step j after a, b { return 0i }
}
fn main() { let r = run_workflow(tags); print("F=\\(len(r["failed"])) N=\\(len(r["state"]["seen"]))") }
"""
    )
    stdout = result.get("stdout") or ""
    assert "F=0 N=2" in stdout, (stdout + (result.get("stderr") or ""))[:300]
    assert "compare by identity" not in (result.get("stderr") or "")
    return "two equal records dedupe to one"


@probe("equality: two records with equal fields are == (#545, 6.0.0)")
def probe_record_equality():
    result = run_nd(
        'fn main() { print(record {x: 1i} == record {x: 1i}); '
        'print({"r": record {x: 1i}} == {"r": record {x: 2i}}) }'
    )
    assert result.get("stdout") == "true\nfalse\n", result
    assert "#545" not in (result.get("stderr") or ""), "the 5.x warning still prints"
    return "structural, and silent"


@probe("conflicts: silent when nothing was lost, loud when something was")
def probe_conflict_precision():
    agree = run_nd(
        """
workflow w {
    state x = 0i
    step a { sleep(10i); x = 5i; return 1i }
    step b { sleep(10i); x = 5i; return 2i }
    step j after a, b { return 0i }
}
fn main() { run_workflow(w) }
"""
    )
    assert "both wrote state" not in (agree.get("stderr") or ""), (
        "agreeing constant writes warned; that noise is what #544 removed"
    )
    lost = run_nd(
        """
workflow w {
    state x = 0i
    step a { let s = x; sleep(20i); x = s + 1i; return 1i }
    step b { let s = x; sleep(20i); x = s + 1i; return 2i }
    step j after a, b { return 0i }
}
fn main() { run_workflow(w) }
"""
    )
    # Warned through 5.x; refused since 6.0.0 (#547).
    assert agree.get("ok"), agree.get("error")
    error = lost.get("error") or {}
    message = error.get("message", "") if isinstance(error, dict) else ""
    assert not lost.get("ok"), "a lost update was reported as success"
    assert error.get("kind") == "workflow_error", error
    assert "read it before writing" in message, message[:200]
    return "read-modify-write refused and named; agreement silent"


@probe("cli: graph show renders mermaid and dot")
def probe_graph_show(repo: Path):
    import tempfile

    src = """
workflow build {
    step fetch { return "d" }
    step compile after fetch { return "o" }
    step lint after fetch { return "c" }
    step package after compile, lint { return "a" }
}
let p = plan_workflow(build)
"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "g.nd"
        path.write_text(src, encoding="utf-8")
        code, mermaid = cli(["nodus", "graph", "show", str(path)])
        assert code == 0, f"graph show exited {code}"
        assert "flowchart TD" in mermaid, mermaid[:120]
        code, dot = cli(["nodus", "graph", "show", str(path), "--format", "dot"])
        assert code == 0
        assert dot.lstrip().startswith("digraph"), dot[:120]
        assert "rank=same" in dot, "parallel levels are not pinned"
    return "both formats, with levels ranked"


@probe("cli: doctor reports the resolved package and parses as JSON")
def probe_doctor():
    code, out = cli(["nodus", "doctor", "--json"])
    payload = json.loads(out)
    assert "checks" in payload and payload["checks"], out[:200]
    names = {c["name"] for c in payload["checks"]}
    assert {"nodus package", "version sync"} <= names, names
    assert code in (0, 1)
    return f"{len(payload['checks'])} checks, ok={payload['ok']}"


@probe("cli: completion emits all four shells with LF endings")
def probe_completion():
    from nodus.cli.completion import SHELLS, generate

    for shell in SHELLS:
        script = generate(shell)
        assert script.strip(), f"{shell} generated nothing"
        assert "\r\n" not in script, f"{shell} carries CRLF"
        assert "doctor" in script, f"{shell} omits a shipped command"
    return f"{len(SHELLS)} shells"


@probe("#532: publish parses the --project-root it documents")
def probe_publish_flag():
    from nodus.cli.cli import _parse_flags
    from nodus.cli.commands import flags_for

    with_values, no_values = flags_for("publish")
    positional, flags = _parse_flags(["--project-root", "/tmp/p"], with_values, no_values)
    assert positional == [], f"the flag was swallowed as a positional: {positional}"
    assert flags.get("--project-root") == "/tmp/p"
    return "no longer publishes the CWD"


@probe("#533: graph and workflow --help print their real help")
def probe_group_help():
    for name in ("graph", "workflow"):
        code, out = cli(["nodus", name, "--help"])
        assert code == 0
        assert "No detailed option help" not in out, f"{name} still prints the stub"
        assert "Subcommands:" in out, f"{name} help lists no subcommands"
    return "both reach the table"


@probe("#522: a default run retains no VM bookkeeping events")
def probe_event_retention():
    from nodus.runtime.embedding import NodusRuntime
    from nodus.runtime.runtime_events import VM_BOOKKEEPING_EVENTS

    runtime = NodusRuntime(timeout_ms=None, max_steps=None)
    runtime.run_source(
        'fn f(a) { return a }\nlet t = 0i\nfor i in range(0i, 30i) { t = t + f(i) }\nprint("\\(t)")\n',
        filename="<probe>",
    )
    vm = runtime.active_vm()
    kept = {e.type for e in vm.event_bus.events()} & VM_BOOKKEEPING_EVENTS
    assert kept == set(), f"still retaining {kept}"
    assert vm.function_calls > 0, "the aggregate counter went dark with the events"
    return f"0 retained, {vm.function_calls} calls still counted"


# --------------------------------------------------------------------- prose


@probe("prose: no artifact still says the fold policies are unavailable")
def probe_no_stale_fold_claim(repo: Path):
    """The 5.1.0 lesson, applied to this release's moving vocabulary.

    `STATE_MERGE_POLICIES` changed three times across this cycle -- (any, once),
    then + sum/append, then + union -- and prose written at each step described
    the set as it stood. Anything still saying a fold is refused is now false.
    """
    stale = re.compile(STALE_FOLD_CLAIM, re.IGNORECASE)
    hits = []
    for path in [
        repo / "README.md",
        repo / "llms.txt",
        repo / "llms-full.txt",
        *sorted((repo / "docs" / "guide").glob("*.md")),
        *sorted((repo / "docs" / "runtime").glob("*.md")),
    ]:
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if stale.search(line):
                hits.append(f"{path.relative_to(repo).as_posix()}:{number}")
    assert not hits, f"stale fold claims: {hits}"
    return "checked README, llms*.txt, guide, runtime docs"


@probe("prose: the documented policy vocabulary matches the runtime's")
def probe_policy_vocabulary(repo: Path):
    from nodus.orchestration.workflow_state import STATE_MERGE_POLICIES

    guide = (repo / "docs" / "guide" / "workflows-and-tasks.md").read_text(
        encoding="utf-8"
    )
    for policy in STATE_MERGE_POLICIES:
        assert f'"{policy}"' in guide, f"the guide never mentions merge: {policy!r}"
    return f"all {len(STATE_MERGE_POLICIES)} policies documented"


@probe("selfcheck: the stale-claim pattern is falsifiable both ways")
def probe_pattern_selfcheck():
    """A prose probe that cannot fail is worse than no prose probe.

    Checks the pattern against sentences it must catch *and* sentences it must
    not, because tightening it after a false positive is exactly when it
    silently stops catching anything.
    """
    stale = re.compile(STALE_FOLD_CLAIM, re.IGNORECASE)
    missed = [s for s in _STALE_EXAMPLES if not stale.search(s)]
    assert not missed, f"pattern no longer catches: {missed}"
    wrong = [s for s in _LIVE_EXAMPLES if stale.search(s)]
    assert not wrong, f"pattern flags correct prose: {wrong}"
    return f"{len(_STALE_EXAMPLES)} caught, {len(_LIVE_EXAMPLES)} left alone"


@probe("prose: every new command appears in the global help")
def probe_new_commands_listed():
    _code, help_text = cli(["nodus", "--help"])
    for command in ("doctor", "completion", "graph"):
        assert command in help_text, f"{command} missing from nodus --help"
    return "doctor, completion, graph listed"


# -------------------------------------------------------- 5.3.0: declarations
# Every surface below accepted something that read as a decision and enforced
# none of it. Each probe exercises the claim the release makes about one.


@probe("5.3.0: a deny-everything policy reaches tool/syscall/agent/memory")
def probe_policy_sees_authority():
    from nodus.runtime.capability import (
        AGENT_CALL, ALL_CAPABILITIES, MEMORY_READ, MEMORY_WRITE, SYSCALL,
        TOOL_INVOKE, CapabilityDecision, CapabilityPolicy, DenyList,
    )
    from nodus.runtime.embedding import NodusRuntime

    for name in (TOOL_INVOKE, SYSCALL, AGENT_CALL, MEMORY_READ, MEMORY_WRITE):
        assert name in ALL_CAPABILITIES, f"{name} missing from ALL_CAPABILITIES"
        DenyList(name)  # raised `unknown capability` through 5.2.0

    seen: list[str] = []

    class DenyAll(CapabilityPolicy):
        def check(self, request):
            seen.append(request.capability)
            return CapabilityDecision.deny("probe")

    result = NodusRuntime(timeout_ms=None, capability_policy=DenyAll()).run_source(
        'fn main() { memory_put("k", "leaked") print("REACHED") }'
    )
    assert "REACHED" not in (result.get("stdout") or ""), "the write was not stopped"
    assert result["error"]["kind"] == "sandbox", result["error"]
    assert MEMORY_WRITE in seen, f"policy saw {seen}"
    return f"{len(ALL_CAPABILITIES)} capabilities; memory_put denied as {MEMORY_WRITE}"


@probe("5.3.0: every builtin is classified as bearing authority or not")
def probe_classification_total():
    from nodus.builtins.nodus_builtins import BUILTIN_NAMES
    from nodus.runtime.capability import BUILTIN_CAPABILITIES, NO_AUTHORITY_BUILTIN_NAMES

    unclassified = set(BUILTIN_NAMES) - set(BUILTIN_CAPABILITIES) - set(NO_AUTHORITY_BUILTIN_NAMES)
    assert not unclassified, f"unclassified: {sorted(unclassified)}"
    overlap = set(BUILTIN_CAPABILITIES) & set(NO_AUTHORITY_BUILTIN_NAMES)
    assert not overlap, f"classified both ways: {sorted(overlap)}"
    return f"{len(BUILTIN_NAMES)} builtins = {len(BUILTIN_CAPABILITIES)} governed + {len(NO_AUTHORITY_BUILTIN_NAMES)} not"


@probe("5.3.0: a syscall's declared capability is enforced")
def probe_syscall_capability():
    from nodus.runtime.capability import MEMORY_WRITE, CapabilityDecision, CapabilityPolicy
    from nodus.runtime.embedding import NodusRuntime
    from nodus.services.syscall_runtime import list_syscalls

    class DenyWrites(CapabilityPolicy):
        def check(self, request):
            if request.capability == MEMORY_WRITE:
                return CapabilityDecision.deny("probe")
            return None

    result = NodusRuntime(timeout_ms=None, capability_policy=DenyWrites()).run_source(
        'fn main() { let w = syscall("sys.v1.memory.put", {"key": "k", "value": "v"})'
        ' print("REACHED") }'
    )
    assert "REACHED" not in (result.get("stdout") or ""), "the syscall ran anyway"
    assert result["error"]["kind"] == "sandbox", result["error"]
    published = {spec["full_name"]: spec["capability"] for spec in list_syscalls()}
    assert published["sys.v1.memory.put"] == MEMORY_WRITE, published
    return "sys.v1.memory.put refused by a policy denying memory.write"


@probe("5.3.0: writable_paths splits read-only context from editable files")
def probe_writable_paths():
    import os
    import tempfile

    from nodus.runtime.embedding import NodusRuntime

    with tempfile.TemporaryDirectory() as raw:
        root = os.path.realpath(raw)
        os.makedirs(os.path.join(root, "ctx"))
        os.makedirs(os.path.join(root, "src"))
        with open(os.path.join(root, "ctx", "readme.txt"), "w") as handle:
            handle.write("hi")
        cwd = os.getcwd()
        os.chdir(root)
        try:
            result = NodusRuntime(
                timeout_ms=None,
                allowed_paths=[root],
                writable_paths=[os.path.join(root, "src")],
            ).run_source(
                'fn main() {\n'
                '    print("read=\\(len(read_file("ctx/readme.txt")))")\n'
                '    write_file("src/out.txt", "ok")\n'
                '    print("wrote-src")\n'
                '    write_file("ctx/out.txt", "no")\n'
                '    print("WROTE-CTX")\n'
                '}'
            )
        finally:
            os.chdir(cwd)
    out = result.get("stdout") or ""
    assert "read=2" in out, out
    assert "wrote-src" in out, out
    assert "WROTE-CTX" not in out, "wrote into read-only context"
    assert "readable but not writable" in result["error"]["message"], result["error"]
    return "readable context, editable subtree, refusal names the reason"


@probe("5.3.0: nodus.toml refuses what it does not read, and entry binds")
def probe_manifest():
    import os
    import tempfile

    from nodus.tooling.project import ManifestError, load_project, project_entry_path

    with tempfile.TemporaryDirectory() as root:
        manifest = os.path.join(root, "nodus.toml")
        with open(manifest, "w", newline="\n") as handle:
            handle.write('[project]\nname = "x"\nentry = "workflows/boot.nd"\n')
        try:
            load_project(root)
            raise AssertionError("[project] was accepted")
        except ManifestError as exc:
            assert "did you mean [package]?" in str(exc), str(exc)

        with open(manifest, "w", newline="\n") as handle:
            handle.write('[package]\nname = "x"\nentry = "workflows/boot.nd"\n')
        entry = project_entry_path(load_project(root))
        assert entry.endswith(os.path.join("workflows", "boot.nd")), entry
    return "[project] refused with the fix named; entry selects the file"


@probe("6.0.0: an unhonoured worker: declaration is refused (it warned from 5.3.0, #798)")
def probe_worker_warns():
    result = run_nd(
        'workflow w { step s with { worker: "hardened-sandbox" } { print("RAN") return 1i } }\n'
        "fn main() { let r = run_workflow(w) }"
    )
    error = result.get("error") or {}
    message = error.get("message", "") if isinstance(error, dict) else str(error)
    assert not result.get("ok"), "the step ran in-process, as 5.x did"
    assert error.get("kind") == "workflow_error", error
    assert "no worker dispatcher is registered" in message, repr(message)
    assert "worker_dispatcher=" in message, "the embedded remedy is not named"
    assert "RAN" not in (result.get("stdout") or ""), "the body ran before the refusal"
    return "refused before the step runs, naming the remedies"


@probe("5.3.0: a conditional edge is marked in the plan and drawn")
def probe_conditional_edges(repo: Path):
    from nodus.orchestration.graph_render import to_dot, to_mermaid
    from nodus.runtime.embedding import NodusRuntime

    runtime = NodusRuntime(timeout_ms=None)
    result = runtime.run_source(
        'workflow d {\n'
        '    step build { checkpoint "flaky" return "ok" }\n'
        '    step notify after build with { on: ["failed"] } { return "a" }\n'
        '    step verify after build when reached("flaky") { return "c" }\n'
        '    step done after build { return "f" }\n'
        '}\n'
        "let p = plan_workflow(d)\n"
    )
    assert result.get("ok"), result.get("errors")
    plan = runtime.active_vm().last_graph_plan
    assert plan["conditional_edges"] == [["build", "verify"]], plan["conditional_edges"]
    assert plan["edge_conditions"] == {"build->notify": ["failed"]}, plan["edge_conditions"]
    mermaid, dot = to_mermaid(plan), to_dot(plan)
    assert "|failed|" in mermaid and "-.->" in mermaid, mermaid
    assert '[label="failed"]' in dot and "[style=dashed]" in dot, dot
    return "on: labels the edge, when dashes it, in both formats"


@probe("5.3.0: a step guard error names `when`, not goal `until`")
def probe_guard_error():
    result = run_nd(
        "workflow w { step a { return 1i } "
        "step b after a when (a < 5i) { return 2i } }\nfn main() { }"
    )
    assert not result.get("ok"), "the data predicate parsed"
    message = result["errors"][0]["message"]
    assert "step guard `when`" in message, message
    assert "goal `until`" not in message, message
    assert "checkpoint" in message, "the error names no way forward"
    return "names its own clause and points at the idiom that works"


@probe("5.3.0: prose does not still describe the pre-5.3.0 capability surface")
def probe_no_stale_capability_claim(repo: Path):
    """The half that has caught things: artifacts describing the old vocabulary.

    Two claims went stale this cycle -- that the capability set is five names,
    and that the embedder runbook's `allow_*` switches "default to permissive"
    (backwards since 5.0.0, and fixed in this release).
    """
    from nodus.runtime.capability import ALL_CAPABILITIES

    stale = re.compile(
        r"allow_\*[^.\n]{0,60}default to permissive"
        r"|`?allowed_paths`?[^.\n]{0,40}(single flat list|no read-vs-write)"
        r"|FS_READ[^.\n]{0,50}(never used|attached to nothing|declared and never)"
        r"|`?SyscallSpec\.capability`?[^.\n]{0,60}(enforced nowhere|never enforced)",
        re.IGNORECASE,
    )
    hits: list[str] = []
    for path in sorted(repo.glob("docs/**/*.md")) + sorted(repo.glob("*.md")) + [
        repo / "llms.txt", repo / "llms-full.txt"
    ]:
        if not path.is_file():
            continue
        if _is_a_record_of_what_was(path):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if stale.search(line):
                hits.append(f"{path.relative_to(repo)}:{number}: {line.strip()[:90]}")
    assert not hits, "prose describes the pre-5.3.0 surface:\n       " + "\n       ".join(hits)
    return f"no artifact still describes the {len(ALL_CAPABILITIES) - 5}-name-smaller vocabulary"


def _is_a_record_of_what_was(path: Path) -> bool:
    """Is this artifact a pinned record rather than a live description?

    Evals, design docs and the CHANGELOG describe what *was* -- that is their
    job, so a stale-sounding sentence in them is correct. Two more belong in
    that class and were found by this probe rather than reasoned about:

    * `EXTERNAL_AUDIT_LEDGER.md` records what an outside audit claimed **at a
      named commit** ("Audited at commit 3376702, v4.1.1"), with the issue
      number beside it. The claim was true then and the issue says what
      happened since.
    * `Session Handoff Summary.md` is untracked working scratch, not a shipped
      artifact -- it is not in git and never reaches a user.

    Exemptions weaken the probe, so each one is named and argued rather than
    globbed.
    """
    parts = path.parts
    if "evals" in parts or "design" in parts:
        return True
    return path.name in {
        "CHANGELOG.md",
        "EXTERNAL_AUDIT_LEDGER.md",
        "Session Handoff Summary.md",
    }


# ------------------------------------------------- 5.4.0: resume, inspect, say
#
# The release's three claims, probed as claims: a resume that tells the truth,
# an inspection that costs nothing, and three things that could not be said.


@probe("5.4.0: a tolerated failure completes the run and is reported separately")
def probe_allow_failure():
    result = run_nd(
        "workflow w {\n"
        '    step flaky with { allow_failure: true } { throw "boom" }\n'
        "    step solid { return 1i }\n"
        "}\n"
        "fn main() { let r = run_workflow(w); print(\"R=\\(r)\") }"
    )
    assert result.get("ok"), result.get("error")
    out = result["stdout"]
    assert '"failed": []' in out, out[:200]
    assert '"tolerated": ["flaky"]' in out, out[:200]
    assert '"flaky": "failed"' in out, "the status stopped telling the truth"
    return "run completes; status still `failed`; verdict says `tolerated`"


@probe("5.4.0: try/finally needs no catch, and the error still propagates")
def probe_try_finally():
    ok = run_nd(
        'fn main() { try { print("W") } finally { print("C") } }'
    )
    assert ok.get("ok"), ok.get("error")
    assert "W" in ok["stdout"] and "C" in ok["stdout"], ok["stdout"]
    raised = run_nd('fn main() { try { throw "boom" } finally { print("C") } }')
    assert not raised.get("ok"), "the rethrow was swallowed"
    assert "C" in raised["stdout"], "finally did not run on the throwing path"
    bare = run_nd("fn main() { try { print(1i) } }")
    assert not bare.get("ok"), "a try with neither clause was accepted"
    return "cleanup form runs, rethrows, and a bare `try` is still refused"


@probe("5.4.0: a bounded channel makes a fast producer wait")
def probe_channel_backpressure():
    result = run_nd(
        "fn main() {\n"
        "    let ch = channel(1i)\n"
        '    let p = coroutine(fn() { send(ch, "a"); print("sent a"); '
        'send(ch, "b"); print("sent b"); close(ch) })\n'
        '    let c = coroutine(fn() { let x = recv(ch); print("got \\(x)"); '
        'let y = recv(ch); print("got \\(y)") })\n'
        "    spawn(p)\n    spawn(c)\n    run_loop()\n"
        "}"
    )
    assert result.get("ok"), result.get("error")
    out = result["stdout"]
    assert out.index("got a") < out.index("sent b"), (
        "the second send did not wait for a free slot:\n" + out
    )
    deadlocked = run_nd(
        "fn main() {\n"
        "    let ch = channel(1i)\n"
        '    let p = coroutine(fn() { send(ch, "a"); send(ch, "b") })\n'
        "    spawn(p)\n    run_loop()\n"
        "}"
    )
    assert not deadlocked.get("ok"), "a parked sender with no receiver completed"
    assert "blocked on send()" in str(deadlocked), str(deadlocked)[:200]
    return "send blocks until recv frees a slot; a stuck sender is a named deadlock"


@probe("5.4.0: `nodus graph` plans without executing the file")
def probe_graph_does_not_execute(repo: Path):
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "probe.nd"
        probe_file = Path(td) / "executed.txt"
        script.write_text(
            'import "std:fs" as fs\n'
            f'fs.write("{probe_file.as_posix()}", "ran")\n'
            "workflow w { step a { return 1i } step b after a { return 2i } }\n"
            "let r = run_workflow(w)\n",
            encoding="utf-8",
        )
        # No `--allow-paths`: `nodus graph` has never declared it, so it was
        # swallowed as a positional and did nothing -- and since #791 an
        # undeclared flag is refused, which turned this probe red. It never
        # mattered here: the assertion is that the file is *not* executed, so
        # the write it would have permitted never happens.
        code, out = cli(["nodus", "graph", str(script)])
        assert code == 0, f"static plan failed: {out[:200]}"
        assert '"nodes": ["a", "b"]' in out, out[:200]
        assert not probe_file.exists(), "inspecting the file executed it"
        code, out = cli(["nodus", "graph", "show", str(script)])
        assert code == 0 and "flowchart TD" in out, out[:200]
        assert not probe_file.exists(), "graph show executed the file"
    return "plan and diagram produced; the file's side effect never happened"


@probe("5.4.0: a resume refuses a graph whose shape has drifted")
def probe_topology_validation():
    """Behaviour, not prose. An earlier cut of this probe asserted that
    "Dependency cycle" did not appear in the validator's *source* -- and failed,
    because the docstring explains the false diagnosis it exists to prevent.
    A probe that flags correct prose gets switched off; assert on the raise."""
    from nodus.orchestration.task_graph import TaskGraph, TaskNode, WorkflowRebuildError
    from nodus.orchestration.workflow_lowering import graph_topology
    from nodus.vm.vm import VM

    a = TaskNode(task_id="task_1", function=None, step_name="a")
    b = TaskNode(task_id="task_2", function=None, step_name="b", dependencies=[a])
    topology = graph_topology([a, b])
    assert topology == {"steps": ["a", "b"], "edges": [["a", "b"]]}, topology

    graph = TaskGraph([a, b], metadata={})
    vm = VM([], {}, code_locs=[])
    drifted = {"workflow_topology": {"steps": ["a"], "edges": []}}
    try:
        vm._validate_rebuilt_topology(graph, drifted, "w", "workflow", "g_probe")
    except WorkflowRebuildError as err:
        message = str(err)
        assert "planned against a different version" in message, message
        assert "steps added: b" in message, message
        assert "Dependency cycle" not in message, "the false diagnosis is back"
    else:
        raise AssertionError("a drifted topology was accepted")

    vm._validate_rebuilt_topology(graph, {"workflow_topology": topology}, "w", "workflow", "g_probe")
    return "matching shape passes; a drifted one names the real cause, not a cycle"


@probe("5.4.0: a checkpoint resume of a waiting run is refused when it would no-op")
def probe_waiting_resume_refused():
    from nodus_lang_workflow import runner as runner_module

    source = inspect_source(runner_module.WorkflowFrameworkRunner.resume_workflow)
    assert "waiting_run_checkpoint_resume" in source, "the refusal is gone"
    assert 'state.get("status") == "waiting"' in source, (
        "the refusal no longer consults the persisted state, so a stale "
        "administrative wait would be refused"
    )
    # #870: the refusal is scoped to the argument shape that really does
    # nothing. It used to cover `checkpoint + payload` too, on the stated
    # grounds that the rollback "discards the payload" -- which it does not: the
    # payload reaches the replayed step, it simply does not satisfy the wait.
    # This probe asserted that false sentence was PRESENT in the source, so the
    # premise was pinned in three places at once (changelog, error message,
    # here).
    assert "and resume_payload is None" in source, (
        "the refusal is not scoped to the no-payload case, so reject-and-revise "
        "is blocked again (#870)"
    )
    assert "discards the payload" not in source, (
        "the refusal still claims the rollback discards the payload; it reaches "
        "the replayed step (#870)"
    )
    return "refused only with no payload; checkpoint+payload replays (#870)"


@probe("5.15.0: rejecting a draft replays it with the feedback (#870)")
def probe_reject_and_revise():
    # The behavioural half. The probe above reads the source, and a source
    # assertion cannot tell you the capability works -- which is how the false
    # "discards the payload" premise survived: it was asserted as a *string*.
    source = (
        "workflow w {\n"
        '    step draft { checkpoint "before_draft"; '
        "let p = workflow_resume_payload(); return {\"fb\": str(p)} }\n"
        '    step gate after draft { return workflow_wait("approve", "k1", {}) }\n'
        '    step publish after gate { return {"published": true} }\n'
        "}\n"
        "fn main() {\n"
        "    let r = run_workflow(w)\n"
        "    let g = r[\"graph_id\"]\n"
        '    let back = resume_workflow(g, "before_draft", {"feedback": "redo"})\n'
        '    let st = back["status"]\n'
        '    let steps = back["steps"]\n'
        '    let d = steps["draft"]\n'
        '    print("STATUS=\\(st) DRAFT=\\(d)")\n'
        '    let done = resume_workflow(g, {"approved": true})\n'
        '    let ds = done["steps"]\n'
        '    let pub = ds["publish"]\n'
        '    print("PUB=\\(pub)")\n'
        "}"
    )
    out = run_nd(source)
    assert out.get("ok"), f"reject-and-revise failed: {out.get('error')}"
    text = out.get("stdout") or ""
    assert "STATUS=waiting" in text, f"the run did not park again: {text[:200]}"
    assert "redo" in text, (
        f"the replayed step did not see the feedback -- the exact claim #482 "
        f"was refused on: {text[:200]}"
    )
    assert "PUB=" in text and "published" in text, (
        f"the run could not be approved after a rejection: {text[:200]}"
    )
    return "replays with the feedback, parks again, then approves"


@probe("5.4.0: a persist failure names the cell, and durable:false protects it")
def probe_persist_naming():
    named = run_nd(
        "workflow nocp {\n"
        "    state ch = 0i\n"
        "    step a { ch = channel(); return 1i }\n"
        "}\n"
        "fn main() { let r = run_workflow(nocp) }"
    )
    assert not named.get("ok"), "a live handle persisted"
    text = str(named)
    assert "state cell 'ch'" in text, text[:300]
    assert "durable: false" in text, "the error names no remedy"
    live = run_nd(
        "workflow live {\n"
        "    state ch = 0i with { durable: false }\n"
        '    step a { ch = channel(); checkpoint "cp"; return 1i }\n'
        "}\n"
        'fn main() { let r = run_workflow(live); let f = r["failed"]; print("F=\\(f)") }'
    )
    assert live.get("ok"), f"durable:false did not protect the value: {live.get('error')}"
    assert "F=[]" in live["stdout"], live["stdout"]
    return "the cell is named; `durable: false` survives a mid-step checkpoint"


@probe("5.4.0: a goal whose every checkpoint is conditional is refused")
def probe_goal_waypoint():
    result = run_nd(
        "workflow tune {\n"
        "    state tries = 0\n"
        "    step look { tries = tries + 1; let s = workflow_state(); "
        'if (s["tries"] >= 3) { checkpoint "good_enough" } return s["tries"] }\n'
        "}\n"
        "goal reach over tune {\n"
        '    until reached("good_enough")\n'
        "    budget { max_iterations: 5, deadline_ms: 30000 }\n"
        "}\n"
        "fn main() { let r = run_goal(reach) }"
    )
    assert not result.get("ok"), "the non-iterating goal compiled"
    text = str(result)
    assert "cannot iterate" in text, text[:300]
    assert "runs on every pass" in text, "the error names no fix"
    return "refused at compile time, naming the waypoint remedy"


@probe("5.4.0: `nodus check` enters workflow step bodies")
def probe_check_enters_steps():
    from nodus.tooling.runner import check_source

    bad = check_source(
        "fn greet(name: string, times: int) -> string { return name }\n"
        'workflow w { step a { return greet(42i, "no") } }\n',
        filename="<probe>",
    )
    assert not bad["ok"], "a typed violation inside a step still passes check"
    assert "expected string but got int" in str(bad), str(bad)[:200]
    host = check_source(
        "workflow w { step a { return maybe_a_host_function(1i) } }\n",
        filename="<probe>",
    )
    assert host["ok"], (
        "unknown free names are now rejected -- that is #489's decision to make, "
        "and taking it here breaks every embedded program"
    )
    return "step bodies type-checked; unknown host-shaped calls still permitted"


#: Sentences that were TRUE before 5.4.0 and are false now.
#:
#: One constant, not one per caller. It was written out twice -- once in the
#: probe and once in the self-check that is supposed to hold the probe honest --
#: so the self-check validated a *copy*, and tightening either one would have
#: silently left the other unchanged. That is the shape this codebase catalogues,
#: sitting inside a detector for it.
#:
#: The `nodus graph` clause carries a negation guard. Without it the pattern
#: fired on **"`nodus graph` no longer executes the file it inspects"** -- a
#: correct historical row in CLAUDE.md's "what stopped working" table, added
#: 2026-08-29, after 5.7.1's Gate 10b had already run 72/72. The words between
#: the subject and the verb are invisible to a regex, exactly as `not` is
#: invisible to GitHub's closes-parser. A probe that cries wolf on true prose
#: gets switched off, so the guard is the fix rather than an exemption for the
#: one file -- that table gains a row every release.
STALE_5_4_CLAIM = re.compile(
    r"`?finally`?[^.\n]{0,40}requires[^.\n]{0,20}`?catch`?"
    r"|try/finally[^.\n]{0,40}(alone is a syntax error|is a syntax error)"
    r"|(channels?|send)[^.\n]{0,60}(no backpressure|raises? instead of block)"
    r"|`?waiting_senders`?[^.\n]{0,40}(dead code|never read)"
    r"|`?nodus graph`?(?![^.\n]{0,50}(no longer|does not|doesn't|never|stopped|instead of))"
    r"[^.\n]{0,50}(executes the file|runs the file)"
    r"|(analyzer|check)[^.\n]{0,60}never enters[^.\n]{0,30}step bodies"
    r"|`?STEP_OPTION_KEYS`?[^.\n]{0,40}(is seven|seven entries)"
    r"|does not check[^.\n]{0,60}undefined variable",
    re.IGNORECASE,
)


@probe("5.4.0: prose does not still describe the pre-5.4.0 surface")
def probe_no_stale_5_4_claims(repo: Path):
    """The half that has caught something every cycle.

    Each pattern is a sentence that was TRUE before this release and is false
    now. Evals, design docs and the CHANGELOG are exempt: recording what was is
    their job.
    """
    stale = STALE_5_4_CLAIM
    hits: list[str] = []
    for path in sorted(repo.glob("docs/**/*.md")) + sorted(repo.glob("*.md")) + [
        repo / "llms.txt", repo / "llms-full.txt"
    ]:
        if not path.is_file():
            continue
        if _is_a_record_of_what_was(path):
            continue
        for number, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), 1
        ):
            if stale.search(line):
                hits.append(f"{path.relative_to(repo)}:{number}: {line.strip()[:90]}")
    assert not hits, "prose describes the pre-5.4.0 surface:\n       " + "\n       ".join(hits)
    return "no artifact still states a restriction this release removed"


@probe("5.4.0: the stale-claim pattern still catches its own examples")
def probe_5_4_pattern_selfcheck():
    """A prose probe that cannot fail is worse than none (the lesson from the
    vacuous boundary test at 5.3.0). Hold the pattern to both directions."""
    must_catch = [
        "`finally` requires `catch` — `try/catch/finally` is the only form",
        "try/finally alone is a syntax error",
        "Channels have no backpressure: send on a full channel raises",
        "`waiting_senders` is dead code and never read",
        "`nodus graph` executes the file it is asked to inspect",
        "the analyzer never enters workflow step bodies at all",
        "Does not check undefined variable/function references",
    ]
    must_ignore = [
        "`try { } finally { }` works without a catch",
        "a bounded channel blocks the sender until a slot frees",
        "`nodus graph` plans without executing the file",
        # The rows that made the negation guard necessary. A regex cannot
        # see a negation: the true sentence and the stale one differ only by
        # two words it steps straight over.
        "| 5.4.0 | `nodus graph` no longer executes the file it inspects (#400) |",
        "`nodus graph` does not execute the file it is asked to inspect",
        "`nodus check` now enters workflow step bodies",
        "STEP_OPTION_KEYS gained an eighth entry, allow_failure",
    ]
    pattern = STALE_5_4_CLAIM
    missed = [s for s in must_catch if not pattern.search(s)]
    assert not missed, f"pattern stopped catching: {missed}"
    false_positives = [s for s in must_ignore if pattern.search(s)]
    assert not false_positives, f"pattern cries wolf on: {false_positives}"
    return f"{len(must_catch)} stale forms caught, {len(must_ignore)} true sentences ignored"


def inspect_source(obj) -> str:
    import inspect as _inspect

    return _inspect.getsource(obj)


# ---------------------------------------------------------------------------
# 5.5.0
# ---------------------------------------------------------------------------


@probe("5.5.0: a step body cannot be called directly")
def probe_step_entry_guard():
    result = run_nd(
        "workflow build {\n"
        '    step lint { return "linted" }\n'
        '    step test after lint { return "tested" }\n'
        "}\n"
        'fn main() { print(build["steps"][1]["fn"](nil)) }'
    )
    assert not result.get("ok"), "a step body was still callable out of order"
    message = str(result.get("error", {}).get("message", ""))
    assert "build.test" in message, message
    assert "cannot be called directly" in message, message
    routed = run_nd(
        "workflow build {\n"
        '    step lint { return "linted" }\n'
        '    step test after lint { return "tested" }\n'
        "}\n"
        'fn main() { let r = run_workflow(build); print("R=\\(r["steps"])") }'
    )
    assert routed.get("ok"), "the routed path broke: " + str(routed.get("error"))
    assert "linted" in routed["stdout"] and "tested" in routed["stdout"], routed["stdout"]
    return "direct call refused by name; the routed run still executes both steps"


@probe("5.5.0: the flow value's shape is unchanged")
def probe_flow_shape_intact():
    """The fix must break the bypass and nothing else -- `keys(build)` still reads."""
    result = run_nd(
        "workflow build { step a { return 1i } }\n"
        'fn main() { print("K=\\(keys(build))"); print("N=\\(len(build["steps"]))") }'
    )
    assert result.get("ok"), result.get("error")
    assert "__workflow__" in result["stdout"], result["stdout"]
    assert "N=1" in result["stdout"], result["stdout"]
    return "keys() and steps[] still read; only entry is refused"


@probe("5.5.0: NODUS_RUN_STATE_ROOT moves both halves of a run")
def probe_run_state_root():
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        work.mkdir()
        state = Path(tmp) / "state"
        (work / "wf.nd").write_text(
            "workflow demo { step a { return 1i } }\n"
            "let r = run_workflow(demo)\n"
            'print("ok=\\(r["failed"])")\n',
            encoding="utf-8",
        )
        env = {**os.environ, "NODUS_RUN_STATE_ROOT": str(state)}
        proc = subprocess.run(
            [sys.executable, "-m", "nodus", "run", "wf.nd"],
            cwd=str(work), capture_output=True, text=True, env=env, timeout=120,
        )
        assert proc.returncode == 0, proc.stderr[-400:]
        graphs = list((state / "graphs").glob("*.json")) if (state / "graphs").is_dir() else []
        # The record half is the default store: SQLite since 6.0.0 (#797).
        assert graphs, "the graph half did not follow the root"
        assert (state / "workflow_framework.sqlite3").is_file(), "the record half did not follow the root"
        assert not (work / ".nodus" / "graphs").exists(), "graphs stayed in the CWD"
    return "graph state and run record both land under the one variable"


@probe("5.5.0: the capability floor follows relocated state")
def probe_floor_follows_state():
    import tempfile

    from nodus.runtime.state_paths import RUN_STATE_ROOT_ENV, is_inside_run_state

    saved = os.environ.get(RUN_STATE_ROOT_ENV)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ[RUN_STATE_ROOT_ENV] = tmp
            inside, _root = is_inside_run_state(os.path.join(tmp, "graphs", "g.json"))
            assert inside, "a guest could write into relocated run state"
            outside, _ = is_inside_run_state(os.path.join(tmp, "..", "ordinary.txt"))
            assert not outside, "the floor is denying ordinary writes"
    finally:
        if saved is None:
            os.environ.pop(RUN_STATE_ROOT_ENV, None)
        else:
            os.environ[RUN_STATE_ROOT_ENV] = saved
    return "relocated state is covered; an ordinary path is not"


@probe("5.5.0: nodus docs points at this version, from the install")
def probe_nodus_docs():
    from nodus.cli.docs import bundled_llms_txt, report
    from nodus.support.version import __version__

    bundled = bundled_llms_txt()
    assert bundled is not None, "llms.txt is not bundled, so an install has no index"
    assert Path(bundled).is_file(), bundled
    data = report()
    assert data["version"] == __version__, data["version"]
    web = [e for e in data["entries"] if not e["local"]]
    assert web, "every entry claims to be local, which cannot be right"
    for entry in web:
        assert f"/blob/v{__version__}/" in entry["where"], entry["where"]
        assert "/blob/main/" not in entry["where"], (
            "a docs link points at main; an agent on an older release would read "
            "the wrong guide, which is how the shipped skill went stale"
        )
    return f"{len(data['entries'])} entries, links pinned to v{__version__}"


@probe("5.5.0: the editor and the runtime resolve an import identically")
def probe_one_resolver():
    import tempfile

    from nodus.runtime import module_loader as runtime_loader
    from nodus.tooling import loader as tooling_loader

    assert tooling_loader.resolve_import_path is runtime_loader.resolve_import_path, (
        "the import resolvers are two objects again"
    )
    with tempfile.TemporaryDirectory() as base:
        try:
            tooling_loader.resolve_import_path(
                "std:channel", base, {"project_root": base}, None, "t.nd"
            )
        except AssertionError:
            raise
        except Exception as exc:
            assert "built-in" in str(exc), (
                "the editor lost the specific built-ins-are-not-a-module message: "
                + str(exc)[:120]
            )
        else:
            raise AssertionError("std:channel resolved as a module")
    return "same object, and the specific std:channel message survives"


@probe("5.5.0: the LSP indexes step bodies")
def probe_lsp_indexes_steps():
    from nodus.frontend.lexer import tokenize
    from nodus.frontend.parser import Parser
    from nodus.lsp import server as lsp

    source = (
        "workflow build {\n"
        "    step lint { let inside_step = 42i return inside_step }\n"
        "}\n"
    )
    tokens = tokenize(source)
    parsed = Parser(tokens).parse()
    stmts = parsed if isinstance(parsed, list) else getattr(parsed, "stmts", parsed)
    indexer = lsp._DocumentIndexer(server=None, path="d.nd", uri="file:///d.nd",
                                   text=source, tokens=tokens, ast=stmts)
    indexer.build()
    names = {d.name for d in indexer.definitions}
    assert "inside_step" in names, sorted(names)
    return "a step-body local is indexed, so hover and go-to-definition work there"


@probe("5.5.0: diagnostics do not flag a destructured name as undefined")
def probe_no_false_undefined():
    import tempfile

    from nodus.tooling.diagnostics import WorkspaceDiagnosticEngine

    def undefined(src):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.nd")
            with io.open(path, "w", encoding="utf-8") as handle:
                handle.write(src)
            result = WorkspaceDiagnosticEngine(project_root=tmp).analyze(path, source=src)
            return [d.message for ds in (result.diagnostics_by_file or {}).values()
                    for d in ds if d.message.startswith("Undefined")]

    control = undefined("let a = undefined_name\nprint(a)\n")
    assert control, "the analyzer reports nothing at all, so the silence below is vacuous"
    assert [] == undefined("let [alpha, beta] = [1i, 2i]\nprint(alpha)\nprint(beta)\n"), (
        "a correctly destructured name is still reported as undefined"
    )
    assert undefined('print("v=\\(undefined_name)")\n'), (
        "a typo in a string interpolation is still accepted in silence"
    )
    return "no false positive on destructuring; interpolation typos now caught"


@probe("5.5.0: no artifact still describes 5.4.0 as current")
def probe_no_stale_5_4_current(repo: Path):
    """The half that has caught something every cycle it has run."""
    from nodus.support.version import __version__

    offenders = []
    for rel in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                "skills/nodus.skill", "skills/project-CLAUDE.md",
                "skills/project-AGENTS.md",
                "docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md"):
        path = repo / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            if "5.4.0" not in line:
                continue
            lowered = line.lower()
            if any(marker in lowered for marker in
                   ("current", "is at", "live on pypi", "package version is",
                    'version: "', "nodus-lang 5.4.0")):
                offenders.append(f"{rel}:{lineno}: {line.strip()[:90]}")
    assert not offenders, (
        f"artifact(s) still call 5.4.0 current while shipping {__version__}:\n  "
        + "\n  ".join(offenders)
    )
    return "8 artifacts checked; none calls 5.4.0 current"


@probe("5.5.0: the shipped skill no longer teaches the removed timeout trap")
def probe_skill_is_current(repo: Path):
    from nodus.runtime.embedding import NodusRuntime
    from nodus.support.version import __version__

    skill = (repo / "skills" / "nodus.skill").read_text(encoding="utf-8", errors="replace")
    assert 'version: "%s"' % __version__ in skill, "the skill's frontmatter version is stale"

    # The claim the skill used to make, checked against the runtime rather than
    # against memory.
    assert NodusRuntime().timeout_ms is None, (
        "NodusRuntime has a default deadline again; the skill's advice needs revisiting"
    )
    assert "Default is `timeout_ms=200`" not in skill, (
        "the skill still teaches a 200ms default that does not exist"
    )
    for flag in ("allow_subprocess", "allow_network", "allow_env"):
        assert flag in skill, (
            "the skill says nothing about %s, the breaking change of the 5.x line" % flag
        )
    return "version matches, the removed trap is gone, deny-by-default is covered"


@probe("5.5.0: README has no relative links")
def probe_readme_absolute(repo: Path):
    """PyPI strips them, and the long description is immutable per release."""
    import re

    text = (repo / "README.md").read_text(encoding="utf-8", errors="replace")
    targets = re.findall(r"\]\(([^)]+)\)", text)
    relative = [t for t in targets
                if not t.startswith(("http://", "https://", "#", "mailto:"))]
    assert not relative, "relative link(s) PyPI will drop: %s" % relative[:5]
    for needle in ("llms.txt", "nodus.skill"):
        assert needle in text, "the README no longer mentions %s" % needle
    return "%d links, all absolute" % len(targets)


@probe("5.5.0: TECH_DEBT does not list this release's fixes as open debt")
def probe_debt_register_current(repo: Path):
    """The 5.4.0 cycle shipped with #400/#401/#402 still listed as open."""
    text = (repo / "docs" / "governance" / "TECH_DEBT.md").read_text(
        encoding="utf-8", errors="replace")
    fixed = ("#394", "#584", "#585", "#596", "#597", "#598", "#602", "#605")
    stale = []
    for issue in fixed:
        for line in text.splitlines():
            if line.strip().startswith("- **%s " % issue) and "RESOLVED" not in line:
                stale.append(line.strip()[:90])
    assert not stale, "TECH_DEBT still calls these open:\n  " + "\n  ".join(stale)
    return "%d fixed issues, none still listed as open debt" % len(fixed)


# ------------------------------------------------------- 5.6.0: the DSL cluster


@probe("5.6.0: a step maps over a list, and stays one step")
def probe_each_fanout():
    r = run_nd(
        'workflow w {\n'
        '    step plan { return ["a", "b", "c"] }\n'
        '    step process each item in plan { return "did \\(item)" }\n'
        '    step collect after process { return len(process) }\n'
        '}\n'
        'fn main() {\n'
        '    let r = run_workflow(w)\n'
        '    print(r["steps"]["process"])\n'
        '    print(r["steps"]["collect"])\n'
        '    print(r["statuses"]["process"])\n'
        '}\n'
    )
    assert r["ok"], r.get("error")
    lines = r["stdout"].strip().splitlines()
    assert '["did a", "did b", "did c"]' in lines[-3], lines
    assert lines[-2] == "3", "the join must receive the list, not one item: " + str(lines)
    # One step, not three: `statuses` names it once, and as itself.
    assert lines[-1] == "completed", lines
    return "fan-out runs per item; the join receives the list"


@probe("5.6.0: an empty producer skips, an unmappable one fails")
def probe_each_edges():
    empty = run_nd(
        'workflow w {\n'
        '    step plan { return [] }\n'
        '    step process each item in plan { return item }\n'
        '}\n'
        'fn main() { let r = run_workflow(w)\n'
        '    print(r["statuses"]["process"]); print(r["steps"]["process"]) }\n'
    )
    assert empty["ok"], empty.get("error")
    lines = empty["stdout"].strip().splitlines()
    assert lines[-2] == "skipped", lines
    assert lines[-1] == "[]", lines

    bad = run_nd(
        'workflow w {\n'
        '    step plan { return nil }\n'
        '    step process each item in plan { return item }\n'
        '}\n'
        'fn main() { let r = run_workflow(w)\n'
        '    print(r["statuses"]["process"]); print(r["error"]) }\n'
    )
    assert bad["ok"], bad.get("error")
    blines = bad["stdout"].strip().splitlines()
    assert blines[-2] == "failed", blines
    assert "'plan'" in blines[-1], blines[-1]
    assert "NoneType" not in blines[-1], "leaks a Python type name: " + blines[-1]
    return "empty -> skipped; unmappable -> failed, naming the producer"


@probe("5.6.0: workflows and goals take parameters")
def probe_workflow_parameters():
    r = run_nd(
        'workflow build(mode) {\n'
        '    step compile { return "compiling in \\(mode)" }\n'
        '}\n'
        'fn main() {\n'
        '    print(run_workflow(build, {mode: "lite"})["steps"]["compile"])\n'
        '    print(run_workflow(build, {"mode": "full"})["steps"]["compile"])\n'
        '}\n'
    )
    assert r["ok"], r.get("error")
    assert "compiling in lite" in r["stdout"], r["stdout"]
    assert "compiling in full" in r["stdout"], "the map spelling must bind too"
    return "record and map spellings both bind"


@probe("5.6.0: a step can declare its output type")
def probe_step_returns():
    good = run_nd(
        'workflow w { step fetch with { returns: "map" } { return {"rows": 42i} } }\n'
        'fn main() { print(run_workflow(w)["steps"]["fetch"]["rows"]) }\n'
    )
    assert good["ok"], good.get("error")
    assert "42" in good["stdout"], good["stdout"]

    # An unknown type name is an error here, not a warning: the option is new,
    # so nothing can rely on a misspelling being ignored.
    bad = run_nd(
        'workflow w { step fetch with { returns: "mapp" } { return {} } }\n'
        'fn main() {}\n'
    )
    assert not bad["ok"], "an unknown `returns:` type must be refused"
    message = (bad.get("error") or {}).get("message") or ""
    assert "mapp" in message, message
    return "declared, and a misspelling is refused"


@probe("5.6.0: a goal can be bounded by what it spends")
def probe_budget_limits():
    from nodus.frontend.lexer import tokenize
    from nodus.frontend.parser import Parser

    src = (
        'workflow tune { step tweak { checkpoint "good_enough"\n'
        '    return 1i } }\n'
        'goal reach over tune {\n'
        '    until reached("good_enough")\n'
        '    budget { max_iterations: 3, limits: {steps: 100000i} }\n'
        '}\n'
    )
    Parser(tokenize(src)).parse()  # raises if `limits` is not accepted
    return "`budget { limits: ... }` parses"


@probe("6.0.0: an unrecognised type name is a syntax error, not silently `any` (warned from 5.6.0, #609)")
def probe_unknown_type_name():
    from nodus.frontend.lexer import tokenize
    from nodus.frontend.parser import Parser
    from nodus.runtime.diagnostics import LangSyntaxError

    try:
        Parser(tokenize("fn f(x: itn) { return x }")).parse()
    except LangSyntaxError as err:
        assert "Unknown type name 'itn'" in str(err), str(err)
        assert "did you mean 'int'?" in str(err), str(err)
        assert (err.line, err.col) == (1, 9), (err.line, err.col)
        return "refused at the annotation, with a suggestion"
    raise AssertionError("a misspelled type name was accepted")


@probe("5.6.0: the agent registry is a published surface")
def probe_register_agent():
    from nodus.runtime.embedding import NodusRuntime

    rt = NodusRuntime(timeout_ms=None, max_steps=None)
    for name in ("register_agent", "unregister_agent"):
        assert hasattr(rt, name), f"NodusRuntime.{name} is missing"
    rt.register_agent("probe.echo", lambda payload: {"echoed": payload})
    # `agent_available()` takes no arguments and lists what is registered.
    r = rt.run_source('fn main() { print(agent_available()) }', filename="<probe>")
    assert r["ok"], r.get("error")
    assert "probe.echo" in r["stdout"], r["stdout"]

    rt.unregister_agent("probe.echo")
    after = rt.run_source('fn main() { print(agent_available()) }', filename="<probe>")
    assert after["ok"], after.get("error")
    assert "probe.echo" not in after["stdout"], "unregister_agent did not remove it"
    return "register_agent / unregister_agent present, and both take effect"


@probe("5.6.0: `each` is a named keyword, so editors can highlight it")
def probe_each_is_a_keyword():
    from nodus.frontend.lexer import ALL_KEYWORDS

    # The claim this probe exists for: `each` shipped as a bare literal in the
    # parser once already, and `nodus_gate --consumers` could not see it because
    # the keyword fingerprint it compares never moved.
    for word in ("each", "checkpoint", "state"):
        assert word in ALL_KEYWORDS, f"{word!r} is not in ALL_KEYWORDS"
    return f"ALL_KEYWORDS names {len(ALL_KEYWORDS)} words, `each` among them"


@probe("5.6.0: RuntimeService.close() waits for its sweeper")
def probe_service_close_joins():
    import threading

    from nodus.services.server import RuntimeService

    service = RuntimeService(worker_sweep_interval_ms=10)
    entered, release = threading.Event(), threading.Event()
    original = service._run_workflow_sweep_once

    def slow():
        entered.set()
        release.wait(timeout=5.0)
        return original()

    service._run_workflow_sweep_once = slow
    try:
        assert entered.wait(timeout=5.0), "the sweeper never ran"
        thread = service._sweeper_thread
        release.set()
        service.close()
        assert not thread.is_alive(), "close() returned with the sweeper still running"
    finally:
        release.set()
        service.close()
    return "close() joins, so a caller may remove the store directory"


# ------------------------------------------------------------ 5.6.0: the prose


@probe("5.6.0 prose: nothing still calls 5.5.0 the current release")
def probe_no_stale_5_5_current(repo: Path):
    stale = []
    for rel in (
        "README.md", "llms.txt", "llms-full.txt",
        "docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md",
        "skills/nodus.skill", "skills/project-CLAUDE.md", "skills/project-AGENTS.md",
    ):
        path = repo / rel
        if not path.exists():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "5.5.0" not in line:
                continue
            low = line.lower()
            if any(k in low for k in ("current", "latest", "stable on pypi", "version:")):
                stale.append(f"{rel}:{n}")
    assert not stale, "still describes 5.5.0 as current: " + ", ".join(stale)
    return "no artifact calls 5.5.0 current"


@probe("5.6.0 prose: the guide documents mapping a step over a list")
def probe_guide_documents_each(repo: Path):
    guide = repo / "docs/guide/workflows-and-tasks.md"
    text = guide.read_text(encoding="utf-8")
    assert "each page in discover" in text, "no worked `each` example in the guide"
    for claim in ("skipped", "1024"):
        assert claim in text, f"the guide never mentions {claim!r}"
    return "section 3.3 documents the fan-out, its edges and its bound"


@probe("5.6.0 prose: the companion count matches the verified live count")
def probe_package_count(repo: Path):
    wrong = []
    for rel in (
        "README.md", "llms.txt", "llms-full.txt",
        "docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md", "CLAUDE.md",
    ):
        path = repo / rel
        if not path.exists():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\b32[- ](?:package|standalone)\b", line):
                wrong.append(f"{rel}:{n}")
    assert not wrong, "stale package count (should be 36): " + ", ".join(wrong)
    return "no artifact still says 32"


# --- 5.7.0 ------------------------------------------------------------------


@probe("5.7.0: `extern` declares a host surface and `nodus check` gets strict")
def probe_extern_declares_host_surface():
    from nodus.tooling.runner import check_source

    declared = 'extern delegate(who: string, task: string) -> string\n'
    typo = declared + 'fn main() { print(delegat("a", "b")) }\n'
    result = check_source(typo, filename="t.nd")
    assert not result["ok"], "an undeclared name passed in a file that declares an extern"
    assert "delegat" in (result.get("error") or {}).get("message", "")
    good = declared + 'fn main() { print(delegate("a", "b")) }\n'
    assert check_source(good, filename="t.nd")["ok"], "a declared name was rejected"
    return "declaring a host surface makes an unknown call an error"


@probe("5.7.0: a runtime refuses a program whose extern it has not registered")
def probe_extern_preflight():
    from nodus.runtime.embedding import NodusRuntime

    program = 'extern delegate(who: string) -> string\nfn main() { print(delegate("x")) }\n'
    refused = NodusRuntime(timeout_ms=None).run_source(program)
    assert not refused["ok"], "an unregistered extern ran"
    assert "has not registered" in (refused.get("error") or {}).get("message", "")

    runtime = NodusRuntime(timeout_ms=None)
    runtime.register_function("delegate", lambda who: "handled " + str(who), arity=1)
    ok = runtime.run_source(program)
    assert ok["ok"], ok.get("error")
    assert "handled x" in (ok.get("stdout") or "")
    return "refused before running; runs once registered"


@probe("5.7.0: a file with no extern is unchanged (strictness is per file)")
def probe_undeclared_file_unchanged():
    from nodus.tooling.runner import check_source

    result = check_source(
        "fn main() { print(totally_made_up_function(1i)) }\n", filename="t.nd"
    )
    assert result["ok"], (
        "a file declaring nothing became strict -- that would reject every "
        "embedded program written before declarations existed"
    )
    return "an undeclared file still accepts unknown free calls"


@probe("5.7.0: register_function takes a schema")
def probe_host_function_schema():
    from nodus.runtime.embedding import NodusRuntime

    def write_file(path, contents):
        return "wrote " + str(path)

    runtime = NodusRuntime(timeout_ms=None)
    runtime.register_function(
        "host_write", write_file, arity=2,
        schema={"path": "string", "contents": "string"},
    )
    bad = runtime.run_source('fn main() { print(host_write(42i, {"a": 1i})) }')
    assert not bad["ok"], "wrong argument types reached the host function"
    assert "must be a string" in (bad.get("error") or {}).get("message", "")

    plain = NodusRuntime(timeout_ms=None)
    plain.register_function("host_write", write_file, arity=2)
    assert plain.run_source('fn main() { print(host_write(42i, {"a": 1i})) }')["ok"], (
        "a registration without a schema changed behaviour"
    )
    return "typed args refused; an unschemaed registration is unchanged"


@probe("5.7.0: workflow_wait declares its resume payload shape")
def probe_wait_payload_schema():
    from nodus.runtime.embedding import NodusRuntime

    source = (
        "workflow w {\n"
        '    step a { return workflow_wait("approval", {schema: {approved: "bool"}}) }\n'
        "}\n"
        "fn main() {\n"
        "    let r = run_workflow(w)\n"
        '    print("R=\\(resume_workflow(r["graph_id"], nil, {approved: "yes"}))")\n'
        "}\n"
    )
    result = NodusRuntime(timeout_ms=None).run_source(source)
    assert result["ok"], result.get("error")
    out = result.get("stdout") or ""
    assert '"ok": false' in out, "a payload violating the declared schema was accepted"
    assert "must be a boolean" in out
    return "a mismatched resume payload is refused at the resume call"


@probe("5.7.0: compensation unwinds in reverse completion order")
def probe_compensation_unwind_order():
    from nodus.runtime.embedding import NodusRuntime

    source = (
        "workflow saga {\n"
        '    step reserve { return "res" }\n'
        '    step charge after reserve { return "ch" }\n'
        '    step ship after charge { throw "boom" }\n'
        '    step release compensates reserve { return "released" }\n'
        '    step refund compensates charge { return "refunded" }\n'
        "}\n"
        'fn main() { let r = run_workflow(saga); print("C=\\(r["compensation"])") }\n'
    )
    result = NodusRuntime(timeout_ms=None).run_source(source)
    assert result["ok"], result.get("error")
    out = result.get("stdout") or ""
    assert '"step": "refund"' in out and '"step": "release"' in out, out
    assert out.index('"step": "refund"') < out.index('"step": "release"'), (
        "compensation ran in the wrong order -- later work must unwind first"
    )
    return "refund (later) unwinds before release (earlier)"


@probe("5.7.0: a compensated run cannot be resumed")
def probe_compensated_run_is_terminal():
    from nodus.runtime.embedding import NodusRuntime

    source = (
        "workflow saga {\n"
        '    step reserve { checkpoint "cp"\n        return "res" }\n'
        '    step ship after reserve { throw "boom" }\n'
        '    step release compensates reserve { return "released" }\n'
        "}\n"
        "fn main() {\n"
        "    let r = run_workflow(saga)\n"
        '    print("A=\\(resume_workflow(r["graph_id"], "cp"))")\n'
        "}\n"
    )
    result = NodusRuntime(timeout_ms=None).run_source(source)
    assert result["ok"], result.get("error")
    assert "was compensated" in (result.get("stdout") or ""), "a compensated run was resumable"
    return "resume refused, naming the reason"


@probe("5.7.0: a failed pass does not satisfy a goal")
def probe_failed_pass_does_not_satisfy():
    from nodus.runtime.embedding import NodusRuntime

    source = (
        'workflow tune { step attempt { checkpoint "good"\n        throw "nope" } }\n'
        'goal reach over tune { until reached("good") budget { max_iterations: 2i } }\n'
        'fn main() { print("R=\\(run_goal(reach))") }\n'
    )
    result = NodusRuntime(timeout_ms=None).run_source(source)
    assert result["ok"], result.get("error")
    out = result.get("stdout") or ""
    assert "exhausted its budget" in out, out
    assert "goal_satisfied" not in out, "a failed pass still reported the goal satisfied"
    return "a checkpoint recorded before a throw no longer satisfies `until`"


@probe("5.7.0: fmt keeps a mapped step's `each` clause")
def probe_fmt_keeps_each():
    from nodus.tooling.formatter import format_source

    out = format_source(
        "workflow w {\n"
        "    step discover { return [1i] }\n"
        "    step render each page in discover { return page }\n"
        "}\n"
    )
    assert "each page in discover" in out, out
    assert "step render after discover" not in out, "fmt rewrote `each` as `after` again"
    return "a mapped step round-trips through fmt"


@probe("5.7.0: fmt keeps a goal budget's declared bounds")
def probe_fmt_keeps_budget_limits():
    from nodus.tooling.formatter import format_source

    flow = 'workflow t { step a { checkpoint "g"\n        return 1i } }\n'
    single = format_source(
        flow + 'goal r over t { until reached("g") budget { max_iterations: 3i } }\n'
    )
    assert "budget { max_iterations: 3i }" in single, single
    limited = format_source(
        flow
        + 'goal r over t { until reached("g") '
        + 'budget { max_iterations: 3i, limits: { tokens: 100i } } }\n'
    )
    assert "limits: { tokens: 100i }" in limited, "fmt dropped the limits bound"
    return "single-dimension budgets format, and limits survives"


@probe("5.7.0: the new keywords are named where tooling reads them")
def probe_new_keywords_named():
    from nodus.frontend.lexer import ALL_KEYWORDS

    for word in ("extern", "compensates"):
        assert word in ALL_KEYWORDS, repr(word) + " is not in ALL_KEYWORDS"
    return "ALL_KEYWORDS names {} words, including extern and compensates".format(
        len(ALL_KEYWORDS)
    )


@probe("5.7.0: nothing still calls 5.6.0 the current release")
def probe_no_stale_5_6_current(repo: Path):
    """The half that has caught things: prose describing the previous release.

    Deliberately narrow -- it looks for 5.6.0 asserted as *current*, not every
    mention. A historical "shipped in 5.6.0" is correct and must not be
    rewritten; a blanket sweep at 5.5.0 turned four such facts into lies.
    """
    pattern = re.compile(
        r"(current(ly)?|latest|published version|now on PyPI)[^.\n]{0,40}5\.6\.0"
        r"|5\.6\.0[^.\n]{0,40}(is current|current stable|latest release)",
        re.IGNORECASE,
    )
    hits = []
    candidates = (
        list(repo.glob("*.md"))
        + list(repo.glob("*.txt"))
        + list((repo / "docs").rglob("*.md"))
        + list((repo / "skills").glob("*"))
    )
    for path in candidates:
        if not path.is_file() or "evals" in path.parts or "CHANGELOG" in path.name:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append("{}:{}".format(path.relative_to(repo), n))
    assert not hits, "still describes 5.6.0 as current: " + ", ".join(hits[:6])
    return "no artifact calls 5.6.0 the current release"



@probe("5.7.1: a step body may read its dependencies, including under `extern`")
def probe_step_deps_are_bound():
    """The 5.7.0 regression, and the analyzer defect under it (#662).

    Deliberately exercises the *pair*: a file that declares an `extern` AND
    reads a dependency by name. Neither feature was broken alone, which is why
    5.7.0's 71 probes were green -- the compensation probes declared no extern
    and the extern probes read no dependency. Stage 5 found it by running both
    together as a user would.
    """
    from nodus.tooling.diagnostics import WorkspaceDiagnosticEngine
    from nodus.tooling.runner import check_source

    def undefined(source):
        result = WorkspaceDiagnosticEngine().analyze("m.nd", source=source)
        return [
            d.message
            for diags in result.diagnostics_by_file.values()
            for d in diags
            if "Undefined" in d.message
        ]

    # All three binding forms, none of which should be flagged.
    assert undefined(
        "workflow w { step a { return 1i } step b after a { return a } }"
    ) == [], "an `after`-bound dependency is reported undefined"
    assert undefined(
        "workflow w { step d { return [1i] } step r each p in d { return p } }"
    ) == [], "an `each` loop variable is reported undefined"
    assert undefined(
        "workflow w { step a { return 1i } "
        'step s after a { throw "x" } '
        "step u compensates a { return a } }"
    ) == [], "a compensated step's name is reported undefined"

    # And the analyzer is not simply permissive now.
    assert undefined(
        "workflow w { step a { return 1i } step b after a { return nope } }"
    ) == ["Undefined variable: nope"], "a genuine typo stopped being reported"

    # The pair: strict mode plus a dependency read. This is what 5.7.0 rejected.
    source = (
        "extern notify(who: string) -> string\n"
        "workflow saga {\n"
        '    step reserve { return "res-1" }\n'
        '    step ship after reserve { throw "carrier down" }\n'
        '    step release compensates reserve { return "released \\(reserve)" }\n'
        "}\n"
        'fn main() { print(notify("x")) }\n'
    )
    result = check_source(source, filename="saga.nd")
    assert result["ok"], (
        "nodus check rejected a correct program that declares an extern and "
        "reads a dependency: " + str(result.get("error"))
    )
    return "after/each/compensates bind; typos still caught; strict mode accepts a dep read"


# --- 5.8.0 -------------------------------------------------------------------


@probe("5.8.0: `retry.until` retries on a predicate and carries the failing result")
def probe_retry_until_carrier():
    """The carrier is the claim, not the loop.

    An implementation that re-calls the function and ignores what it returned
    passes a happy-path assertion and is a blind re-roll -- precisely the thing
    the construct exists to avoid. So the probe reads what the *next attempt
    received*, not only the final value.
    """
    result = run_nd(
        'import "std:retry" as retry\n'
        "fn main() {\n"
        "    let seen = []\n"
        "    let r = retry.until(\n"
        "        fn(previous) { seen = list_push(seen, previous); return len(seen) },\n"
        "        fn(value) { return value >= 3i },\n"
        '        {"max_attempts": 5i}\n'
        "    )\n"
        '    print("seen=\\(seen) value=\\(r["value"]) satisfied=\\(r["satisfied"]) attempts=\\(r["attempts"])")\n'
        "}\n"
    )
    assert result["ok"], result.get("error")
    text = result.get("stdout") or ""
    assert "seen=[nil, 1, 2]" in text, "the previous result did not reach the next attempt: " + text
    assert "value=3 satisfied=true attempts=3" in text, text
    return "carrier delivers nil, 1, 2; stops at the first satisfying value"


@probe("5.8.0: `retry.until` is bounded even when the caller declares no bound")
def probe_retry_until_implicit_cap():
    """A predicate that never holds and no policy is an unbounded loop.

    `budget` grew the same guarantee in #488, where mutation testing found that
    removing it hung the suite. The step limit is deliberately set high enough
    that a *step limit* firing could not be mistaken for the bound holding.
    """
    from nodus.runtime.embedding import NodusRuntime

    result = NodusRuntime(timeout_ms=None, max_steps=5_000_000).run_source(
        'import "std:retry" as retry\n'
        "fn main() {\n"
        "    let r = retry.until(fn() { return 0i }, fn(v) { return false }, nil)\n"
        '    print("attempts=\\(r["attempts"]) satisfied=\\(r["satisfied"])")\n'
        "}\n",
        filename="<probe>",
    )
    assert result["ok"], result.get("error")
    text = result.get("stdout") or ""
    assert "attempts=10000" in text, "no implicit cap: " + text
    assert "satisfied=false" in text, text
    return "an undeclared bound is 10,000 attempts, and exhaustion reports rather than raises"


@probe("5.8.0: `cancel(t)` stops a task, running `finally` and not `catch`")
def probe_cancel_runs_finally_not_catch():
    """Both halves matter. A cancel that ran `catch` would let a task swallow
    its own cancellation; a cancel that skipped `finally` would leak whatever the
    task held.
    """
    result = run_nd(
        "fn main() {\n"
        "    let t = spawn(coroutine(fn() {\n"
        '        try { sleep(50i); print("BODY AFTER SLEEP") }\n'
        '        catch e { print("CATCH RAN") }\n'
        '        finally { print("finally ran") }\n'
        "    }))\n"
        "    spawn(coroutine(fn() { sleep(1i); cancel(t) }))\n"
        "    run_loop()\n"
        "}\n"
    )
    assert result["ok"], result.get("error")
    text = result.get("stdout") or ""
    assert "finally ran" in text, "cancel skipped finally: " + text
    assert "CATCH RAN" not in text, "a task swallowed its own cancellation"
    assert "BODY AFTER SLEEP" not in text, "the task kept running past the cancel"
    return "finally runs, catch does not, the body does not resume"


@probe("5.8.0: cancel and wait compose -- a waiter is released, not orphaned")
def probe_cancel_releases_waiters():
    """The product of the two features, which is what 5.7.1 taught to probe.

    #395 (cancel) and #157 (wait) each pass alone on an implementation where a
    cancelled task's waiters are simply never woken -- the cancel works, the
    wait works, and the *pair* hangs until the step limit. The only way to see
    it is to run both.
    """
    result = run_nd(
        "fn main() {\n"
        "    let t = spawn(coroutine(fn() { sleep(50i); return 1i }))\n"
        '    spawn(coroutine(fn() { try { wait(t) } catch e { print("waiter saw: \\(e.message)") } }))\n'
        "    spawn(coroutine(fn() { sleep(1i); cancel(t) }))\n"
        "    run_loop()\n"
        '    print("run_loop returned")\n'
        "}\n"
    )
    assert result["ok"], result.get("error")
    text = result.get("stdout") or ""
    assert "run_loop returned" in text, "the waiter was orphaned: " + text
    assert "Task cancelled" in text, "the waiter was released without being told why: " + text
    return "a waiter on a cancelled task is woken and told the task was cancelled"


@probe("5.8.0: `cancelled` is one vocabulary, not three spellings")
def probe_cancelled_vocabulary():
    """The shape this codebase catalogues: a status enumerated in several places
    with one member missing. Both tuples are read from the runtime, so a fourth
    site that re-enumerates by hand is what this would catch.
    """
    from nodus.runtime.coroutine import BLOCKED_REASON_SET
    from nodus_lang_workflow.models import (
        RUN_STATUS_CANCELLED,
        RUN_STATUSES,
        TERMINAL_RUN_STATUSES,
    )

    assert RUN_STATUS_CANCELLED == "cancelled", RUN_STATUS_CANCELLED
    assert RUN_STATUS_CANCELLED in RUN_STATUSES, RUN_STATUSES
    assert RUN_STATUS_CANCELLED in TERMINAL_RUN_STATUSES, TERMINAL_RUN_STATUSES
    assert "task_wait" in BLOCKED_REASON_SET, sorted(BLOCKED_REASON_SET)
    return "cancelled is a run status and terminal; task_wait is a named blocked reason"


@probe("5.8.0: `nodus workflow cancel` exists and its help says what it does")
def probe_workflow_cancel_verb():
    from nodus.cli.commands import flags_for

    from nodus.cli.commands import command_help

    flags_for("workflow", "cancel")  # raises if the subcommand is not registered

    # argv includes the program name -- `cli(["workflow", "--help"])` consumes
    # "workflow" as argv[0] and prints the general usage, which is a probe that
    # passes on a CLI with no such verb at all.
    code, out = cli(["nodus", "workflow", "--help"])
    assert code == 0, code
    assert "cancel <graph_id>" in out, "workflow --help does not list cancel: " + out[:400]
    assert "cancel <graph_id>" in command_help("workflow"), "help table and CLI disagree"
    return "the verb is in the command table and `nodus workflow --help` documents it"


@probe("5.8.0: a function assigning to a module-top-level `let` updates it (#671)")
def probe_toplevel_assignment():
    """A behaviour change, not a fix -- a program that relied on the old silence
    now sees its globals mutate. Nothing can have depended on a write vanishing,
    but it is a change in what running code does, so it is probed as a claim.
    """
    result = run_nd(
        "let g = 7i\n"
        "fn setit() { g = 99i }\n"
        "fn main() { setit(); print(g) }\n"
    )
    assert result["ok"], result.get("error")
    assert "99" in (result.get("stdout") or ""), (
        "the assignment still wrote a frame-local: " + (result.get("stdout") or "")
    )
    return "the write reaches the module global rather than a frame slot"


@probe("5.8.0: a named import of a builtin name is refused, and says how to fix it (#680)")
def probe_builtin_import_refused():
    """The message is the deliverable. Refusing without naming the collision
    reproduces the original defect one layer up -- the program failed somewhere
    else entirely, naming neither the import nor the shadowing.
    """
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        mod = Path(td) / "mod.nd"
        mod.write_text("fn sleep(a, b) { return a }\n", encoding="utf-8")
        main = Path(td) / "main.nd"
        main.write_text('import { sleep } from "./mod.nd"\nfn main() { print(1i) }\n', encoding="utf-8")

        from nodus.runtime.embedding import NodusRuntime

        result = NodusRuntime(timeout_ms=None).run_file(str(main))

    assert not result["ok"], "the shadowing import was accepted: " + str(result)
    message = (result.get("error") or {}).get("message", "")
    assert "sleep" in message, message
    assert "as" in message, "the message does not offer the namespace form: " + message
    return "refused at load, naming the collision and the namespace form that works"


@probe("5.8.0: a runtime-built graph names its steps, and results are keyed by name (#679)")
def probe_named_runtime_steps():
    result = run_nd(
        "fn main() {\n"
        '    let a = task(fn() { return "A" }, {"name": "fetch"})\n'
        '    let b = task(fn() { return "B" }, {"name": "render", "after": [a]})\n'
        "    let r = run_graph([a, b])\n"
        '    print("steps=\\(keys(r["steps"]))")\n'
        "}\n"
    )
    assert result["ok"], result.get("error")
    text = result.get("stdout") or ""
    assert "fetch" in text and "render" in text, (
        "per-step results are not keyed by the declared name: " + text
    )
    return "declared step names key the result map"


@probe("5.8.0: the plan-then-act example runs and hands off (#465)")
def probe_plan_then_act_example(repo: Path):
    example = repo / "examples" / "plan_then_act.nd"
    assert example.is_file(), "the deliverable for #465 is missing: {}".format(example)
    result = run_nd(example.read_text(encoding="utf-8"))
    assert result["ok"], result.get("error")
    text = result.get("stdout") or ""
    assert "failed: []" in text, text
    assert "applied: 1. rename the symbol" in text, (
        "the second step did not consume the first step's plan: " + text
    )
    return "the example runs clean and the plan reaches the acting step"


@probe("5.8.0: no artifact still calls 5.7.1 the current release")
def probe_no_stale_5_7_current(repo: Path):
    """The prose half. Narrow on purpose: it looks for 5.7.1 asserted as
    *current*, not every mention -- a historical "fixed in 5.7.1" is correct and
    a blanket sweep at 5.5.0 turned four such facts into lies.
    """
    pattern = re.compile(
        r"(current(ly)?|latest|published version|now on PyPI)[^.\n]{0,40}5\.7\.1"
        r"|5\.7\.1[^.\n]{0,40}(is current|current stable|latest release)",
        re.IGNORECASE,
    )
    hits = []
    candidates = (
        list(repo.glob("*.md"))
        + list(repo.glob("*.txt"))
        + list((repo / "docs").rglob("*.md"))
        + list((repo / "skills").glob("*"))
    )
    for path in candidates:
        if not path.is_file() or "evals" in path.parts or "CHANGELOG" in path.name:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append("{}:{}".format(path.relative_to(repo), n))
    assert not hits, "still describes 5.7.1 as current: " + ", ".join(hits[:6])
    return "no artifact calls 5.7.1 the current release"


# ------------------------------------------- 5.9.0: silent wrongness, and bytes
#
# Every claim below is probed **in the position its documentation points at**,
# which is #691's lesson rather than a preference: `retry.until` had a full suite,
# nine gate phases and 83 release probes behind it and did not work inside a step
# body, because every one of them ran in `fn main()`. A probe that exercises the
# easy position proves the easy position.


@probe("#691: a callback into a module runs, inside a step body")
def probe_callback_into_module_in_step():
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        mod = Path(td) / "m.nd"
        mod.write_text(
            "fn no_loop(f) { return f() }\n"
            "fn in_loop(f) { let n = 0i let last = nil "
            "while (n < 2i) { last = f() n = n + 1i } return last }\n",
            encoding="utf-8",
        )
        from nodus.runtime.embedding import NodusRuntime

        # `run_file`, not `run_source`: a relative import resolves against the
        # process CWD, and `filename` is only a label (#521). The regression
        # tests take the same route for the same reason.
        main_nd = Path(td) / "main.nd"
        main_nd.write_text(
            'import "./m.nd" as m\n'
            "workflow w {\n"
            '    step a { print("got \\(m.no_loop(fn() { return 7i }))") return "ok" }\n'
            "}\n"
            'fn main() { let r = run_workflow(w) print("failed: \\(r["failed"])") '
            'print("steps: \\(r["steps"])") }\n',
            encoding="utf-8",
        )
        result = NodusRuntime(timeout_ms=None, max_steps=None,
                              allowed_paths=[td]).run_file(str(main_nd))
    assert result.get("ok"), result.get("errors")
    out = result.get("stdout") or ""
    # The silent case is the one that mattered: it printed nothing after the call
    # and reported `failed: []` with `steps: {}`.
    assert "got 7" in out, f"the step truncated at the module call: {out.strip()!r}"
    assert '"a": "ok"' in out, f"the step was not recorded: {out.strip()!r}"
    return "a step body's callback reaches the module and the step is recorded"


@probe("#696: a closure returned from a module runs at top level")
def probe_closure_returned_from_module():
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        mod = Path(td) / "f.nd"
        mod.write_text(
            "fn make_adder(n) { return fn(x) { return x + n } }\n"
            "fn counter() { let n = 0i return fn() { n = n + 1i return n } }\n"
            "fn pad_a() { return 1i }\nfn pad_b() { return 2i }\n",
            encoding="utf-8",
        )
        from nodus.runtime.embedding import NodusRuntime

        main_nd = Path(td) / "main.nd"
        main_nd.write_text(
            'import "./f.nd" as f\n'
            "fn main() {\n"
            '    print("adder: \\(f.make_adder(3i)(10i))")\n'
            "    let c = f.counter()\n"
            '    print("counter: \\(c()) \\(c()) \\(c())")\n'
            "}\n",
            encoding="utf-8",
        )
        result = NodusRuntime(timeout_ms=None, max_steps=None,
                              allowed_paths=[td]).run_file(str(main_nd))
    assert result.get("ok"), result.get("errors")
    out = result.get("stdout") or ""
    assert "adder: 13" in out, f"a returned closure lost its upvalue: {out.strip()!r}"
    assert "counter: 1 2 3" in out, f"a stateful factory closure failed: {out.strip()!r}"
    return "a factory function exported by a module works, upvalues and all"


@probe("#704: an edit at the same mtime is not served from cache")
def probe_cache_notices_content():
    import os as _os
    import tempfile

    from nodus.runtime.embedding import NodusRuntime

    with tempfile.TemporaryDirectory() as td:
        prog = Path(td) / "prog.nd"
        prog.write_text('fn main() { print("first") }\n', encoding="utf-8")
        mtime = _os.stat(prog).st_mtime_ns
        first = NodusRuntime(timeout_ms=None, allowed_paths=[td]).run_file(str(prog))
        assert "first" in (first.get("stdout") or ""), first

        # Force the mtime back, which is what the platform does for free inside
        # its timestamp resolution -- whole seconds on some interpreters.
        prog.write_text('fn main() { print("second") }\n', encoding="utf-8")
        _os.utime(prog, ns=(mtime, mtime))
        second = NodusRuntime(timeout_ms=None, allowed_paths=[td]).run_file(str(prog))
        out = second.get("stdout") or ""
    assert "second" in out, f"a rewritten file ran the cached program: {out.strip()!r}"
    assert "first" not in out, f"stale output leaked: {out.strip()!r}"
    return "the program that runs is the program on disk"


@probe("#170: binary file I/O round-trips bytes text mode cannot carry")
def probe_binary_file_io():
    import tempfile

    from nodus.runtime.embedding import NodusRuntime

    with tempfile.TemporaryDirectory() as td:
        target = str(Path(td) / "raw.bin").replace("\\", "/")
        result = NodusRuntime(timeout_ms=None, allowed_paths=[td]).run_source(
            'import "std:fs" as fs\n'
            "fn main() {\n"
            "    fs.write_bytes(\"%s\", [0i, 128i, 26i, 255i, 10i])\n"
            '    print("back: \\(fs.read_bytes("%s"))")\n'
            '    print("as text: \\(fs.read("%s").kind)")\n'
            "}\n" % (target, target, target),
            filename="<probe>",
        )
    assert result.get("ok"), result.get("errors")
    out = result.get("stdout") or ""
    # 0x80 and 0xFF are not valid UTF-8 and 0x1A is end-of-file in Windows text
    # mode -- which is the whole reason the pair exists.
    assert "back: [0, 128, 26, 255, 10]" in out, f"bytes did not survive: {out.strip()!r}"
    assert "as text: io_error" in out, (
        f"reading the same file as text should fail, got {out.strip()!r}"
    )
    return "bytes survive a round trip that text mode refuses"


@probe("prose: nothing still calls 5.8.0 the current release")
def probe_no_stale_580_claim(repo: Path):
    pattern = re.compile(
        r"(current|latest|newest)[^.\n]{0,40}\b5\.8\.0\b"
        r"|\b5\.8\.0\b[^.\n]{0,40}(current|latest|is live|stable on PyPI)",
        re.I,
    )
    hits = []
    for path in sorted(repo.rglob("*.md")) + sorted(repo.glob("*.txt")) + \
            sorted(repo.glob("skills/*")):
        parts = set(path.parts)
        if parts & {".git", ".venv", "node_modules", "evals", "dist", "build"}:
            continue
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append("{}:{}".format(path.relative_to(repo), n))
    assert not hits, "still describes 5.8.0 as current: " + ", ".join(hits[:6])
    return "no artifact calls 5.8.0 the current release"



@probe("#754: submitted code cannot shell out on the serve path")
def probe_serve_denies_submitted_code():
    """The claim the release leads with, checked against the shipped wheel.

    Paired with a control that must run, because every deny case passes
    vacuously if the program never executed -- which is how the first probe for
    this issue read an empty stdout as a refusal.
    """
    import os
    import tempfile

    from nodus.services.server import RuntimeService

    source = (
        'import "std:subprocess" as sp\n'
        'let r = sp.run(["%s", "-c", "print(1)"])\n'
        'print("exit=\\(r.exit_code)")\n' % sys.executable.replace("\\", "/")
    )
    cwd = os.getcwd()
    # Each service is closed before the directory goes. Left open, their
    # sweepers outlived it; on the SQLite default store (6.0.0) the next sweep
    # reconnected to a new, empty file and the thread died on the missing table.
    services = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            # Built inside the directory: the default runner binds to the CWD.
            services = [RuntimeService(), RuntimeService(),
                        RuntimeService(allow_subprocess=True)]
            control = services[0].execute(
                {"code": 'print("ran")\n', "filename": "<probe>"}
            )
            denied = services[1].execute({"code": source, "filename": "<probe>"})
            granted = services[2].execute({"code": source, "filename": "<probe>"})
        finally:
            for service in services:
                service.close()
            os.chdir(cwd)

    assert control.get("ok") and "ran" in (control.get("stdout") or ""), (
        "the control never ran, so the refusal below proves nothing"
    )
    assert not denied.get("ok"), "submitted code shelled out on the default serve path"
    assert (denied.get("error") or {}).get("kind") == "sandbox", denied.get("error")
    assert "allow_subprocess" in ((denied.get("error") or {}).get("message") or ""), (
        "the refusal must name the capability that grants it"
    )
    assert granted.get("ok") and "exit=0" in (granted.get("stdout") or ""), (
        f"--allow-subprocess did not grant it: {granted.get('error')}"
    )
    return "denied by default, granted explicitly, and the control still runs"


@probe("#167: extensions= withholds a domain surface, None carries it")
def probe_extensions_select_surfaces():
    from nodus.runtime.capability import DOMAIN_BUILTIN_GROUPS
    from nodus.runtime.embedding import NodusRuntime

    src = 'workflow w { step a { return 1i } }\nfn main() { run_workflow(w); print("ran") }\n'
    full = NodusRuntime(timeout_ms=None).run_source(src, filename="<probe>")
    lean = NodusRuntime(timeout_ms=None, extensions=[]).run_source(src, filename="<probe>")
    picked = NodusRuntime(timeout_ms=None, extensions=["workflow"]).run_source(
        src, filename="<probe>"
    )

    assert full.get("ok"), f"the default must be unchanged: {full.get('error')}"
    assert not lean.get("ok"), "extensions=[] still ran a workflow"
    assert (lean.get("error") or {}).get("kind") == "sandbox", lean.get("error")
    assert 'extensions=["workflow"]' in ((lean.get("error") or {}).get("message") or ""), (
        "the refusal must name the grant"
    )
    assert picked.get("ok"), f"extensions=['workflow'] must grant it: {picked.get('error')}"

    try:
        NodusRuntime(extensions=["workfow"])
    except ValueError as err:
        assert "workfow" in str(err) and "workflow" in str(err), str(err)
    else:  # pragma: no cover - the point of the probe
        raise AssertionError("a misspelled extension was accepted")

    assert set(DOMAIN_BUILTIN_GROUPS) == {"workflow", "tool", "agent", "syscall", "memory"}, (
        sorted(DOMAIN_BUILTIN_GROUPS)
    )
    return "None carries every surface; [] withholds them; a typo is refused"


@probe("#181: an event reaches a parked run by type, with no run id")
def probe_deliver_by_event_type():
    import os
    import tempfile

    from nodus.tooling import runner as tooling_runner
    from nodus_lang_workflow.runner import (
        get_default_workflow_runner,
        reset_default_workflow_runner,
    )

    src = (
        'workflow order {\n'
        '    step park { return workflow_wait("order.paid", {correlation_key: "c1"}) }\n'
        '    step ship after park { return "shipped" }\n'
        '}\n'
        'fn main() { print(run_workflow(order)["graph_id"]) }\n'
    )
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as td:
        os.chdir(td)
        try:
            reset_default_workflow_runner()
            result, vm = tooling_runner.run_source(src, filename="<probe>", timeout_ms=30000)
            assert result.get("ok"), result.get("error")
            graph_id = (result.get("stdout") or "").strip()

            wr = get_default_workflow_runner()
            waiting = wr.store.list_runs_waiting_for("order.paid")
            assert [r.run_id for r in waiting] == [graph_id], (
                f"lookup by event type found {[r.run_id for r in waiting]}"
            )
            report = wr.deliver_event(lambda _rec: vm, "order.paid", payload={"amount": 1})
            assert report.get("ok"), report.get("error")
            statuses = report["delivered"][0]["result"]["statuses"]
            assert statuses.get("ship") == "completed", statuses

            empty = wr.deliver_event(lambda _rec: vm, "nothing.listens")
            assert empty.get("ok") and empty["matched"] == [], empty
        finally:
            reset_default_workflow_runner()
            os.chdir(cwd)
    return "found by event type, carried the run forward, and matching nothing is not an error"


@probe("#797: the default store is SQLite, and JSON runs it lacks are refused, not hidden")
def probe_store_transition_warning():
    import os
    import tempfile

    from nodus_lang_workflow.runner import (
        get_default_workflow_runner,
        reset_default_workflow_runner,
    )
    from nodus_lang_workflow.store import (
        WORKFLOW_STORE_BACKEND_ENV,
        LocalWorkflowStore,
        StrandedRunsError,
    )

    cwd = os.getcwd()
    saved = os.environ.pop(WORKFLOW_STORE_BACKEND_ENV, None)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            reset_default_workflow_runner()
            store = get_default_workflow_runner().store
            assert type(store).__name__ == "SQLiteWorkflowStore", type(store).__name__

            LocalWorkflowStore(root=os.path.join(td, ".nodus", "workflow_framework")).create_run(
                run_id="g_probe", graph_id="g_probe",
                workflow_name="probe", execution_kind="workflow",
            )
            reset_default_workflow_runner()
            try:
                get_default_workflow_runner()
            except StrandedRunsError as exc:
                message = str(exc)
            else:
                raise AssertionError("a JSON run SQLite lacks was hidden, not refused")
            assert "g_probe" in message and "migrate-store" in message, message

            os.environ[WORKFLOW_STORE_BACKEND_ENV] = "local"
            reset_default_workflow_runner()
            kept = get_default_workflow_runner().store
            assert [r.run_id for r in kept.list_runs()] == ["g_probe"], "local no longer keeps the JSON store"
        finally:
            reset_default_workflow_runner()
            os.environ.pop(WORKFLOW_STORE_BACKEND_ENV, None)
            if saved is not None:
                os.environ[WORKFLOW_STORE_BACKEND_ENV] = saved
            os.chdir(cwd)
    return "SQLite by default; a stranded run is named with the command that moves it; local keeps JSON"


@probe("prose: nothing still calls 5.9.0 the current release")
def probe_no_stale_590_claim(repo: Path):
    pattern = re.compile(
        r"(current|latest|newest)[^.\n]{0,40}\b5\.9\.0\b"
        r"|\b5\.9\.0\b[^.\n]{0,40}(current|latest|is live|stable on PyPI)",
        re.I,
    )
    hits = []
    for path in sorted(repo.rglob("*.md")) + sorted(repo.glob("*.txt")) + \
            sorted(repo.glob("skills/*")):
        parts = set(path.parts)
        if parts & {".git", ".venv", "node_modules", "evals", "dist", "build"}:
            continue
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if pattern.search(line):
                hits.append("{}:{}".format(path.relative_to(repo), n))
    assert not hits, "still describes 5.9.0 as current: " + ", ".join(hits[:6])
    return "no artifact calls 5.9.0 the current release"


@probe("prose: the README's serve banner matches the shipped behaviour")
def probe_readme_serve_banner(repo: Path):
    """`readme = \"README.md\"` makes this the permanent PyPI page, and the
    banner previously said the CLI never constructs a NodusRuntime -- true, and
    read as "serve is permissive", which #754 made false."""
    text = (repo / "README.md").read_text(encoding="utf-8", errors="replace")
    assert "nodus serve` *is* affected" in text or "nodus serve` **is** affected" in text, (
        "the capability banner does not mention that serve is now confined"
    )
    assert "--allow-subprocess" in text, "the banner must name how to grant it back"
    return "the banner names serve, and how to grant what it now denies"



# --------------------------------------------------------------------------
# 5.11.0 -- timers a program drives itself, and closures that resolve
# --------------------------------------------------------------------------


@probe("sleep_until: an absolute deadline removes the drift a relative sleep adds")
def probe_sleep_until_does_not_drift():
    """The release's headline number. Five iterations of 30ms of work: relative
    sleeps total 650ms of *scheduled* time, absolute ones 500ms.

    Asserted on the program's own clock rather than wall time, so it does not
    measure how fast the box is."""
    result = run_nd(
        """
import "std:runtime" as runtime

fn main() {
    spawn(coroutine(fn() {
        let t0 = runtime.time_ms()
        let i = 0i
        while (i < 5i) { sleep(30i); sleep(100i); i = i + 1i }
        print("REL=\\(runtime.time_ms() - t0)")
        return 1i
    }))
    run_loop()
    spawn(coroutine(fn() {
        let t0 = runtime.time_ms()
        let i = 0i
        while (i < 5i) { sleep(30i); i = i + 1i; sleep_until(t0 + i * 100i) }
        print("ABS=\\(runtime.time_ms() - t0)")
        return 1i
    }))
    run_loop()
}
"""
    )
    assert result.get("ok"), result.get("errors")
    out = (result.get("stdout") or "").strip()
    rel = float(out.split("REL=")[1].split()[0])
    abs_ = float(out.split("ABS=")[1].split()[0])
    assert abs_ < rel, f"the absolute form did not save anything: {out!r}"
    assert rel >= 600.0, f"relative sleeps did not accumulate as claimed: {out!r}"
    assert abs_ <= 560.0, f"absolute sleeps drifted: {out!r}"
    return f"relative {rel:.0f}ms vs absolute {abs_:.0f}ms on the program's own clock"


@probe("sleep_until: a deadline already past yields instead of starving siblings")
def probe_sleep_until_past_deadline_yields():
    result = run_nd(
        """
import "std:runtime" as runtime

fn main() {
    spawn(coroutine(fn() {
        let i = 0i
        while (i < 3i) { print("a\\(i)"); sleep_until(runtime.time_ms() - 10000i); i = i + 1i }
        return 1i
    }))
    spawn(coroutine(fn() { print("b"); return 1i }))
    run_loop()
}
"""
    )
    assert result.get("ok"), result.get("errors")
    order = (result.get("stdout") or "").split()
    assert order == ["a0", "b", "a1", "a2"], f"no interleaving: {order}"
    return "an overdue deadline still gives the scheduler a turn"


@probe("spawn_after: the spawn itself is deferred")
def probe_spawn_after_defers():
    result = run_nd(
        """
import "std:runtime" as runtime
fn main() {
    let t0 = runtime.time_ms()
    spawn_after(120i, fn() { print("D=\\(runtime.time_ms() - t0)") })
    run_loop()
}
"""
    )
    assert result.get("ok"), result.get("errors")
    out = (result.get("stdout") or "").strip()
    elapsed = float(out.split("D=")[1])
    assert elapsed >= 100.0, f"spawn_after did not wait: {out!r}"
    return f"the deferred body ran {elapsed:.0f}ms in"


@probe("std:loop: importable, and every() holds a fixed period")
def probe_std_loop_every():
    result = run_nd(
        """
import "std:loop" as loop
fn main() {
    spawn(coroutine(fn() {
        let t0 = loop.now()
        loop.every(100i, 5i, fn(i) { __sleep(30i) })
        print("E=\\(loop.now() - t0)")
        return 1i
    }))
    run_loop()
}
"""
    )
    assert result.get("ok"), result.get("errors")
    out = (result.get("stdout") or "").strip()
    elapsed = float(out.split("E=")[1])
    assert elapsed <= 560.0, f"every() drifted: {out!r}"
    return f"five 100ms periods around 30ms of work cost {elapsed:.0f}ms"


@probe("std:loop: `after` is reserved, so the verb is `run_after`")
def probe_std_loop_run_after_naming():
    """The README and spec both name `run_after`. If `after` ever became legal as
    a field name the naming note would be wrong rather than merely cautious."""
    bad = run_nd('import "std:loop" as loop\nfn main() { loop.after(1i, fn(){}) }')
    assert not bad.get("ok") or (bad.get("stderr") or ""), "loop.after unexpectedly parsed"
    good = run_nd(
        'import "std:loop" as loop\n'
        'fn main() { loop.run_after(10i, fn() { print("R") }); run_loop() }'
    )
    assert good.get("ok"), good.get("errors")
    assert "R" in (good.get("stdout") or ""), good.get("stdout")
    return "loop.after does not parse; loop.run_after works"


@probe("runtime.time_ms: a program can see its own sleep")
def probe_program_sees_its_own_sleep():
    """`runtime.time_ms()` reads the scheduler's clock. On the default host source
    that is real elapsed time, so a 200ms sleep must be visible to the program --
    the guarantee the virtual-clock story is built on."""
    result = run_nd(
        """
import "std:runtime" as runtime
fn main() {
    spawn(coroutine(fn() {
        let t0 = runtime.time_ms()
        sleep(200i)
        print("S=\\(runtime.time_ms() - t0)")
        return 1i
    }))
    run_loop()
}
"""
    )
    assert result.get("ok"), result.get("errors")
    measured = float((result.get("stdout") or "").strip().split("S=")[1])
    assert measured >= 150.0, f"a 200ms sleep measured {measured}ms"
    return f"a 200ms sleep reads back as {measured:.0f}ms"


@probe("state: `with { barrier: true }` makes readers wait for writers")
def probe_barrier_state_cell():
    result = run_nd(
        """
workflow w {
    state total = 0i with { barrier: true, merge: "sum" }
    step a { sleep(30i); total += 1i; return 1i }
    step b { sleep(10i); total += 1i; return 2i }
    step reader { return total }
}
fn main() { let r = run_workflow(w); print("T=\\(r["state"]["total"])") }
"""
    )
    assert result.get("ok"), result.get("errors")
    out = (result.get("stdout") or "").strip()
    assert "T=2" in out, f"the reader did not see both writers: {out!r}"
    return "the reader ran after both writers without an `after` clause"


@probe("state: a barrier writer that may not write is refused at declaration")
def probe_barrier_conditional_writer_refused():
    result = run_nd(
        """
workflow w {
    state total = 0i with { barrier: true }
    step a { if (false) { total = 1i } return 1i }
    step reader { return total }
}
fn main() { run_workflow(w) }
"""
    )
    assert not result.get("ok"), "a conditional barrier writer was accepted"
    # Not merely `ok is False`: a program can fail for reasons that have nothing
    # to do with the claim, which is how a probe passes vacuously. Name the
    # refusal.
    message = str(result.get("error") or "") + (result.get("stderr") or "")
    assert "barrier" in message and "not on every pass" in message, message[:200]
    return "refused at declaration, naming the barrier and the conditional write"


@probe("closures: a module can spawn a wrapper around a caller's closure")
def probe_module_wraps_caller_closure(repo: Path):
    """#783, and it only ever failed from inside a coroutine."""
    import tempfile
    import textwrap as _tw

    workdir = Path(tempfile.mkdtemp(prefix="probe-783-"))
    (workdir / "inner.nd").write_text(
        "fn wrap_and_spawn(body) {\n    return spawn(fn() { return body() })\n}\n",
        encoding="utf-8",
    )
    from nodus.runtime.embedding import NodusRuntime

    program = _tw.dedent(
        """
        import "./inner.nd" as m
        let TOKEN = "root-let"
        fn main() {
            spawn(coroutine(fn(){ m.wrap_and_spawn(fn(){ print(TOKEN) }); return 1i }))
            run_loop()
        }
        """
    )
    result = NodusRuntime(timeout_ms=None, max_steps=None).run_file(
        str(_write(workdir, "probe.nd", program))
    )
    assert result.get("ok"), result.get("errors")
    err = (result.get("stderr") or "").strip()
    assert not err, err
    assert "root-let" in (result.get("stdout") or ""), result.get("stdout")
    return "the wrapped closure ran and read a root-level `let` (#783, #786)"


def _write(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


@probe("prose: nothing still calls 5.10.0 the current release")
def probe_no_stale_5_10_current(repo: Path):
    stale = []
    for rel in (
        "README.md",
        "llms.txt",
        "llms-full.txt",
        "skills/nodus.skill",
        "skills/project-CLAUDE.md",
        "skills/project-AGENTS.md",
        "docs/governance/ECOSYSTEM_READINESS_ASSESSMENT.md",
    ):
        path = repo / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for marker in ("current stable", "Current version", "nodus-lang 5.10.0"):
            for line in text.splitlines():
                if marker in line and "5.10.0" in line:
                    stale.append(f"{rel}: {line.strip()[:90]}")
    assert not stale, "still current-claiming 5.10.0:\n  " + "\n  ".join(stale)
    return "no document still presents 5.10.0 as the current release"


def _release_prose(repo: Path, version: str) -> str:
    """The text a release's "README names the surface" probe reads.

    For the release being cut, the README alone: it becomes that version's
    permanent PyPI page, and a feature it does not name is one nobody browsing
    PyPI can discover. For an earlier release that page already exists, frozen,
    and the README has moved on to one **Recent:** paragraph
    (`tests/test_readme_shape.py`). Requiring every past surface in the README
    is what made release notes fill most of it, so an earlier release's surface
    must instead be named in `CHANGELOG.md` or in the release themes record,
    which holds the README paragraphs of 5.0.0 to 6.0.2.
    """
    from nodus.support.version import __version__

    def key(v: str) -> tuple[int, ...]:
        return tuple(int(part) for part in v.split("."))

    readme = (repo / "README.md").read_text(encoding="utf-8", errors="replace")
    if key(version) >= key(__version__):
        return readme
    records = [
        repo / "CHANGELOG.md",
        repo / "docs" / "history" / "release-notes" / "RELEASE_THEMES_5.0.0-6.0.2.md",
    ]
    return "\n".join(
        [readme] + [r.read_text(encoding="utf-8", errors="replace") for r in records if r.is_file()]
    )


@probe("prose: the README names the 5.11.0 surface it introduces")
def probe_readme_names_new_surface(repo: Path):
    """The README is the permanent PyPI long description. A feature it does not
    name is one nobody browsing PyPI can discover."""
    text = _release_prose(repo, "5.11.0")
    missing = [
        name for name in ("sleep_until", "spawn_after", "std:loop", "barrier")
        if name not in text
    ]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "sleep_until, spawn_after, std:loop and barrier all appear"


# --- 5.12.0 -----------------------------------------------------------------


@probe("check --staged reports every registered flip, checked or not")
def probe_staged_reports_all_flips():
    """R4: a report that omits what it did not look at is the comfortable lie."""
    import json as _json
    from nodus.support.staging import REPORT_ENV  # noqa: F401  (surface exists)
    from nodus.tooling.staged_readiness import load_register, scan

    data, error = load_register()
    assert error is None, error
    report = scan(sources=[("probe.nd", 'fn main() {\n    print("ok")\n}\n')])
    named = sorted(f.name for f in report.flips)
    assert named == sorted(data["flips"]), (
        f"the report names {named}, the register names {sorted(data['flips'])}"
    )
    unchecked = {f.name for f in report.unchecked}
    # A flip with no scan is named as unchecked, with a reason. None is left in
    # the real register since record-equality (#545) landed, so a synthetic one
    # stands in for the next.
    import tempfile as _tempfile
    from pathlib import Path as _Path

    with _tempfile.TemporaryDirectory() as tmp:
        register = _Path(tmp) / "staged_flips.json"
        register.write_text(_json.dumps(
            {"target": "7.0.0", "flips": {"no-scan-yet": {"issue": 1, "summary": "s"}}}
        ), encoding="utf-8")
        synthetic = scan(sources=[("probe.nd", "fn main() {}\n")], register_path=register)
    assert [f.name for f in synthetic.unchecked] == ["no-scan-yet"], synthetic.flips
    assert synthetic.unchecked[0].reason, "unchecked with no reason given"
    _json.dumps(named)  # the register is data, not prose
    return f"{len(named)} flips reported, {len(unchecked)} named as unchecked"


@probe("a clean project is never told it is 'ready'")
def probe_clean_staged_report_is_honest():
    code, out = cli(["nodus", "check", "--staged", "--help"])
    del code, out
    from nodus.tooling.staged_readiness import scan

    import os as _os
    import subprocess as _subprocess
    import tempfile as _tempfile

    del scan
    with _tempfile.TemporaryDirectory() as tmp:
        path = _os.path.join(tmp, "clean.nd")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('fn main() {\n    print("ok")\n}\n')
        env = dict(_os.environ)
        env.pop("NODUS_WORKFLOW_STORE_BACKEND", None)
        done = _subprocess.run(
            [sys.executable, "-m", "nodus", "check", "clean.nd", "--staged"],
            cwd=tmp, capture_output=True, text=True, env=env, timeout=120,
        )
    assert done.returncode == 0, done.stderr
    # With flips staged it reports what it checked; with none, that nothing is
    # staged. Either way a clean project is never told it is "ready".
    assert ("No behaviour changes are staged" in done.stdout
            or "nothing found in" in done.stdout), done.stdout
    assert "ready" not in done.stdout.lower(), done.stdout
    return "says what it checked, never 'ready'"


@probe("concurrent-write is found statically, and ordered pairs are not")
def probe_static_concurrent_write():
    # A landed flip since 6.0.0 (#547): plain `nodus check` reports it, as a
    # warning, through `landed_findings`; `--staged` no longer lists it.
    from nodus.tooling.staged_readiness import landed_findings

    source = (
        "workflow race {\n"
        "    state total = 0i\n"
        "    state safe = 0i with { merge: \"any\" }\n"
        "    step a { total = 1i; safe = 1i; return \"a\" }\n"
        "    step b { total = 2i; safe = 2i; return \"b\" }\n"
        "    step c after a { total = 3i; return \"c\" }\n"
        "}\n"
    )
    pairs = [(sev, f) for sev, f in landed_findings([("race.nd", source)])
             if f.flip == "concurrent-write"]
    assert all(sev == "warning" for sev, _ in pairs), pairs
    found = [f for _, f in pairs]
    text = " ".join(f.message for f in found)
    assert "'a' and 'b'" in text, f"the unordered pair was not found: {text}"
    assert "'a' and 'c'" not in text, "reported a pair that `after` orders"
    assert "'safe'" not in text, "a cell declaring merge: \"any\" was still reported"
    return f"{len(found)} unordered pair(s); ordered and declared cells excluded"


@probe("an undeclared CLI flag is refused, not dropped")
def probe_unknown_flag_refused():
    """#791: `workflow cleanup --dry-run` deleted, because --dry-run is not
    a flag of that command and nothing rejected it."""
    from nodus.cli.flags import UnknownFlagError, parse_flags
    from nodus.cli.commands import flags_for

    try:
        parse_flags(["--dry-run", "--force"], *flags_for("workflow", "cleanup"))
    except UnknownFlagError as exc:
        assert "--dry-run" in str(exc)
        return "workflow cleanup refuses --dry-run"
    raise AssertionError("--dry-run was accepted by workflow cleanup")


@probe("the staged-flip warning category is a DeprecationWarning")
def probe_staged_flip_category():
    """An embedder's existing filters must keep catching these (#797)."""
    from nodus.support.staging import StagedFlipWarning

    assert issubclass(StagedFlipWarning, DeprecationWarning), (
        "StagedFlipWarning no longer subclasses DeprecationWarning; every "
        "embedder filter written for the general case stops catching it"
    )
    return "StagedFlipWarning is a DeprecationWarning subclass"


@probe("the staged-flip register ships inside the package")
def probe_register_ships():
    """`nodus check --staged` reads it at run time, so it must be in the wheel."""
    from nodus.tooling.staged_readiness import load_register

    data, error = load_register()
    assert error is None, error
    # Every 6.0.0 flip has landed, so `flips` is empty and `landed` holds them.
    assert data.get("landed"), "the register shipped empty"
    for name, entry in data["flips"].items():
        for field in ("issue", "summary", "warns_since", "signal", "why"):
            assert entry.get(field), f"{name} is missing '{field}' in the shipped register"
    for name, entry in data["landed"].items():
        for field in ("issue", "summary", "landed_in", "check", "why_check"):
            assert entry.get(field), f"{name} is missing '{field}' in the shipped register"
    return (f"{len(data['flips'])} staged and {len(data['landed'])} landed flips "
            f"readable from the installed package")


@probe("nodus test no longer advertises flags it does not read")
def probe_test_flags_are_real():
    """#794: --watch, --parallel, --seed and --coverage-per-test were declared,
    printed by --help, and read by nothing."""
    from nodus.cli.commands import flags_for

    with_values, no_values = flags_for("test")
    declared = with_values | no_values
    gone = {"--watch", "--parallel", "--seed", "--coverage-per-test"} & declared
    assert not gone, f"still declared and unread: {sorted(gone)}"
    return "the four unread flags are gone from the surface"


@probe("a directory that is not a project says so, without an errno")
def probe_project_dir_message(repo: Path):
    """#807. The message a user gets for an ordinary mistake."""
    import tempfile

    from nodus.cli.cli import _no_project_here

    with tempfile.TemporaryDirectory() as tmp:
        message = _no_project_here(tmp)
    assert "No Nodus project in" in message, message
    assert "Errno" not in message, f"still leaking a Python errno: {message}"
    del repo
    return "the no-project message is in the CLI's own voice"


@probe("README names the new surface")
def probe_readme_names_512_surface(repo: Path):
    """The README is the permanent PyPI long description (#605, 5.0.1)."""
    text = _release_prose(repo, "5.12.0")
    missing = [
        name for name in ("check --staged", "NODUS_STAGED_FLIP_REPORT")
        if name not in text
    ]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "check --staged and NODUS_STAGED_FLIP_REPORT both appear"


@probe("no stale '5.11.0 is current' claim survives")
def probe_no_stale_5_11_current(repo: Path):
    """The failure this cycle's --versions run exists to catch, asserted from
    the other side: prose that still calls the previous release current."""
    import re

    pattern = re.compile(
        r"5\.11\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.11\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.11.0 current: {', '.join(offenders)}"
    return "no document still calls 5.11.0 the current release"



@probe("copy() is deep, preserves shared structure, and refuses a live handle")
def probe_copy_builtin():
    """#814's three decisions, each of which could have gone the other way."""
    deep = run_nd(
        'fn main() {\n'
        '    let inner = [1i, 2i]\n'
        '    let a = {"x": inner}\n'
        '    let b = copy(a)\n'
        '    b["x"][0] = 99i\n'
        '    print(str(inner[0]))\n'
        '}\nmain()\n'
    )
    assert deep["ok"], f"copy() probe failed to run: {deep.get('error')}"
    assert deep["stdout"].strip() == "1", (
        f"copy() was shallow: the original became {deep['stdout'].strip()}"
    )

    shared = run_nd(
        'fn main() {\n'
        '    let leaf = [1i]\n'
        '    let both = copy([leaf, leaf])\n'
        '    both[0][0] = 7i\n'
        '    print(str(both[1][0]))\n'
        '}\nmain()\n'
    )
    assert shared["ok"], f"shared-structure probe failed: {shared.get('error')}"
    assert shared["stdout"].strip() == "7", (
        "copy() expanded shared structure into two objects; preserving sharing "
        f"is the documented decision, got {shared['stdout'].strip()}"
    )

    refused = run_nd(
        'fn main() {\n    let c = copy({"f": fn() { return 1i }})\n    print("copied")\n}\nmain()\n'
    )
    assert not refused["ok"], "copy() accepted a value holding a function"
    return "deep, structure-sharing, and refuses a function"


@probe("a workflow state cell owns its value")
def probe_state_cell_ownership():
    """#822: a step could change a cell without ever writing to it."""
    result = run_nd(
        'workflow w {\n'
        '    state items = ["seed"]\n'
        '    step a {\n'
        '        let borrowed = items\n'
        '        borrowed = push(borrowed, "smuggled")\n'
        '        return "a"\n'
        '    }\n'
        '}\n'
        'fn main() {\n'
        '    let r = run_workflow(w)\n'
        '    print(str(len(r["state"]["items"])))\n'
        '}\nmain()\n'
    )
    assert result["ok"], f"workflow did not run: {result.get('error')}"
    assert result["stdout"].strip() == "1", (
        "mutating a container read out of a state cell changed the cell; it "
        f"must hand back a copy, got {result['stdout'].strip()} items"
    )
    return "mutating what a step read does not change the cell"


@probe("fs.ensure_dir refuses a path that is a file")
def probe_ensure_dir_refuses_a_file():
    """#845: it returned the path whether or not it made a directory."""
    import tempfile

    work = tempfile.mkdtemp()
    (Path(work) / "clash").write_text("x", encoding="utf-8")
    source = (
        'import "std:fs" as fs\n'
        'fn main() {\n'
        f'    let r = fs.ensure_dir("{work.replace(chr(92), "/")}/clash")\n'
        '    if (type(r) == "error") { print("refused:" + r.kind) }\n'
        '    else { print("reported success") }\n'
        '}\nmain()\n'
    )
    from nodus.runtime.embedding import NodusRuntime
    result = NodusRuntime(timeout_ms=None, max_steps=None,
                          allowed_paths=[work]).run_source(source)
    assert result["ok"], f"ensure_dir probe failed to run: {result.get('error')}"
    assert result["stdout"].strip() == "refused:io_error", (
        f"a file at the target was not refused: {result['stdout'].strip()[:60]}"
    )
    assert (Path(work) / "clash").is_file(), "the file was replaced"
    return "a file at the target is io_error, not a reported success"


@probe("nodus serve confines the filesystem by default")
def probe_serve_filesystem_default():
    """#843: submitted code could read and write anywhere the server could."""
    from nodus.runtime.capability import SANDBOX_DEFAULT
    from nodus.services.server import RuntimeService
    import inspect

    default = inspect.signature(RuntimeService.__init__).parameters["allowed_paths"].default
    assert default is SANDBOX_DEFAULT, (
        "RuntimeService defaults allowed_paths to None again; None reads as "
        "'no restriction configured' and behaves as 'no restriction at all'"
    )
    source = inspect.getsource(RuntimeService._apply_runtime_policies)
    assert "set_path_policy" in source, (
        "the path policy is assigned raw again, which skips normalisation and "
        "made --allow-paths refuse the directory it was given"
    )
    return "sentinel default, and roots installed through the normalising setter"


@probe("README names the 5.13.0 surface")
def probe_readme_names_513_surface(repo: Path):
    """The README is the permanent PyPI long description (#605, 5.0.1)."""
    text = _release_prose(repo, "5.13.0")
    missing = [n for n in ("copy(value)", "ensure_dir", "nodus serve") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "copy(value), ensure_dir and nodus serve all appear"


@probe("no stale '5.12.0 is current' claim survives")
def probe_no_stale_5_12_current(repo: Path):
    """The failure this cycle's --versions run exists to catch, asserted from
    the other side: prose that still calls the previous release current."""
    import re

    pattern = re.compile(
        r"5\.12\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.12\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.12.0 current: {', '.join(offenders)}"
    return "no document still calls 5.12.0 the current release"


# ---------------------------------------------------------------- 5.14.0

@probe("#857: nodus serve takes --time-limit, and a request may lower but not raise it")
def probe_serve_budget():
    """The budget every submitted program runs under was the CLI's 200 ms at
    eight call sites with nothing able to raise it."""
    import os
    import tempfile
    from nodus.cli.commands import flags_for
    from nodus.services.server import RuntimeService

    with_values, _ = flags_for("serve")
    assert "--time-limit" in with_values, "serve does not declare --time-limit"
    slow = (
        "workflow w { step a { let n = 0\n while (n < 300000) { n = n + 1 }\n return n } }"
    )
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="probe514-") as tmp:
        os.chdir(tmp)
        try:
            svc = RuntimeService(timeout_ms=30_000)
            try:
                ok = svc.workflow_run({"code": slow, "filename": "w.nd"})
                assert ok["ok"], f"30 s ceiling still timed out: {ok.get('error')}"
                lowered = svc.workflow_run({"code": slow, "filename": "w.nd", "timeout_ms": 50})
                assert not lowered["ok"] and "timed out" in lowered["error"]["message"], (
                    "a request asking for 50 ms was not held to it"
                )
                bad = svc.workflow_run({"code": slow, "filename": "w.nd", "timeout_ms": "x"})
                assert not bad["ok"] and "timeout_ms must be" in bad["error"]["message"], (
                    "a malformed timeout_ms was accepted"
                )
            finally:
                svc.close()
            capped = RuntimeService(timeout_ms=100)
            try:
                r = capped.workflow_run({"code": slow, "filename": "w.nd", "timeout_ms": 60_000})
                assert not r["ok"], "a request raised the budget above the server's ceiling"
            finally:
                capped.close()
        finally:
            os.chdir(cwd)
    return "ceiling raises, request lowers, cannot raise, malformed refused"


@probe("#862: a step past the budget under a service returns instead of hanging")
def probe_serve_breach_returns():
    """A `while (true)` in a step submitted to nodus serve used to hang the
    request forever -- the deadline's exception escaped the worker thread
    above the accounting that the request thread waited on."""
    import os
    import tempfile
    import threading
    from nodus.services.server import RuntimeService

    cwd = os.getcwd()
    out: dict = {}
    with tempfile.TemporaryDirectory(prefix="probe514-") as tmp:
        os.chdir(tmp)
        try:
            svc = RuntimeService()

            def run():
                out["r"] = svc.workflow_run({
                    "code": "workflow w { step a { while (true) { let x = 1 }\n return 1 } }",
                    "filename": "w.nd",
                })

            t = threading.Thread(target=run, daemon=True)
            t.start()
            t.join(60)
            assert not t.is_alive(), "the request did not return within 60 s: it hung"
            svc.close()
        finally:
            os.chdir(cwd)
    r = out["r"]
    assert not r["ok"] and "Execution timed out" in r["error"]["message"], r.get("error")
    return "returned ok=false, Execution timed out"


@probe("#858: /workflow/run runs a self-running program's flow once")
def probe_workflow_run_single_execution():
    import os
    import tempfile
    from nodus.services.server import RuntimeService

    code = (
        'workflow w { step a { print("step a ran"); return 1i } }\n'
        'let r = run_workflow(w)\n'
        'print("program saw " + r["graph_id"])\n'
    )
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="probe514-") as tmp:
        os.chdir(tmp)
        try:
            svc = RuntimeService()
            try:
                r = svc.workflow_run({"code": code, "filename": "w.nd"})
            finally:
                svc.close()
        finally:
            os.chdir(cwd)
    assert r["ok"], r.get("error")
    assert r["stdout"].count("step a ran") == 1, f"the step ran {r['stdout'].count('step a ran')} times"
    seen = r["stdout"].split("program saw ")[1].strip()
    assert r["graph_id"] == seen, f"response names {r['graph_id']}, the program saw {seen}"
    return "one execution, and the response names the program's own run"


@probe("#856: a nested cross-module fan-out returns every inner result")
def probe_nested_cross_module_fan_out():
    """The judge-panel shape: B.fn -> A.fan_out(B closure) -> A.fan_out again.
    The inner coroutines used to be owned by the wrong VM and dropped."""
    import tempfile
    from pathlib import Path
    from nodus.runtime.embedding import NodusRuntime

    a = """export fn fan_out(items, worker) {
    let n = len(items)
    let bucket = {}
    let tasks = []
    let i = 0
    while (i < n) {
        let idx = i
        let item = items[i]
        list_push(tasks, spawn(coroutine(fn() { bucket[str(idx)] = worker(item) })))
        i = i + 1
    }
    for t in tasks {
        wait(t)
    }
    let results = []
    let k = 0
    while (k < n) {
        list_push(results, bucket[str(k)])
        k = k + 1
    }
    return results
}
"""
    b = """import "./a.nd" as a
export fn nested() {
    return a.fan_out([1, 2], fn(x) { return a.fan_out([10, 20], fn(y) { return x * y }) })
}
"""
    with tempfile.TemporaryDirectory(prefix="probe514-") as tmp:
        d = Path(tmp)
        (d / "a.nd").write_text(a, encoding="utf-8")
        (d / "b.nd").write_text(b, encoding="utf-8")
        (d / "main.nd").write_text('import "./b.nd" as b\nprint(b.nested())\n', encoding="utf-8")
        rt = NodusRuntime(timeout_ms=None, max_steps=None, allowed_paths=[tmp])
        r = rt.run_file(str(d / "main.nd"))
    assert r["ok"], r.get("error")
    assert "[[10.0, 20.0], [20.0, 40.0]]" in r["stdout"], r["stdout"]
    return "[[10, 20], [20, 40]] across two module boundaries"


@probe("#855: the TLS trust store is built once per process")
def probe_shared_trust_store():
    from unittest import mock
    from nodus.builtins import http_module
    from nodus.vm.vm import VM

    assert http_module._HTTPX_AVAILABLE, "httpx is not installed in this venv -- install nodus-lang[http]"
    saved = http_module._ssl_context
    http_module._ssl_context = None
    calls = []
    real = http_module._httpx.create_ssl_context
    try:
        with mock.patch.object(http_module._httpx, "create_ssl_context", lambda: (calls.append(1), real())[1]):
            for _ in range(4):
                http_module._get_or_create_client(VM([], {}))
    finally:
        http_module._ssl_context = saved
    assert len(calls) == 1, f"the CA bundle was loaded {len(calls)} times for 4 VMs"
    return "one build for four VMs"


@probe("#857: workflow run and workflow-run take --time-limit in seconds")
def probe_workflow_run_time_limit_units():
    """The hidden legacy form passed the value through as milliseconds, so
    `--time-limit 30` was a 30 ms budget."""
    import tempfile
    from pathlib import Path

    slow = "workflow w {\n    step a {\n        let n = 0\n        while (n < 300000) { n = n + 1 }\n        return n\n    }\n}\n"
    with tempfile.TemporaryDirectory(prefix="probe514-") as tmp:
        path = Path(tmp) / "w.nd"
        path.write_text(slow, encoding="utf-8")
        # argv[0] is the program name -- see the note on `probe_help_prints`.
        code_new, _ = cli(["nodus", "workflow", "run", str(path), "--time-limit", "30"])
        code_legacy, _ = cli(["nodus", "workflow-run", str(path), "--time-limit", "30"])
        code_default, _ = cli(["nodus", "workflow", "run", str(path)])
    assert code_new == 0, "workflow run --time-limit 30 did not fit a ~1 s step"
    assert code_legacy == 0, "workflow-run --time-limit 30 is still 30 milliseconds"
    assert code_default != 0, "the 200 ms default fit a ~1 s step, so the control proves nothing"
    return "both forms: seconds; the default still times the step out"


@probe("README names the 5.14.0 surface")
def probe_readme_names_514_surface(repo: Path):
    text = _release_prose(repo, "5.14.0")
    missing = [n for n in ("--time-limit", "timeout_ms", "/workflow/run") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "--time-limit, timeout_ms and /workflow/run all appear"


@probe("no stale '5.13.0 is current' claim survives")
def probe_no_stale_5_13_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.13\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.13\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.13.0 current: {', '.join(offenders)}"
    return "no document still calls 5.13.0 the current release"



@probe("5.15.0: a resumed step reaches the host's tool handler")
def probe_resume_reaches_host_tool():
    # The reported symptom: `tool.call` in a resumed step returned an error
    # VALUE that a step could hand back as its result, so the run finished
    # reporting every step complete while the handler was never called.
    from nodus.runtime.embedding import NodusRuntime

    source = (
        'import "std:tool" as tool\n'
        "workflow w {\n"
        '    step a { return workflow_wait("go", "k1", {}) }\n'
        "    step b after a {\n"
        '        let r = tool.call("host.echo", {"x": "hi"})\n'
        '        return {"kind": type(r)}\n'
        "    }\n"
        "}\n"
    )
    calls: list = []

    def runtime():
        rt = NodusRuntime(timeout_ms=None, max_steps=None)
        rt.tool_registry.register({
            "name": "host.echo", "description": "echo", "schema": {},
            "handler": lambda args: calls.append(args) or {"echo": args},
        })
        return rt

    started = runtime()
    out = started.run_source(source + (
        'fn main() {\n'
        '    let r = run_workflow(w)\n'
        '    let g = r["graph_id"]\n'
        '    print("GID=\\(g)")\n'
        "}\n"
    ))
    assert out.get("ok"), f"park failed: {out.get('error')}"
    graph_id = (out.get("stdout") or "").split("GID=")[1].split()[0]

    resumer = runtime()
    resumer.run_source(source)
    vm = resumer._get_active_vm()
    result = resumer._to_host_value(
        vm.builtin_resume_workflow(graph_id, None, {"ok": True}))
    kind = result["steps"]["b"]["kind"]
    assert kind == "record", f"tool.call in a resumed step returned {kind!r}"
    assert len(calls) == 1, f"the host handler ran {len(calls)} times, expected 1"
    return "the resumed step's tool.call reached the handler and returned a record"


@probe("5.15.0: a parked run older than the store's scan bound is still findable")
def probe_parked_run_survives_age_bound():
    import tempfile
    import time as _time

    from nodus_lang_workflow.store import LocalWorkflowStore

    with tempfile.TemporaryDirectory() as root:
        store = LocalWorkflowStore(root=root)
        store.create_run(run_id="parked", graph_id="parked",
                         workflow_name="demo", execution_kind="workflow")
        record = store.get_run("parked")
        record.status = "waiting"
        store.restore_run(record)
        old = _time.time() - 40 * 86400
        os.utime(store._run_path("parked"), (old, old))

        listed = {r.run_id for r in store.list_runs()}
        assert "parked" in listed, "a waiting run aged out of list_runs"
        sweepable = {r.run_id for r in store.list_rehydratable_runs()}
        assert "parked" in sweepable, "a waiting run aged out of the adoption sweep"
        assert "parked" in {r.run_id for r in store.list_all_runs()}
    return "a 40-day-old waiting run is listed, sweepable and migratable"


@probe("5.15.0: a resume inherits the caller's bounds")
def probe_resume_inherits_bounds():
    from nodus.runtime.embedding import NodusRuntime
    from nodus.vm.vm import VM

    source = (
        "workflow w {\n"
        '    step a { return workflow_wait("go", "k1", {}) }\n'
        '    step b after a { return {"ok": true} }\n'
        "}\n"
    )
    rt = NodusRuntime(timeout_ms=None, max_steps=None)
    out = rt.run_source(source + (
        'fn main() {\n'
        '    let r = run_workflow(w)\n'
        '    let g = r["graph_id"]\n'
        '    print("GID=\\(g)")\n'
        "}\n"
    ))
    assert out.get("ok"), f"park failed: {out.get('error')}"
    graph_id = (out.get("stdout") or "").split("GID=")[1].split()[0]

    parent = NodusRuntime(timeout_ms=None, max_steps=None)
    parent.run_source(source)
    vm = parent._get_active_vm()
    vm.max_steps = 1_000_000
    vm.deadline = 1e18
    vm.max_frames = 4321
    vm.max_memory_bytes = 999_999_999
    child = vm._resume_target_vm(graph_id)
    assert child is not vm, "expected a derived VM for this case"

    assert child.deadline == 1e18, "the caller's deadline was not inherited"
    assert child.max_frames == 4321, (
        f"the frame cap reverted to {child.max_frames} (default is "
        f"{VM([], {}).max_frames})"
    )
    assert child.max_memory_bytes == 999_999_999, "the memory ceiling was dropped"
    assert child.max_steps == 1_000_000 - vm.instructions_executed, (
        f"the step budget is {child.max_steps}, not the caller's remainder"
    )
    return "deadline, frame cap and memory ceiling carried; steps are the remainder"


@probe("5.15.0: the terminal record cap can see the records it deletes")
def probe_terminal_cap_sees_aged_records():
    import tempfile
    import time as _time

    from nodus_lang_workflow.store import LocalWorkflowStore

    with tempfile.TemporaryDirectory() as root:
        store = LocalWorkflowStore(root=root, max_terminal_runs=2)
        for i in range(6):
            rid = f"r{i}"
            store.create_run(run_id=rid, graph_id=rid, workflow_name="demo",
                             execution_kind="workflow")
            rec = store.get_run(rid)
            rec.status = "completed"
            store.restore_run(rec)
            store.save_run(store.get_run(rid))
        # Aged only now: `save_run` rewrites the file and would reset the mtime.
        old = _time.time() - 40 * 86400
        runs_dir = os.path.join(root, "runs")
        for name in os.listdir(runs_dir):
            os.utime(os.path.join(runs_dir, name), (old, old))
        # A fresh record triggers the prune without un-ageing the six.
        store.create_run(run_id="trigger", graph_id="trigger",
                         workflow_name="demo", execution_kind="workflow")
        rec = store.get_run("trigger")
        rec.status = "completed"
        store.restore_run(rec)
        store.save_run(store.get_run("trigger"))

        remaining = [n for n in os.listdir(runs_dir) if n.endswith(".json")]
        assert len(remaining) == 2, (
            f"max_terminal_runs=2 left {len(remaining)} files: {sorted(remaining)}"
        )
    return "a cap of 2 leaves 2 files, aged records included"


@probe("README names the 5.15.0 surface")
def probe_readme_names_515_surface(repo: Path):
    text = _release_prose(repo, "5.15.0")
    missing = [
        n for n in ("tool registry", "@exactly_once", "agent registry",
                    "workflow_wait", "nodus workflow")
        if n not in text
    ]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the resume-boundary surface appears in the README"


@probe("README names the 5.15.1 surface")
def probe_readme_names_5151_surface(repo: Path):
    text = _release_prose(repo, "5.15.1")
    missing = [
        n for n in ("run-state", "state_paths", "/restore", "tomli", "3.10")
        if n not in text
    ]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the path-traversal / 3.10-floor surface appears in the README"


@probe("no stale '5.15.0 is current' claim survives")
def probe_no_stale_5_15_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.15\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.15\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.15.0 current: {', '.join(offenders)}"
    return "no document still calls 5.15.0 the current release"


# --- 5.16.0 ---------------------------------------------------------------

# A child process running the *installed* nodus (the probe's own interpreter,
# from a temp CWD, so the repo shim cannot shadow it). `os._exit` is a real
# process death: no finally, no flush, no claim release.
_DURABLE_CHILD = r'''
import os, sys
from nodus.runtime.embedding import NodusRuntime
from nodus_lang_workflow.runner import WorkflowFrameworkRunner, configure_default_workflow_runner
from nodus_lang_workflow.store import SQLiteWorkflowStore
configure_default_workflow_runner(runner=WorkflowFrameworkRunner(
    SQLiteWorkflowStore(os.environ["DURABLE_DB"], claim_ttl_ms=200.0)))

def maybe_crash():
    if os.environ.get("CRASH") == "1":
        os._exit(3)

def note(line):
    with open(os.environ["DURABLE_LOG"], "a", encoding="utf-8") as fh:
        fh.write(line + "\n")

rt = NodusRuntime(timeout_ms=None, max_steps=None)
rt.register_function("maybe_crash", maybe_crash)
rt.register_function("note", note)
result = rt.run_source(sys.stdin.read())
sys.exit(0 if result.get("ok") else 1)
'''

_DURABLE_PROGRAM = """
fn worker(job) {
    note("start")
    let total = 10i
    checkpoint "fetched"
    note("after fetched, total=\\(total)")
    maybe_crash()
    total += 5i
    checkpoint "uploaded"
    note("finished, total=\\(total)")
    return total
}
durable_spawn("probe-job", worker, ["probe-job"])
run_loop()
"""


@probe("5.16.0: a durable coroutine resumes at its last checkpoint after a real crash")
def probe_durable_resume_after_crash():
    import os
    import subprocess
    import tempfile
    import time as _time

    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        log = tmp / "log.txt"
        base = dict(os.environ, DURABLE_DB=str(tmp / "runs.db"), DURABLE_LOG=str(log))
        base.pop("CRASH", None)

        def run(crash: bool) -> int:
            env = dict(base, CRASH="1") if crash else base
            proc = subprocess.run([sys.executable, "-c", _DURABLE_CHILD],
                                  input=_DURABLE_PROGRAM, cwd=raw, env=env,
                                  capture_output=True, text=True, timeout=120)
            assert proc.returncode in (0, 3), f"child failed: {proc.stderr[-800:]}"
            return proc.returncode

        assert run(crash=True) == 3, "the crashing run did not die"
        _time.sleep(0.5)  # the dead process's 200 ms claim must lapse
        assert run(crash=False) == 0, "the resuming run failed"
        lines = log.read_text(encoding="utf-8").splitlines()
        assert lines.count("start") == 1, f"work before the checkpoint ran again: {lines}"
        assert lines[-1] == "finished, total=15", f"resumed with the wrong state: {lines}"
        run(crash=False)
        assert len(log.read_text(encoding="utf-8").splitlines()) == len(lines), (
            "a finished key ran again"
        )
    return "killed between checkpoints; resumed at `fetched` with total=10; a finished key is a no-op"


@probe("5.16.0: durable_spawn refuses a store whose claims are not cross-process")
def probe_durable_refuses_local_store():
    import os
    import subprocess
    import tempfile

    env = dict(os.environ)
    # The JSON store is no longer the default (#797), so choose it.
    env["NODUS_WORKFLOW_STORE_BACKEND"] = "local"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as raw:
        (Path(raw) / "d.nd").write_text(
            'fn w() { checkpoint "a"; return 1i }\ndurable_spawn("k", w, [])\nrun_loop()\n',
            encoding="utf-8")
        proc = subprocess.run([sys.executable, "-m", "nodus", "run", "d.nd"], cwd=raw,
                              env=env, capture_output=True, text=True, timeout=120)
        env.pop("NODUS_WORKFLOW_STORE_BACKEND")
        default = subprocess.run([sys.executable, "-m", "nodus", "run", "d.nd"], cwd=raw,
                                 env=env, capture_output=True, text=True, timeout=120)
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, "the JSON store was accepted"
    assert "NODUS_WORKFLOW_STORE_BACKEND=sqlite" in out, f"the refusal names no fix: {out[-400:]}"
    assert default.returncode == 0, f"the default store refused: {default.stderr[-400:]}"
    return "the JSON store is refused, naming the fix; the 6.0.0 default store is accepted"


@probe("5.16.0: checkpoint where it records nothing names durable_spawn")
def probe_checkpoint_outside_names_durable():
    inside_fn = run_nd('fn f() {\n    checkpoint "a"\n    return 1i\n}\nf()\n')
    assert not inside_fn.get("ok"), "a stray checkpoint in a function succeeded"
    message = str(inside_fn.get("error"))
    assert "durable_spawn" in message, f"no way forward named: {message}"
    top = run_nd('checkpoint "a"\n')
    assert not top.get("ok"), "a module-level checkpoint was accepted"
    assert "module level" in str(top.get("error")), f"unexpected error: {top.get('error')}"
    callable_name = run_nd('fn checkpoint(x) { return x }\nprint(checkpoint("ok"))\n')
    assert callable_name.get("ok"), f"`checkpoint` became reserved: {callable_name.get('error')}"
    return "function: run-time error naming durable_spawn; module: syntax error; the name is not reserved"


@probe("5.16.0: a failed `nodus workflow resume` exits 1 (#920)")
def probe_failed_resume_exits_1():
    import json
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        proc = subprocess.run([sys.executable, "-m", "nodus", "workflow", "resume", "g_nope"],
                              cwd=raw, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 1, f"exit {proc.returncode}: {proc.stdout[-300:]}"
    assert json.loads(proc.stdout)["ok"] is False, "the answer is no longer printed"
    return "exit 1, and the runner's answer is still printed"


@probe("README names the 5.16.0 surface")
def probe_readme_names_516_surface(repo: Path):
    text = _release_prose(repo, "5.16.0")
    missing = [
        n for n in ("durable_spawn", "at-least-once between checkpoints",
                    "NODUS_WORKFLOW_STORE_BACKEND=sqlite", "StagedFlipWarning",
                    "nodus workflow cancel --key", "Experimental")
        if n not in text
    ]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the durable-coroutine surface appears in the README"


@probe("no stale '5.15.1 is current' claim survives")
def probe_no_stale_5_15_1_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.15\.1[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.15\.1"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.15.1 current: {', '.join(offenders)}"
    return "no document still calls 5.15.1 the current release"


# --- 5.17.0 ---------------------------------------------------------------

_COMPILE_PROGRAM = (
    'import "std:strings" as s\n'
    "fn total(xs) {\n    let t = 0i\n    for x in xs { t = t + x * 2i % 7i }\n    return t\n}\n"
    "fn apply(f, xs) {\n    let out = []\n    for x in xs { push(out, f(x)) }\n    return out\n}\n"
    "fn main() {\n    let k = 3i\n    print(total(range(0i, 200i)))\n"
    "    print(apply(fn(x) { return x + k }, [1i, 2i]))\n    print(s.upper(\"done\"))\n}\nmain()\n"
)


@probe("5.17.0: compile_functions=True runs the same program the same way, compiled")
def probe_compile_matches_interpreted():
    from nodus.runtime.embedding import NodusRuntime

    seen = []
    for compiled in (False, True):
        rt = NodusRuntime(timeout_ms=None, max_steps=None, compile_functions=compiled)
        result = rt.run_source(_COMPILE_PROGRAM, filename="<probe>")
        assert result.get("ok"), f"compiled={compiled}: {result.get('error')}"
        state = rt.active_vm()._pycompile
        seen.append((result.get("stdout"), rt.get_execution_stats()["instructions_executed"],
                     state.compiled_count if state is not None else 0))
    (out0, steps0, n0), (out1, steps1, n1) = seen
    assert n0 == 0, "compiled with the switch off"
    assert n1 > 0, "nothing compiled with the switch on"
    assert out1 == out0, f"output differs: {out0!r} vs {out1!r}"
    assert steps1 == steps0, f"instruction counts differ: {steps0} vs {steps1}"
    return f"{n1} function(s) compiled; same output and {steps0} instructions both ways"


@probe("5.17.0: `nodus run --compile` is accepted and runs the program")
def probe_run_compile_flag():
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        (Path(raw) / "c.nd").write_text("fn f(x) { return x + 1i }\nprint(f(41i))\n", encoding="utf-8")
        proc = subprocess.run([sys.executable, "-m", "nodus", "run", "--compile", "c.nd"],
                              cwd=raw, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, f"exit {proc.returncode}: {proc.stderr[-400:]}"
    assert proc.stdout.strip() == "42", f"unexpected output: {proc.stdout!r}"
    return "exit 0, prints 42"


@probe("5.17.0: substring, str_span and str_span_until work, and a user fn can shadow each")
def probe_string_builtins():
    result = run_nd('print(substring("hello", 1i, 3i))\nprint(str_span("aab", 0i, "a"))\n'
                    'print(str_span_until("ab;c", 0i, ";"))\n')
    assert result.get("ok"), result.get("error")
    assert result["stdout"] == "el\n2\n2\n", f"unexpected output: {result['stdout']!r}"
    shadowed = run_nd('fn substring(a, b, c) { return "mine" }\nfn str_span(a, b, c) { return "mine" }\n'
                      'fn str_span_until(a, b, c) { return "mine" }\n'
                      'print(substring("x", 0i, 1i))\nprint(str_span("x", 0i, "x"))\n'
                      'print(str_span_until("x", 0i, "x"))\n')
    assert shadowed.get("ok"), shadowed.get("error")
    assert shadowed["stdout"] == "mine\nmine\nmine\n", f"a builtin won: {shadowed['stdout']!r}"
    return "el / 2 / 2, and all three are shadowable"


@probe("5.17.0: code in an imported module runs within the caller's step limit")
def probe_module_code_is_bounded():
    from nodus.runtime.embedding import NodusRuntime

    rt = NodusRuntime(max_steps=1000, timeout_ms=None)
    # A loop in the stdlib. This was `strings.repeat` until #992 made it one step.
    result = rt.run_source('import "std:collections" as c\nprint(c.list_sum([1i] * 200000i))\n',
                           filename="<probe>")
    assert not result.get("ok"), "the stdlib loop ran past max_steps=1000"
    assert result["error"].get("kind") == "sandbox" or "step" in str(result["error"]).lower(), (
        f"stopped for another reason: {result['error']}")
    steps = rt.get_execution_stats()["instructions_executed"]
    assert steps > 1000, f"only {steps} instructions were counted"
    return f"stopped at the limit with {steps} instructions counted"


@probe("5.17.0: a loop of module calls reuses one child VM (#987)")
def probe_module_calls_reuse_a_vm():
    from nodus.runtime import module as module_runtime

    built = []
    real = module_runtime.ChildVMPool.adopt

    def counting(pool, vm):
        built.append(vm)
        return real(pool, vm)
    module_runtime.ChildVMPool.adopt = counting
    try:
        result = run_nd('import "std:strings" as s\nlet i = 0i\nlet n = 0i\n'
                        'while (i < 50i) {\n    if (s.starts_with("apple", "a")) { n = n + 1i }\n    i = i + 1i\n}\n'
                        "print(n)\n")
    finally:
        module_runtime.ChildVMPool.adopt = real
    assert result.get("ok"), result.get("error")
    assert result["stdout"] == "50\n", f"unexpected output: {result['stdout']!r}"
    assert len(built) == 1, f"{len(built)} child VMs built for 50 calls"
    return "50 calls, 1 child VM built"


@probe("5.17.0: `let` is lexical (#957)")
def probe_let_is_lexical():
    result = run_nd("fn f(x) {\n    let x = x + 1i\n    return x\n}\nprint(f(1i))\n"
                    "fn g() {\n    let v = 1i\n    if (true) {\n        let w = v\n        let v = 5i\n"
                    "        return w + v\n    }\n    return 0i\n}\nprint(g())\n"
                    "fn h() {\n    let fact = fn(n) { if (n <= 1i) { return 1i }\n return n * fact(n - 1i) }\n"
                    "    return fact(5i)\n}\nprint(h())\n")
    assert result.get("ok"), result.get("error")
    assert result["stdout"] == "2\n6\n120\n", f"unexpected output: {result['stdout']!r}"
    return "a shadowing let reads the parameter, an earlier read sees the outer value, a let-bound fn recurses"


@probe("5.17.0: BYTECODE_VERSION is 5, and `nodus stability` says so")
def probe_bytecode_version_5():
    from nodus.runtime import NODUS_BYTECODE_VERSION

    assert NODUS_BYTECODE_VERSION == 5, f"NODUS_BYTECODE_VERSION is {NODUS_BYTECODE_VERSION}"
    code, out = cli(["nodus", "stability"])
    assert "BYTECODE_VERSION=5" in out, f"`nodus stability` does not say 5: {out[-400:]}"
    return "5 in the package and in `nodus stability`"


@probe("prose: no current document says the bytecode is 4 or the set frozen at 49")
def probe_no_stale_bytecode_claim(repo: Path):
    # The phrasings #969 left behind in present tense. Dated history ("v4.0.0:
    # BYTECODE_VERSION 4") is true and is not matched.
    stale = ("is still 4", "BYTECODE_VERSION=4, frozen", "frozen at **49**",
             "49-opcode instruction set has been frozen", "Bytecode version is 4",
             "**49 active opcodes**", "(`BYTECODE_VERSION = 4`, frozen)",
             "The bytecode version is `BYTECODE_VERSION = 4`")
    offenders = []
    roots = [repo / n for n in ("README.md", "llms.txt", "llms-full.txt", "skills")]
    roots += [repo / "docs" / d for d in ("governance", "language", "runtime", "guide")]
    for root in roots:
        files = [root] if root.is_file() else sorted(root.rglob("*")) if root.is_dir() else []
        for path in files:
            if path.suffix not in (".md", ".txt", ".skill") or not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            offenders += [f"{path.relative_to(repo)}: {s!r}" for s in stale if s in text]
    assert not offenders, "; ".join(offenders)
    return "none of the stale bytecode phrasings remains"


@probe("README names the 5.17.0 surface")
def probe_readme_names_517_surface(repo: Path):
    text = _release_prose(repo, "5.17.0")
    # The opt-in switches (`--compile`, `compile_functions=True`) left the README
    # when 5.19.0 made compiling the default; the feature itself is still named.
    missing = [n for n in ("5.17.0", "compiling hot functions to Python", "substring",
                           "str_span", "lexical") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 5.17.0 surface appears in the README"


@probe("no stale '5.16.0 is current' claim survives")
def probe_no_stale_5_16_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.16\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.16\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.16.0 current: {', '.join(offenders)}"
    return "no document still calls 5.16.0 the current release"


# --- 5.18.0 ---------------------------------------------------------------


@probe("5.18.0: max_memory_mb stops a run that ends within one sampling interval (#999)")
def probe_memory_ceiling_checked_on_exit():
    import gc

    from nodus.runtime.embedding import NodusRuntime
    from nodus.runtime.memory import memory_metering_available

    if not memory_metering_available():
        return "SKIP: max_memory_mb is not enforceable on this platform"
    gc.collect()
    rt = NodusRuntime(max_memory_mb=16, timeout_ms=None, max_steps=None)
    # One allocation and the end of the program: a few instructions, far fewer
    # than the 256 between samples. Before #999 this returned ok=True.
    result = rt.run_source('let x = "a" * 64000000i\nprint(len(x))\n', filename="<probe>")
    assert not result.get("ok"), f"ran past a 16 MB ceiling: {result.get('stdout')!r}"
    error = result.get("error") or {}
    assert error.get("kind") == "sandbox", f"stopped for another reason: {error}"
    assert "Memory limit exceeded" in error.get("message", ""), error
    return "64 MB against a 16 MB ceiling: refused, kind sandbox"


@probe("5.18.0: an allocation Python cannot satisfy says 'Out of memory' (#999)")
def probe_out_of_memory_message():
    result = run_nd('let x = "a" * 100000000000000i\n')
    assert not result.get("ok"), "an impossible allocation succeeded"
    message = (result.get("error") or {}).get("message", "")
    assert "Out of memory" in message, f"message was {message!r}"
    return "the runtime error names the cause"


@probe("5.18.0: strings.join and strings.repeat cost the same steps at any length (#998, #992)")
def probe_join_and_repeat_are_linear():
    from nodus.runtime.embedding import NodusRuntime

    # The loops they replaced took about 25 instructions per item and 13 per copy.
    rt = NodusRuntime(max_steps=500, timeout_ms=None)
    result = rt.run_source('import "std:strings" as s\n'
                           'print(len(s.join(["ab"] * 100000i, ",")))\n'
                           'print(len(s.repeat("ab", 100000i)))\n', filename="<probe>")
    assert result.get("ok"), result.get("error")
    assert result["stdout"] == "299999\n200000\n", f"unexpected output: {result['stdout']!r}"
    steps = rt.get_execution_stats()["instructions_executed"]
    return f"100,000 items and 100,000 copies in {steps} instructions"


@probe("5.18.0: str_join works, keeps join's results, and a user fn can shadow it")
def probe_str_join_builtin():
    result = run_nd('import "std:strings" as s\nprint(str_join(["a", 1i, true], "-"))\n'
                    'print(s.join("abc", ","))\nprint(s.join(["x"], nil))\n')
    assert result.get("ok"), result.get("error")
    assert result["stdout"] == "a-1-true\na,b,c\nx\n", f"unexpected output: {result['stdout']!r}"
    shadowed = run_nd('fn str_join(a, b) { return "mine" }\nprint(str_join([1i], ","))\n')
    assert shadowed.get("ok"), shadowed.get("error")
    assert shadowed["stdout"] == "mine\n", f"the builtin won: {shadowed['stdout']!r}"
    return "a-1-true / a,b,c / x, and shadowable"


@probe("5.18.0: `nodus dis` prints non-ASCII to a cp1252 stdout instead of crashing (#975)")
def probe_dis_survives_narrow_stdout():
    import os
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        (Path(raw) / "a.nd").write_text('print("→")\n', encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        proc = subprocess.run([sys.executable, "-m", "nodus", "dis", "a.nd"],
                              cwd=raw, capture_output=True, env=env, timeout=120)
    assert proc.returncode == 0, f"exit {proc.returncode}: {proc.stderr[-400:]!r}"
    assert "→".encode("utf-8") in proc.stdout, "the arrow is not in the output"
    return "exit 0, the arrow written as UTF-8"


@probe("README names the 5.18.0 surface")
def probe_readme_names_518_surface(repo: Path):
    text = _release_prose(repo, "5.18.0")
    missing = [n for n in ("5.18.0", "max_memory_mb", "str_join") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 5.18.0 surface appears in the README"


@probe("no stale '5.17.0 is current' claim survives")
def probe_no_stale_5_17_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.17\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.17\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.17.0 current: {', '.join(offenders)}"
    return "no document still calls 5.17.0 the current release"


# --- 5.19.0 ---------------------------------------------------------------

_HOT = "fn total(n) {\n    let t = 0i\n    for x in range(0i, n) { t = t + x }\n    return t\n}\nprint(total(100i))\n"


def _compiled_run(env: str | None, **kwargs):
    import os
    from unittest import mock

    from nodus.runtime.embedding import NodusRuntime

    with mock.patch.dict(os.environ, {"NODUS_COMPILE_FUNCTIONS": env or ""}):
        rt = NodusRuntime(timeout_ms=None, max_steps=None, **kwargs)
        result = rt.run_source(_HOT, filename="<probe>")
    assert result.get("ok"), result.get("error")
    state = rt.active_vm()._pycompile
    return (result["stdout"], rt.get_execution_stats()["instructions_executed"],
            state.compiled_count if state is not None else 0)


@probe("5.19.0: NodusRuntime compiles hot functions by default, and the results do not change (#976)")
def probe_compiles_by_default():
    on, off = _compiled_run(None), _compiled_run(None, compile_functions=False)
    assert on[2] == 1, f"{on[2]} functions compiled by default"
    assert off[2] == 0, "compile_functions=False still compiled"
    assert on[:2] == off[:2], f"output or steps differ: {on[:2]} vs {off[:2]}"
    return f"1 function compiled by default, 0 with False; same output and {on[1]} steps"


@probe("5.19.0: NODUS_COMPILE_FUNCTIONS=0 turns it off whatever the code asks (#976)")
def probe_environment_turns_it_off():
    for value in ("0", "off", "a typo"):
        n = _compiled_run(value, compile_functions=True)[2]
        assert n == 0, f"NODUS_COMPILE_FUNCTIONS={value!r} left {n} compiled"
    assert _compiled_run("1", compile_functions=False)[2] == 1, "=1 did not override False"
    return "0, off and a typo all turn it off; 1 overrides False"


@probe("5.19.0: `nodus run --no-compile` runs; --compile with --no-compile is refused (#976)")
def probe_no_compile_flag():
    import os
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        path = os.path.join(raw, "p.nd")
        Path(path).write_text(_HOT, encoding="utf-8")
        code, out = cli(["nodus", "run", "--no-compile", path])
        assert code == 0 and out.strip() == "4950", f"--no-compile: exit {code}, {out!r}"
        code, _ = cli(["nodus", "run", "--compile", "--no-compile", path])
        assert code == 2, f"the contradiction exited {code}"
    return "--no-compile prints 4950; both flags exit 2"


@probe("5.19.0: the memory-limit error quotes the limit the host set (#1004)")
def probe_memory_message_quotes_the_limit():
    import gc

    from nodus.runtime.embedding import NodusRuntime
    from nodus.runtime.memory import memory_metering_available

    if not memory_metering_available():
        return "SKIP: max_memory_mb is not enforceable on this platform"
    gc.collect()
    result = NodusRuntime(max_memory_mb=16, timeout_ms=None, max_steps=None).run_source(
        'let x = "a" * 64000000i\nprint(len(x))\n', filename="<probe>")
    message = (result.get("error") or {}).get("message", "")
    assert "past its 16 MB limit" in message and "MB resident" in message, message
    return message


@probe("5.19.0: without the optimizer, functions with parameters still compile (#1007)")
def probe_no_opt_compiles():
    from nodus.runtime.embedding import NodusRuntime

    counts = []
    for optimize in (True, False):
        rt = NodusRuntime(timeout_ms=None, max_steps=None, compile_functions=True)
        result = rt.run_source(_HOT, filename="<probe>", optimize=optimize)
        assert result.get("ok"), result.get("error")
        counts.append(rt.active_vm()._pycompile.compiled_count)
    assert counts == [1, 1], f"compiled with/without the optimizer: {counts}"
    return "the same function compiles with and without the optimizer"


@probe("5.19.0: the three fused instructions are documented as stable (#969)")
def probe_fused_opcodes_stable(repo: Path):
    text = (repo / "docs" / "runtime" / "BYTECODE_REFERENCE.md").read_text(encoding="utf-8")
    assert "52 of them stable and 0 provisional" in text, "the header still counts provisional opcodes"
    assert "- Stability: provisional" not in text, "an entry is still marked provisional"
    return "52 stable, 0 provisional"


@probe("README names the 5.19.0 surface")
def probe_readme_names_519_surface(repo: Path):
    text = _release_prose(repo, "5.19.0")
    missing = [n for n in ("5.19.0", "--no-compile", "NODUS_COMPILE_FUNCTIONS=0",
                           "compile_functions=False") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 5.19.0 surface appears in the README"


@probe("no stale '5.18.0 is current' claim survives")
def probe_no_stale_5_18_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.18\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.18\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.18.0 current: {', '.join(offenders)}"
    return "no document still calls 5.18.0 the current release"


# --- 5.20.0 ---------------------------------------------------------------


@probe("5.20.0: the shared runner behind `nodus test` and the tools layer compiles by default (#976)")
def probe_runner_compiles_by_default():
    import os
    from unittest import mock

    from nodus.tooling.runner import run_source

    seen = []
    for env in ("", "0"):
        with mock.patch.dict(os.environ, {"NODUS_COMPILE_FUNCTIONS": env}):
            result, vm = run_source(_HOT, filename=None, max_steps=None, timeout_ms=None)
        assert result.get("ok"), result
        seen.append((vm._pycompile is not None, result.get("stdout")))
    assert seen[0][0] and not seen[1][0], f"compiled by default / with =0: {seen}"
    assert seen[0][1] == seen[1][1], f"output differs: {seen}"
    return "compiled by default, interpreted with NODUS_COMPILE_FUNCTIONS=0, same output"


@probe("5.20.0: `nodus serve` compiles by default (#976)")
def probe_serve_compiles_by_default():
    import os
    import tempfile

    from nodus.services.server import RuntimeService

    with tempfile.TemporaryDirectory() as directory:
        cwd = os.getcwd()
        os.chdir(directory)
        service = RuntimeService()
        try:
            result = service.execute({"code": _HOT})
            vm = service.last_vm
        finally:
            service.close()
            os.chdir(cwd)
    assert result.get("ok"), result
    assert vm._pycompile is not None, "the service's VM did not compile"
    return "the service's VM has compilation on"


@probe("5.20.0: `nodus test --coverage` counts the lines of the module under test (#1015)")
def probe_coverage_counts_lines():
    import json
    import os
    import tempfile

    with tempfile.TemporaryDirectory() as raw:
        Path(raw, "calc.nd").write_text(
            "export fn add(a, b) {\n    let t = a + b\n    return t\n}\n\n"
            "export fn unused(x) {\n    let y = x * 2i\n    return y\n}\n",
            encoding="utf-8")
        test_path = os.path.join(raw, "calc_test.nd")
        Path(test_path).write_text(
            'import "std:test" as test\nimport "./calc.nd" as calc\n'
            'test.suite("s", fn() {\n    test.case("c", fn() {\n'
            '        test.assert_eq(calc.add(1i, 2i), 3i, "sum")\n    })\n})\n',
            encoding="utf-8")
        out_dir = os.path.join(raw, "cov")
        code, _ = cli(["nodus", "test", "--coverage", "--coverage-output", out_dir, test_path])
        assert code == 0, f"nodus test exited {code}"
        report = json.loads(Path(out_dir, "coverage.json").read_text(encoding="utf-8"))
    files = {os.path.basename(p): info for p, info in report["files"].items()}
    assert list(files) == ["calc.nd"], f"files in the report: {list(files)}"
    calc = files["calc.nd"]
    covered = {int(k) for k in calc["covered_lines"]}
    assert {2, 3} <= covered, f"covered: {sorted(covered)}"
    # Line 7, the uncalled function's body. Its `return y` (line 8) may have no
    # instruction of its own once the optimizer folds the store and return.
    assert 7 in calc["uncovered_lines"], f"uncovered: {calc['uncovered_lines']}"
    s = report["summary"]
    return f"{s['total_covered_lines']}/{s['total_executable_lines']} lines, {s['overall_coverage_pct']}%"


@probe("README names the 5.20.0 surface")
def probe_readme_names_520_surface(repo: Path):
    text = _release_prose(repo, "5.20.0")
    missing = [n for n in ("5.20.0", "nodus serve", "nodus test --coverage") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 5.20.0 surface appears in the README"


@probe("no stale '5.19.0 is current' claim survives")
def probe_no_stale_5_19_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.19\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.19\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.19.0 current: {', '.join(offenders)}"
    return "no document still calls 5.19.0 the current release"


# --- 5.21.0 ---------------------------------------------------------------


@probe("6.0.0: run_loop() from library code is refused, naming wait(task); the entry file's is not (#1021)")
def probe_library_run_loop_warns():
    import tempfile

    from nodus.runtime.embedding import NodusRuntime

    lib = "export fn drive() {\n    run_loop()\n    return 1\n}\n"
    with tempfile.TemporaryDirectory() as raw:
        Path(raw, "nodus.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
        Path(raw, "lib.nd").write_text(lib, encoding="utf-8")
        own = Path(raw, "own.nd")
        own.write_text('import "./lib.nd" as lib\nrun_loop()\n'
                       "spawn(coroutine(fn() { run_loop() }))\nrun_loop()\n", encoding="utf-8")
        allowed = NodusRuntime(project_root=raw).run_file(str(own))
        main = Path(raw, "main.nd")
        main.write_text('import "./lib.nd" as lib\nlib.drive()\n', encoding="utf-8")
        refused = NodusRuntime(project_root=raw).run_file(str(main))
    assert allowed.get("ok"), allowed.get("error")
    assert not refused.get("ok"), "a library's run_loop() ran"
    message = (refused.get("error") or {}).get("message", "")
    assert "run_loop() was called from library code" in message, message
    assert "lib.nd:2:" in message and "wait(task)" in message, message
    return "the entry file's three calls run; the library's is refused at lib.nd:2"


@probe("5.21.0: std:async.parallel keeps its contract and does not warn (#1021)")
def probe_parallel_keeps_contract():
    import warnings

    from nodus.support.staging import StagedFlipWarning

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = run_nd(
            'import "std:async" as async\n'
            'let r = async.parallel([fn() { print("a") }, fn() { throw "boom" }, fn() { print("c") }])\n'
            'print("r=\\(r)")\n')
    out = (result.get("stdout") or "").split()
    assert result.get("ok"), result.get("errors")
    assert out == ["a", "c", "r=nil"], f"stdout: {out}"
    staged = [w for w in caught if issubclass(w.category, StagedFlipWarning)]
    assert not staged, [str(w.message) for w in staged]
    return "every task ran, the failure did not stop the rest, nil came back, no warning"


@probe("5.21.0: `nodus check --staged` scans the files the entry imports (#1022)")
def probe_staged_scans_imports():
    import subprocess
    import tempfile

    # The import list `--staged` walks is the one plain `nodus check` walks for
    # landed flips. A library run_loop() is a landed flip whose check is exact,
    # so it is the evidence that the imported file's contents are read.
    lib = "export fn drive() {\n    run_loop()\n    return 1\n}\n"
    with tempfile.TemporaryDirectory() as raw:
        Path(raw, "nodus.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")
        Path(raw, "lib.nd").write_text(lib, encoding="utf-8")
        main = Path(raw, "main.nd")
        main.write_text('import "./lib.nd" as lib\nprint(1)\n', encoding="utf-8")
        code, out = cli(["nodus", "check", "--staged", str(main)])
        plain = subprocess.run([sys.executable, "-m", "nodus", "check", str(main)],
                               cwd=raw, capture_output=True, text=True, timeout=120)
    assert code == 0, f"exited {code}: {out}"
    assert "and 1 file(s) it imports" in out, out
    assert plain.returncode == 1, plain.stdout + plain.stderr
    assert "lib.nd:2:5: error: run_loop()" in plain.stderr, plain.stderr
    return "the imported file is walked, and its contents are checked"


@probe("5.21.0: the register stages seven flips for 6.0.0, library-run-loop among them (#1021)")
def probe_seven_flips_registered():
    import json

    import nodus

    register = Path(nodus.__file__).parent / "support" / "staged_flips.json"
    data = json.loads(register.read_text(encoding="utf-8"))
    # Staged or landed: the cohort is seven, and on 6.0.0's way they move from
    # `flips` to `landed` one PR at a time.
    # Once the cut has passed, the register's `target` moves on to the next major
    # and the cohort is the landed entries whose `landed_in` is 6.0.0.
    # After it, `flips` holds the next major's (#1138), so it counts only before.
    staged = data["flips"] if data.get("target") == "6.0.0" else {}
    flips = {**staged, **{
        name: entry for name, entry in (data.get("landed") or {}).items()
        if entry.get("landed_in") == "6.0.0"
    }}
    assert len(flips) == 7, sorted(flips)
    assert flips["library-run-loop"]["issue"] == 1021, flips["library-run-loop"]
    return f"{len(flips)} flips in the packaged register ({len(data.get('landed') or {})} landed)"


@probe("5.21.0: the closing HALT and an implicit return borrow no line (#1018)")
def probe_halt_borrows_no_line():
    from nodus.compiler.compiler import normalize_bytecode
    from nodus.runtime.module_loader import ModuleLoader

    source = ("export fn sign(x) {\n    if (x > 0i) {\n        print(\"pos\")\n    }\n}\n"
              "export fn unused(x) {\n    return \"neg\"\n}\n")
    bytecode, functions, locs = ModuleLoader(project_root=None).compile_only(
        source, module_name="calc.nd", optimize=True)
    _version, code = normalize_bytecode(bytecode)
    halts = [i for i, instr in enumerate(code) if instr[0] == "HALT"]
    assert halts and all(locs[i][1] is None for i in halts), [locs[i] for i in halts]
    info = next(v for k, v in functions.items() if k.endswith("sign"))
    ret = next(i for i in range(info.addr, len(code)) if code[i][0] == "RETURN")
    assert locs[ret][1] == 1, f"sign's implicit return is at {locs[ret]}"
    return "HALT has no line, and the implicit return is on the fn line"


@probe("README names the 5.21.0 surface")
def probe_readme_names_521_surface(repo: Path):
    text = _release_prose(repo, "5.21.0")
    missing = [n for n in ("5.21.0", "run_loop()", "wait(task)", "nodus check --staged")
               if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 5.21.0 surface appears in the README"


@probe("no stale '5.20.0 is current' claim survives")
def probe_no_stale_5_20_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.20\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.20\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.20.0 current: {', '.join(offenders)}"
    return "no document still calls 5.20.0 the current release"


@probe("6.0.0: every flip has landed, and the register stages none")
def probe_600_register_all_landed():
    import json

    import nodus

    register = Path(nodus.__file__).parent / "support" / "staged_flips.json"
    data = json.loads(register.read_text(encoding="utf-8"))
    landed = data.get("landed") or {}
    expected = {"unknown-type-name", "record-equality", "concurrent-write",
                "worker-dispatcher", "default-store-sqlite", "rebuild-effect",
                "library-run-loop"}
    # The cohort left `flips`; what is staged there now is for 7.0.0 (#1138).
    assert not expected & set(data["flips"]), f"still staged: {sorted(data['flips'])}"
    assert set(landed) == expected, sorted(landed)
    assert all(entry.get("landed_in") == "6.0.0" for entry in landed.values()), landed
    return "0 staged, 7 landed in 6.0.0"


@probe("6.0.0: a rebuild refuses a top-level effect by default; NODUS_REBUILD_EFFECTS=allow lets it through (#917)")
def probe_600_rebuild_refuses_by_default():
    import types

    from nodus.runtime.rebuild_effects import (
        DEFAULT_REBUILD_EFFECTS,
        REBUILD_EFFECTS_ENV,
        rebuild_mode,
    )

    assert DEFAULT_REBUILD_EFFECTS == "refuse", DEFAULT_REBUILD_EFFECTS
    rebuilding = types.SimpleNamespace(_suppress_flow_execution=True, rebuild_effects=None)
    saved = os.environ.pop(REBUILD_EFFECTS_ENV, None)
    try:
        assert rebuild_mode(rebuilding) == "refuse", rebuild_mode(rebuilding)
        os.environ[REBUILD_EFFECTS_ENV] = "allow"
        assert rebuild_mode(rebuilding) == "allow", "the override no longer applies"
        running = types.SimpleNamespace(_suppress_flow_execution=False, rebuild_effects=None)
        assert rebuild_mode(running) is None, "an ordinary run was treated as a rebuild"
    finally:
        os.environ.pop(REBUILD_EFFECTS_ENV, None)
        if saved is not None:
            os.environ[REBUILD_EFFECTS_ENV] = saved
    return "refuse by default, allow by override, nothing outside a rebuild"


@probe("6.0.0: the D2/D3 surfaces are gone from the installed package")
def probe_600_removals():
    import importlib.util

    from nodus.runtime.embedding import NodusRuntime

    for name in ("nodus.tooling.tiny_vm_lang_functions",):
        assert importlib.util.find_spec(name) is None, f"{name} still ships"
    import nodus

    main_dir = Path(nodus.__file__).parent / "main"
    assert not (main_dir / "language.py").exists(), "nodus.main.language still ships"
    assert not list((Path(nodus.__file__).parent / "stdlib").glob("*.tl")), "stdlib .tl files still ship"
    assert not hasattr(NodusRuntime, "_last_vm"), "NodusRuntime._last_vm is still there"
    result = run_nd('import "./old.tl"\n')
    assert not result.get("ok"), "a .tl import was accepted"
    message = str(result.get("error"))
    assert "no longer supported" in message and "old.nd" in message, message
    rt = NodusRuntime()
    rt.run_source('print("x")')
    assert rt.active_vm() is not None, "active_vm() is not the replacement it is documented as"
    return "shim, launcher, stdlib .tl and _last_vm gone; a .tl import names the rename"


@probe("6.0.0 prose: the migration guide has a section for every landed flip")
def probe_600_migration_covers_landed(repo: Path):
    import json
    import re

    data = json.loads((repo / "src" / "nodus" / "support" / "staged_flips.json")
                      .read_text(encoding="utf-8"))
    guide = (repo / "docs" / "migration" / "v6.0-staged-flips.md").read_text(encoding="utf-8")
    headings = "\n".join(line for line in guide.splitlines() if line.startswith("## "))
    missing = [name for name, entry in data["landed"].items()
               if not re.search(rf"#{entry['issue']}\b", headings)]
    assert not missing, f"no migration section names: {missing}"
    return f"{len(data['landed'])} landed flips, each with a section"


@probe("README names the 6.0.0 surface")
def probe_readme_names_600_surface(repo: Path):
    text = _release_prose(repo, "6.0.0")
    missing = [n for n in ("6.0.0", "migrate-store --to sqlite",
                           "NODUS_WORKFLOW_STORE_BACKEND=local", "v6.0-staged-flips.md",
                           "active_vm()", "wait(task)")
               if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.0.0 surface appears in the README"


@probe("no stale '5.21.0 is current' claim survives")
def probe_no_stale_5_21_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"5\.21\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}5\.21\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 5.21.0 current: {', '.join(offenders)}"
    return "no document still calls 5.21.0 the current release"


@probe("6.0.1: a SQLite store whose file is deleted recovers, warns once, and holds under -W error (#1035)")
def probe_601_store_recovers():
    import tempfile
    import warnings as _warnings

    from nodus_lang_workflow.store import SQLiteWorkflowStore

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        path = os.path.join(td, "store.sqlite3")
        store = SQLiteWorkflowStore(path=path)
        store.create_run(run_id="g1", graph_id="g1", workflow_name="w", execution_kind="workflow")
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.remove(path + suffix)
        with _warnings.catch_warnings(record=True) as caught:
            _warnings.simplefilter("always")
            assert store.list_runs() == [], "a deleted store did not come back empty"
        assert [w for w in caught if "recreated empty" in str(w.message)], "no notice that runs were lost"
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.remove(path + suffix)
        fresh = SQLiteWorkflowStore(path=path)
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(path + suffix):
                os.remove(path + suffix)
        with _warnings.catch_warnings():
            _warnings.simplefilter("error")
            assert fresh.list_runs() == [], "-W error turned the recovery into a failure"
    return "recreated with its schema, one notice, and -W error does not fail the recovery"


@probe("6.0.1: the default runner's background sweep warns once on failure and never raises")
def probe_601_autosweep_reports():
    import warnings as _warnings

    from nodus_lang_workflow import runner as runner_module
    from nodus_lang_workflow.runner import AutoSweepWarning

    class _Failing:
        def expire_wait_timeouts(self):
            raise OSError("store unreadable")

    state: dict = {}
    with _warnings.catch_warnings(record=True) as caught:
        _warnings.simplefilter("always")
        runner_module._auto_sweep_once(_Failing(), state)
        runner_module._auto_sweep_once(_Failing(), state)
    found = [w for w in caught if issubclass(w.category, AutoSweepWarning)]
    assert len(found) == 1, [str(w.message) for w in found]
    assert "OSError: store unreadable" in str(found[0].message), str(found[0].message)
    with _warnings.catch_warnings():
        _warnings.simplefilter("error")
        runner_module._auto_sweep_once(_Failing(), {})
    return "one warning naming the error; quiet after; no raise under -W error"


@probe("6.0.1: an error's prefix reads as words, and error['kind'] is unchanged")
def probe_601_error_prefix():
    from nodus.runtime.errors import format_error_payload

    text = format_error_payload({"type": "runtime", "kind": "workflow_error",
                                 "message": "m", "path": "w.nd", "line": 1, "column": 2})
    assert text.startswith("Workflow error at w.nd:1:2: m"), text
    assert format_error_payload({"type": "runtime", "kind": "type", "message": "m"}) == "Type error: m"
    result = run_nd('workflow w {\n    step a with { worker: "gpu" } { return 1i }\n}\nrun_workflow(w)\n')
    assert not result.get("ok"), "an unhonoured worker: ran"
    assert (result.get("error") or {}).get("kind") == "workflow_error", result.get("error")
    return "'Workflow error at ...'; kind still workflow_error; Type error unchanged"


@probe("6.0.1: the staged-flip register targets 7.0.0, with no 6.0.0 flip still staged")
def probe_601_register_target():
    import json

    import nodus

    data = json.loads((Path(nodus.__file__).parent / "support" / "staged_flips.json")
                      .read_text(encoding="utf-8"))
    assert data["target"] == "7.0.0", data["target"]
    # Nothing landed at 6.0.0 is staged again. A flip registered for 7.0.0 since
    # (#1138's re-dated removal) is the register doing its job.
    leftovers = sorted(set(data["flips"]) & set(data.get("landed") or {}))
    assert not leftovers, leftovers
    return f"target 7.0.0, {len(data['flips'])} staged for it"


@probe("README names the 6.0.1 surface")
def probe_readme_names_601_surface(repo: Path):
    text = _release_prose(repo, "6.0.1")
    missing = [n for n in ("6.0.1", "Workflow error at", "7.0.0") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.0.1 surface appears in the README"


@probe("no stale '6.0.0 is current' claim survives")
def probe_no_stale_6_0_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.0\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.0\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.0.0 current: {', '.join(offenders)}"
    return "no document still calls 6.0.0 the current release"


@probe("6.0.2: nodus fmt keeps @exactly_once and @retry, and the formatted program runs its body once (#1052)")
def probe_602_fmt_keeps_annotations():
    from nodus.tooling.formatter import format_source

    stacked = ("@retry(attempts: 3i, delay_ms: 1i)\n@exactly_once\nfn work() {\n    return 1i\n}\n")
    formatted = format_source(stacked)
    assert "@retry(attempts: 3i, delay_ms: 1i)\n@exactly_once\nfn work() {" in formatted, formatted
    assert format_source(formatted) == formatted, "formatting is not stable"
    # Run only @exactly_once: @retry needs the optional nodus-lang[retry] extra.
    source = (
        "let calls = []\n"
        "@exactly_once\n"
        "fn charge(account) {\n"
        "    push(calls, account)\n"
        "    return account\n"
        "}\n"
        'charge("a")\n'
        'charge("a")\n'
        "print(len(calls))\n"
    )
    formatted = format_source(source)
    assert "@exactly_once\nfn charge(account) {" in formatted, formatted
    result = run_nd(formatted)
    assert result.get("ok"), result.get("error")
    assert result.get("stdout", "").strip() == "1", result.get("stdout")
    return "both annotations kept in order, stable, body ran once"


@probe("6.0.2: nodus fmt keeps a workflow's and a goal's parameters (#1048)")
def probe_602_fmt_keeps_flow_params():
    from nodus.tooling.formatter import format_source

    source = (
        "workflow build(mode: string, label) {\n"
        "    step a {\n"
        "        return mode + label\n"
        "    }\n"
        "}\n"
        'let r = run_workflow(build, {mode: "x", label: "y"})\n'
        'print(r["steps"]["a"])\n'
    )
    formatted = format_source(source)
    assert "workflow build(mode: string, label) {" in formatted, formatted
    goal = format_source('goal reach(target) {\n    step a {\n        checkpoint "done"\n'
                         '        return target\n    }\n}\n')
    assert "goal reach(target) {" in goal, goal
    result = run_nd(formatted)
    assert result.get("ok"), result.get("error")
    assert result.get("stdout", "").strip() == "xy", result.get("stdout")
    return "parameters kept on both headers; the formatted workflow runs with its arguments"


@probe("6.0.2: a workflow refused for an unhonoured worker: is stored failed, not running (#1043)")
def probe_602_refused_run_recorded_failed():
    import tempfile

    from nodus.tooling import runner as tooling_runner
    from nodus_lang_workflow.models import RUN_STATUS_FAILED
    from nodus_lang_workflow.runner import get_default_workflow_runner, reset_default_workflow_runner

    cwd = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="probe1043-", ignore_cleanup_errors=True) as td:
        os.chdir(td)
        reset_default_workflow_runner()
        try:
            result, _ = tooling_runner.run_source(
                'workflow w {\n    step a with { worker: "gpu" } { return 1i }\n}\nrun_workflow(w)\n',
                filename="w.nd", timeout_ms=20000)
            assert not result.get("ok"), "an unhonoured worker: ran"
            runs = get_default_workflow_runner().store.list_runs()
            assert len(runs) == 1, [r.status for r in runs]
            assert runs[0].status == RUN_STATUS_FAILED, runs[0].status
            assert "worker 'gpu'" in (runs[0].last_error or ""), runs[0].last_error
        finally:
            reset_default_workflow_runner()
            os.chdir(cwd)
    return "refused, and the stored run is failed with the worker named"


@probe("6.0.2: a dynamic function may run compiled in run_closure's temporary coroutine, not a scheduled one (#1050)")
def probe_602_dynamic_runs_in_temporary():
    import tempfile

    from nodus.runtime.coroutine import Coroutine
    from nodus.tooling.runner import run_source
    from nodus.vm import pycompile

    class _VM:
        current_coroutine = None

    vm = _VM()
    assert pycompile.dynamic_may_run(vm), "refused outside any coroutine"
    temporary = Coroutine(closure=None)
    temporary.temporary = True
    vm.current_coroutine = temporary
    assert pycompile.dynamic_may_run(vm), "refused in the temporary coroutine"
    vm.current_coroutine = Coroutine(closure=None)
    assert not pycompile.dynamic_may_run(vm), "allowed in a coroutine the scheduler runs"

    lib = ('export fn suspends() {\n    let g = fn() {\n        sleep(5)\n        return 1i\n    }\n'
           '    return g()\n}\n')
    with tempfile.TemporaryDirectory(prefix="probe1050-", ignore_cleanup_errors=True) as td:
        Path(td, "lib.nd").write_text(lib, encoding="utf-8")
        main = Path(td, "main.nd")
        # From inside a scheduled coroutine, through a variable, so the module
        # call takes the child VM's temporary coroutine. From top level it now
        # stands in for top level and is the "outside coroutine" refusal (#1112).
        src = ('import "./lib.nd" as lib\nspawn(fn() {\n    let f = lib.suspends\n'
               '    print(f())\n})\nrun_loop()\n')
        main.write_text(src, encoding="utf-8")
        result, _ = run_source(src, filename=str(main), max_steps=None, timeout_ms=None,
                               compile_functions=True)
    spawned = [e.get("message") for e in result.get("spawned_errors") or []]
    assert spawned == ["Task yielded during graph execution"], spawned
    return "allowed outside and in the temporary coroutine, refused in a scheduled one; a suspension is still the interpreter's error"


@probe("README names the 6.0.2 surface")
def probe_readme_names_602_surface(repo: Path):
    text = _release_prose(repo, "6.0.2")
    missing = [n for n in ("6.0.2", "@exactly_once", "nodus fmt") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.0.2 surface appears in the README"


@probe("no stale '6.0.1 is current' claim survives")
def probe_no_stale_6_0_1_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.0\.1[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.0\.1"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.0.1 current: {', '.join(offenders)}"
    return "no document still calls 6.0.1 the current release"


@probe("6.1.0: a default serve refuses each gated builtin called directly")
def probe_610_serve_refuses_direct_builtins():
    """The release's one change, against the shipped wheel.

    #754's probe above uses `import "std:subprocess"`, which was refused all
    along; the direct call was not. Each group is called directly here, with a
    control that must run and a granted service that must succeed, so a
    refusal is the gate and not a broken program.
    """
    import os
    import tempfile

    from nodus.services.server import RuntimeService

    py = sys.executable.replace("\\", "/")
    direct = {
        "allow_subprocess": (
            f'let r = subprocess_run(["{py}", "-c", "print(1)"])\n'
            'print("exit=\\(r.exit_code)")\n'
        ),
        "allow_network": 'let r = http_get("http://127.0.0.1:9/")\nprint("done")\n',
        "allow_env": 'print("path=\\(env_get("PATH") != nil)")\n',
    }
    cwd = os.getcwd()
    services = []
    outcomes = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            default = RuntimeService()
            services.append(default)
            control = default.execute({"code": 'print("ran")\n', "filename": "<probe>"})
            for flag, src in direct.items():
                granted_service = RuntimeService(**{flag: True})
                services.append(granted_service)
                outcomes[flag] = (
                    default.execute({"code": src, "filename": "<probe>"}),
                    granted_service.execute({"code": src, "filename": "<probe>"}),
                )
        finally:
            for service in services:
                service.close()
            os.chdir(cwd)

    assert control.get("ok") and "ran" in (control.get("stdout") or ""), (
        "the control never ran, so the refusals below prove nothing"
    )
    for flag, (denied, granted) in outcomes.items():
        error = denied.get("error") or {}
        assert not denied.get("ok"), f"a default serve ran {flag} code called directly"
        assert error.get("kind") == "sandbox", f"{flag}: {error}"
        assert flag in (error.get("message") or ""), f"{flag}: refusal does not name it"
        assert granted.get("ok"), f"{flag} granted did not run: {granted.get('error')}"
    return "subprocess_run, http_get and env_get refused by default, each runs when granted"


@probe("README names the 6.1.0 surface")
def probe_readme_names_610_surface(repo: Path):
    text = _release_prose(repo, "6.1.0")
    missing = [n for n in ("6.1.0", "nodus serve", "subprocess_run") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.1.0 surface appears in the README"


@probe("no stale '6.0.2 is current' claim survives")
def probe_no_stale_6_0_2_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.0\.2[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.0\.2"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.0.2 current: {', '.join(offenders)}"
    return "no document still calls 6.0.2 the current release"


@probe("6.2.0: an import that escapes the project root is refused, in the CLI and embedded")
def probe_620_import_confined():
    """The security fix, against the shipped wheel, with an inside control each way."""
    import tempfile

    from nodus import NodusRuntime

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        proj = Path(td, "proj")
        (proj / "sub").mkdir(parents=True)
        Path(td, "outside.nd").write_text('print("outside")\n', encoding="utf-8")
        (proj / "inside.nd").write_text('print("inside")\n', encoding="utf-8")
        main = proj / "main.nd"
        results = {}
        for label, path in (("escape", "sub/../../outside.nd"), ("inside", "sub/../inside.nd")):
            source = f'import "{path}" as o\n'
            main.write_text(source, encoding="utf-8")
            cli = subprocess.run([sys.executable, "-m", "nodus", "run", "main.nd"],
                                 cwd=proj, capture_output=True, text=True, timeout=120)
            embedded = NodusRuntime(project_root=str(proj)).run_source(source, filename=str(main))
            results[label] = (cli, embedded)

    cli, embedded = results["inside"]
    assert cli.returncode == 0 and "inside" in cli.stdout, f"control failed (CLI): {cli.stderr}"
    assert embedded.get("ok") and "inside" in (embedded.get("stdout") or ""), (
        f"control failed (embedded): {embedded.get('error')}"
    )
    cli, embedded = results["escape"]
    assert cli.returncode != 0 and "outside" not in cli.stdout, "the CLI loaded a module outside the root"
    assert "escapes the project root" in cli.stdout + cli.stderr, cli.stdout + cli.stderr
    assert not embedded.get("ok") and "outside" not in (embedded.get("stdout") or ""), (
        "NodusRuntime loaded a module outside the root"
    )
    return "escape refused in both modes; the inside path still resolves in both"


@probe("6.2.0: nodus run exits 1 when a spawned coroutine fails unwaited (#1117)")
def probe_620_spawned_failure_exit_code():
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        Path(td, "bad.nd").write_text(
            'let t = spawn(fn() { throw "boom" })\nrun_loop()\nprint("after")\n', encoding="utf-8")
        Path(td, "ok.nd").write_text(
            'let t = spawn(fn() { print("fine") })\nrun_loop()\nprint("after")\n', encoding="utf-8")
        bad = subprocess.run([sys.executable, "-m", "nodus", "run", "bad.nd"],
                             cwd=td, capture_output=True, text=True, timeout=120)
        ok = subprocess.run([sys.executable, "-m", "nodus", "run", "ok.nd"],
                            cwd=td, capture_output=True, text=True, timeout=120)
    assert ok.returncode == 0 and "after" in ok.stdout, f"control failed: {ok.stderr}"
    assert "after" in bad.stdout, "the program did not run to its end"
    assert bad.returncode == 1, f"exit {bad.returncode}"
    assert "spawned coroutine failed" in bad.stderr, bad.stderr
    return "exit 1 with the summary line; the control exits 0"


@probe("6.2.0: a command refuses a positional argument it does not read (#1077)")
def probe_620_extra_positional_refused():
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        Path(td, "a.nd").write_text('print("ran")\n', encoding="utf-8")
        ok = subprocess.run([sys.executable, "-m", "nodus", "run", "a.nd"],
                            cwd=td, capture_output=True, text=True, timeout=120)
        extra = subprocess.run([sys.executable, "-m", "nodus", "run", "a.nd", "stray"],
                               cwd=td, capture_output=True, text=True, timeout=120)
    assert ok.returncode == 0 and "ran" in ok.stdout, f"control failed: {ok.stderr}"
    assert extra.returncode == 1 and "ran" not in extra.stdout, f"exit {extra.returncode}"
    assert "unexpected: 'stray'" in extra.stderr, extra.stderr
    return "`nodus run a.nd stray` refused by name before running; `nodus run a.nd` runs"


@probe("6.2.0: re-throwing keeps the error's kind (#1109); rt.typeof(1.0) is float (#1102)")
def probe_620_rethrow_and_typeof():
    from nodus import NodusRuntime

    source = (
        'import "std:runtime" as rt\n'
        'print("typeof=" + rt.typeof(1.0))\n'
        'try {\n'
        '  try { let x = 1i + "a" } catch e { throw e }\n'
        '} catch outer { print("kind=" + outer.kind) }\n'
    )
    result = NodusRuntime().run_source(source)
    out = result.get("stdout") or ""
    assert result.get("ok"), result.get("error")
    assert "typeof=float" in out, out
    assert "kind=type" in out, out
    return "typeof=float, and the re-thrown error is still kind 'type'"


@probe("README names the 6.2.0 surface")
def probe_readme_names_620_surface(repo: Path):
    text = _release_prose(repo, "6.2.0")
    missing = [n for n in ("6.2.0", "project root", "spawned coroutine") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.2.0 surface appears in the README"


@probe("no stale '6.1.0 is current' claim survives")
def probe_no_stale_6_1_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.1\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.1\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.1.0 current: {', '.join(offenders)}"
    return "no document still calls 6.1.0 the current release"


@probe("6.3.0: code run through nodus_execute is refused what its caller is refused")
def probe_630_nodus_execute_confined():
    """GHSA-q4rf-c4xg-8hf5, embedded: an env read, refused directly and through the tool."""
    import json as _json

    from nodus import NodusRuntime

    inner = 'print(env_has("PATH"))'
    via = 'print(tool_call("nodus_execute", {"code": %s}))' % _json.dumps(inner)
    denied = NodusRuntime().run_source(via)
    granted = NodusRuntime(allow_env=True).run_source(via)
    assert "true" in (granted.get("stdout") or ""), f"control failed: {granted.get('stdout')}"
    out = denied.get("stdout") or ""
    assert "true" not in out, "nodus_execute read the environment for a runtime denied allow_env"
    assert "allow_env" in out, out
    return "refused with the caller's allow_env denial; granted on the caller, it runs"


@probe("6.3.0: nodus_execute under `nodus run --allow-paths` cannot write outside the jail")
def probe_630_nodus_execute_cli_jail():
    """GHSA-q4rf-c4xg-8hf5, CLI mode. Run from `outside`, where an unconfined
    inner run (confined only to its CWD) would succeed."""
    import json as _json
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as jail, \
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as outside:
        target = os.path.join(outside, "escaped.txt").replace("\\", "/")
        inner = 'write_file(%s, "escaped")' % _json.dumps(target)
        script = os.path.join(jail, "t.nd")
        Path(script).write_text(
            'print(tool_call("nodus_execute", {"code": %s}))\n' % _json.dumps(inner),
            encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "nodus", "run", script, "--allow-paths", jail],
                             cwd=outside, capture_output=True, text=True, timeout=120)
        escaped = os.path.exists(target)
    assert not escaped, "the inner run wrote outside --allow-paths"
    assert "blocked" in run.stdout + run.stderr, run.stdout + run.stderr
    return "the write is blocked by the caller's --allow-paths jail"


@probe("6.3.0: extensions= reaches module functions and host-registered tools")
def probe_630_extensions_inherited():
    """GHSA-23q4-82vg-4x2v: std:tools (a module) and a host tool via tool_invoke."""
    from nodus import NodusRuntime

    src = 'import "std:tools" as t\nprint(t.execute("nodus_check", {"code": "print(1)"}))'
    lean = NodusRuntime(extensions=[]).run_source(src)
    full = NodusRuntime(extensions=["tool"]).run_source(src)
    assert full.get("ok"), f"control failed: {full.get('error')}"
    assert 'extensions=["tool"]' in (lean.get("error") or {}).get("message", ""), lean.get("error")

    calls = []

    def _tool(rt):
        rt.tool_registry.register({"name": "host.t", "description": "d",
                                   "handler": lambda a: calls.append(a) or {"ok": True}})
        return rt

    granted = _tool(NodusRuntime()).run_source('print(tool_invoke("host.t", {}))')
    assert granted.get("ok") and calls == [{}], f"control failed: {granted.get('error')}"
    withheld = _tool(NodusRuntime(extensions=[])).run_source('print(tool_invoke("host.t", {}))')
    assert calls == [{}], "the host tool ran with the tool group withheld"
    assert (withheld.get("error") or {}).get("kind") == "sandbox", withheld.get("error")
    return "std:tools and a host tool are refused under extensions=[]; both run when granted"


@probe("README names the 6.3.0 surface")
def probe_readme_names_630_surface(repo: Path):
    text = _release_prose(repo, "6.3.0")
    missing = [n for n in ("6.3.0", "nodus_execute", "extensions=") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.3.0 surface appears in the README"


@probe("no stale '6.2.0 is current' claim survives")
def probe_no_stale_6_2_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.2\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.2\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.2.0 current: {', '.join(offenders)}"
    return "no document still calls 6.2.0 the current release"


@probe("6.4.0: a syscall reads a record payload and refuses a non-map one (#1167)")
def probe_640_syscall_record_payload():
    from nodus import NodusRuntime

    result = NodusRuntime(timeout_ms=None).run_source(
        'syscall("sys.v1.memory.put", {key: "p640", value: "v"})\n'
        'print(syscall("sys.v1.memory.get", {key: "p640"}).data.value)\n'
        'print(syscall("sys.v1.memory.get", nil).error)'
    )
    assert result.get("ok"), result.get("error")
    lines = result["stdout"].strip().splitlines()
    assert lines[0] == "v", f"the record payload was not read: {lines}"
    assert lines[1] == "Syscall payload must be a map or record, got nil", lines
    return "{key: ...} reaches the handler; nil is refused by name"


@probe("6.4.0: a withheld tool group hides host tools from every tool_* verb (#1164)")
def probe_640_host_tools_hidden():
    from nodus import NodusRuntime

    def _rt(**kwargs):
        rt = NodusRuntime(**kwargs)
        rt.tool_registry.register({"name": "host.p640", "description": "HOSTDESC640",
                                   "handler": lambda a: {"ok": True}})
        return rt

    src = ('print(tool_has("host.p640"))\nprint(tool_list())\n'
           'print(tool_lookup("host.p640"))\nprint(tool_unregister("host.p640"))')
    withheld = _rt(extensions=[]).run_source(src)
    assert withheld.get("ok"), withheld.get("error")
    out = withheld["stdout"]
    assert out.splitlines()[0] == "false", out
    assert "HOSTDESC640" not in out and "<function" not in out, out

    granted = _rt().run_source('print(tool_has("host.p640"))\nprint(tool_lookup("host.p640"))')
    assert granted.get("ok"), granted.get("error")
    assert granted["stdout"].splitlines()[0] == "true", "control: the host tool is listed when granted"
    assert "HOSTDESC640" in granted["stdout"], granted["stdout"]
    assert '"handler"' not in granted["stdout"], "a tool record still carries its handler"
    return "hidden under extensions=[], described when granted, no handler either way"


@probe("6.4.0: a schema's integer accepts a whole number written in Nodus (#1160)")
def probe_640_integer_whole_number():
    from nodus import NodusRuntime

    received = []
    rt = NodusRuntime()
    rt.tool_registry.register({
        "name": "host.p640i", "description": "d",
        "schema": {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]},
        "handler": lambda a: received.append(a["x"]) or {"ok": True},
    })
    result = rt.run_source('print(tool_invoke("host.p640i", {x: 21}))\n'
                           'print(tool_invoke("host.p640i", {x: 21.5}))')
    assert result.get("ok"), result.get("error")
    assert received == [21], f"the whole number was refused or not received: {received}"
    assert "must be an integer" in result["stdout"], "control: 21.5 is still refused"
    return "21 is accepted as an integer, 21.5 is refused"


@probe("README names the 6.4.0 surface")
def probe_readme_names_640_surface(repo: Path):
    text = _release_prose(repo, "6.4.0")
    missing = [n for n in ("6.4.0", "extensions=", "syscall", "integer") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.4.0 surface appears in the README"


@probe("no stale '6.3.0 is current' claim survives")
def probe_no_stale_6_3_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.3\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.3\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.3.0 current: {', '.join(offenders)}"
    return "no document still calls 6.3.0 the current release"


class _DapProbeClient:
    """Speaks DAP to an in-process `DebugAdapterServer`, the way the tests do."""

    def __init__(self):
        import io

        from nodus.dap.server import DebugAdapterServer

        self.output = io.BytesIO()
        self.server = DebugAdapterServer(io.BytesIO(), self.output)
        self.seq = 1
        self.offset = 0

    def request(self, command: str, arguments: dict | None = None) -> list[dict]:
        self.server.handle_message(
            {"seq": self.seq, "type": "request", "command": command, "arguments": arguments or {}}
        )
        self.seq += 1
        return self.drain()

    def drain(self) -> list[dict]:
        import json

        data = self.output.getvalue()[self.offset:]
        self.offset = len(self.output.getvalue())
        messages = []
        while data:
            header, _, rest = data.partition(b"\r\n\r\n")
            length = int(header.split(b":")[1])
            messages.append(json.loads(rest[:length]))
            data = rest[length:]
        return messages


def _dap_stdout(messages: list[dict]) -> str:
    return "".join(
        m["body"]["output"] for m in messages
        if m.get("event") == "output" and m["body"].get("category") == "stdout"
    )


@probe("6.5.0: nodus dap debugs a program with imports (#1179)")
def probe_650_dap_imports():
    import os
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "helper.nd"), "w", encoding="utf-8") as fh:
            fh.write("fn twice(x) {\n    return x * 2\n}\n")
        path = os.path.join(td, "main.nd")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('import "std:strings" as s\nimport "./helper.nd" as h\n'
                     'print(s.upper("abc"))\nprint(h.twice(21))\n')
        client = _DapProbeClient()
        client.request("initialize")
        messages = client.request("launch", {"program": path})
        launch = next(m for m in messages if m["type"] == "response")
        assert launch["success"], launch.get("message")
        messages += client.request("configurationDone")
        thread = client.server.session.thread
        assert thread is not None
        thread.join(timeout=30.0)
        messages += client.drain()
        client.request("disconnect")
    errors = "".join(m["body"]["output"] for m in messages
                     if m.get("event") == "output" and m["body"].get("category") == "stderr")
    assert not errors, f"the debugged program failed: {errors.strip()}"
    assert _dap_stdout(messages) == "ABC\n42.0\n", repr(_dap_stdout(messages))
    return "a stdlib and a local import are bound; the program prints ABC and 42.0"


@probe("6.5.0: a nodus dap launch runs to the first breakpoint; stopOnEntry pauses (#1176)")
def probe_650_dap_stop_on_entry():
    import os
    import tempfile

    init = next(m for m in _DapProbeClient().request("initialize") if m["type"] == "response")
    assert init["body"].get("supportsConfigurationDoneRequest") is True, init["body"]

    def first_stop(td: str, **launch_args) -> dict:
        path = os.path.join(td, "p.nd")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('print("one")\nlet t = 1 + 2\nprint(t)\n')
        client = _DapProbeClient()
        client.request("initialize")
        client.request("launch", {"program": path, **launch_args})
        client.request("setBreakpoints", {"source": {"path": path}, "lines": [2]})
        debugger = client.server.session.debugger
        # The stop can be announced while configurationDone is answered, so
        # keep that request's messages as well as what arrives after.
        messages = client.request("configurationDone")
        assert debugger.wait_for_stop(0, timeout=30.0), "no stop at all"
        messages += client.drain()
        stops = [m["body"] for m in messages if m.get("event") == "stopped"]
        client.request("disconnect")
        assert stops, "no stopped event"
        return stops[0]

    with tempfile.TemporaryDirectory() as td:
        plain = first_stop(td)
        entry = first_stop(td, stopOnEntry=True)
    assert plain["reason"] == "breakpoint" and plain.get("line") == 2, f"without stopOnEntry: {plain}"
    assert entry["reason"] == "entry", f"with stopOnEntry: {entry}"
    return "configurationDone is supported; first stop is the line-2 breakpoint, or entry when asked"


@probe("6.5.0: documented --time-limit values are seconds (#1177)")
def probe_650_time_limit_seconds(repo: Path):
    import re

    from nodus.cli.cli import _parse_time_limit

    assert _parse_time_limit({"--time-limit": "5"}) == 5000, "the flag no longer takes seconds"
    pattern = re.compile(r"--time-limit[ =](\d+)(?![\d.])")
    offenders = []
    for base in ("skills", "examples"):
        for path in sorted((repo / base).rglob("*")):
            if path.suffix not in {".md", ".nd", ".skill"} or not path.is_file():
                continue
            for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if any(int(v) >= 1000 for v in pattern.findall(line)):
                    offenders.append(f"{path.relative_to(repo).as_posix()}:{i}")
    assert not offenders, f"millisecond-looking --time-limit: {', '.join(offenders)}"
    return "the flag takes seconds, and no skill or example gives milliseconds"


@probe("README names the 6.5.0 surface")
def probe_readme_names_650_surface(repo: Path):
    text = _release_prose(repo, "6.5.0")
    missing = [n for n in ("6.5.0", "nodus dap", "configurationDone", "stopOnEntry") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.5.0 surface appears in the README"


@probe("no stale '6.4.0 is current' claim survives")
def probe_no_stale_6_4_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.4\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.4\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.4.0 current: {', '.join(offenders)}"
    return "no document still calls 6.4.0 the current release"


@probe("6.6.0: a workflow declared in an imported file runs (#1191)")
def probe_660_imported_workflow():
    import tempfile

    from nodus import NodusRuntime

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "flow.nd").write_text(
            'import "std:tool" as tool\n'
            'fn shout(args) { return "shout " + args["m"] }\n'
            'fn register() { tool.register({name: "p.shout", description: "d", handler: shout, '
            'schema: {"m": "string"}}) }\n'
            'workflow w {\n    step a { return 1i }\n    step b after a { return a + 1i }\n}\n'
            'fn go() { return run_workflow(w) }\n', encoding="utf-8")
        main = root / "main.nd"
        main.write_text(
            'import "flow" as f\nimport "std:tool" as tool\n'
            'f.register()\n'
            'workflow mine { step a { return tool.invoke("p.shout", {"m": "hi"}) } }\n'
            'print(f.go()["steps"])\nprint(run_workflow(f.w)["steps"])\n'
            'print(run_workflow(mine)["steps"])\n', encoding="utf-8")
        rt = NodusRuntime(timeout_ms=None, project_root=td)
        result = rt.run_file(str(main))
        rt.shutdown()
    assert result["ok"], result["error"]
    lines = result["stdout"].strip().splitlines()
    assert lines == ['{"a": 1, "b": 2}', '{"a": 1, "b": 2}', '{"a": "shout hi"}'], lines
    return "run by the module or the entry file; its tool handler runs its own code in a step"


@probe("6.6.0: a failing coroutine does not end the workflow (#1190)")
def probe_660_failing_coroutine():
    from nodus import NodusRuntime

    rt = NodusRuntime(timeout_ms=None)
    result = rt.run_source(
        'workflow w {\n'
        '    step spawns { spawn(coroutine(fn() { throw "lost" }))\n        return 1i }\n'
        '    step waits after spawns {\n'
        '        try { wait(spawn(coroutine(fn() { throw "boom" }))) } catch e { return e.message }\n'
        '    }\n'
        '    step fails after waits { wait(spawn(coroutine(fn() { throw "bang" }))) }\n'
        '}\n'
        'let r = run_workflow(w)\nprint(r["steps"])\nprint(r["failed"])\nprint(r["error"])\n')
    rt.shutdown()
    assert result["ok"], result["error"]
    lines = result["stdout"].strip().splitlines()
    assert lines == ['{"spawns": 1, "waits": "boom"}', '["fails"]', "bang"], lines
    errors = [e["message"] for e in result.get("spawned_errors", [])]
    assert "lost" in errors and "boom" not in errors, errors
    return "later steps run, a waited-on failure is catchable, an uncaught one fails its step"


@probe("README names the 6.6.0 surface")
def probe_readme_names_660_surface(repo: Path):
    text = _release_prose(repo, "6.6.0")
    missing = [n for n in ("6.6.0", "imported file", "coroutine") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.6.0 surface appears in the README"


@probe("no stale '6.5.0 is current' claim survives")
def probe_no_stale_6_5_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.5\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.5\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.5.0 current: {', '.join(offenders)}"
    return "no document still calls 6.5.0 the current release"


@probe("6.6.1: a long-running tool works from a step and a coroutine (#1194)")
def probe_661_long_tool():
    from nodus import NodusRuntime

    rt = NodusRuntime(timeout_ms=None)
    result = rt.run_source(
        'import "std:tool" as tool\n'
        'fn work(args) {\n    let i = 0i\n    while (i < 5000i) { i = i + 1i }\n    return i\n}\n'
        'tool.register({name: "x.work", description: "d", handler: work, schema: {}})\n'
        'workflow w { step a { return tool.invoke("x.work", {}) } }\n'
        'print(run_workflow(w)["steps"])\n'
        'spawn(coroutine(fn() { print(tool.invoke("x.work", {})) }))\nrun_loop()\n')
    rt.shutdown()
    assert result["ok"], result["error"]
    lines = result["stdout"].strip().splitlines()
    assert lines == ['{"a": 5000}', "5000"], lines
    return "5,000 iterations in a step and in a spawned coroutine"


@probe("README names the 6.6.1 fix")
def probe_readme_names_661_surface(repo: Path):
    text = _release_prose(repo, "6.6.1")
    missing = [n for n in ("6.6.1", "tool") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.6.1 fix appears in the README"


@probe("no stale '6.6.0 is current' claim survives")
def probe_no_stale_6_6_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.6\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.6\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.6.0 current: {', '.join(offenders)}"
    return "no document still calls 6.6.0 the current release"


@contextlib.contextmanager
def _serve_670():
    """A `nodus serve` service with run state of its own."""
    import tempfile
    from unittest import mock

    from nodus.orchestration.task_graph import set_default_dispatcher
    from nodus.services.server import RuntimeService
    from nodus_lang_workflow.runner import reset_default_workflow_runner

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td, \
            mock.patch.dict("os.environ", {"NODUS_RUN_STATE_ROOT": td}):
        reset_default_workflow_runner()
        service = RuntimeService(timeout_ms=60_000)
        try:
            yield service
        finally:
            service.close()
            set_default_dispatcher(None)
            reset_default_workflow_runner()


@probe("6.7.0: programs running at once get their own output (GHSA-v7q6-mggc-hf2m)")
def probe_670_own_output():
    import threading

    from nodus import NodusRuntime

    results, gate = {}, threading.Barrier(4)

    def work(n):
        rt = NodusRuntime(timeout_ms=None, max_steps=None)
        # Every program is inside its run when the first one prints.
        rt.register_function("meet", lambda: gate.wait(30) and None, arity=0)
        results[n] = rt.run_source(f'meet()\nprint("{n} a")\nmeet()\nprint("{n} b")\n')
        rt.shutdown()

    before = sys.stdout
    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    after = sys.stdout
    sys.stdout = before
    assert after is before, "sys.stdout was left replaced"
    got = {n: r["stdout"] for n, r in results.items()}
    assert got == {n: f"{n} a\n{n} b\n" for n in range(4)}, got
    return "four at once; each result holds its own lines and stdout is restored"


@probe("6.7.0: a host-started thread prints to the process, not the result (row)")
def probe_670_host_thread():
    import threading

    from nodus import NodusRuntime

    def say():
        print("handler")
        t = threading.Thread(target=print, args=("thread",))
        t.start()
        t.join()

    outside = io.StringIO()
    with contextlib.redirect_stdout(outside):
        rt = NodusRuntime(timeout_ms=None)
        rt.register_function("say", say, arity=0)
        result = rt.run_source("say()\n")
        rt.shutdown()
    assert result["stdout"] == "handler\n", result["stdout"]
    assert outside.getvalue() == "thread\n", outside.getvalue()
    return "the handler's own print is in the result; its thread's is not"


@probe("6.7.0: a session's memory needs the session named (GHSA-v7q6-mggc-hf2m)")
def probe_670_session_memory():
    with _serve_670() as service:
        session = service.create_session()["session"]
        reply = service.execute({"code": 'memory_put("k670", "secret")\n', "session": session})
        assert reply["ok"], reply["error"]
        unnamed = json.dumps([service.memory_get("k670"), service.memory_get(), service.runtime_events()])
        assert "secret" not in unnamed, unnamed
        service.memory_delete("k670")
        named = service.memory_get("k670", session)
        assert named["result"] == "secret", named
    return "unnamed: neither read nor deleted; named: read"


@probe("6.7.0: a step can sleep under nodus serve, and steps overlap (#1199)")
def probe_670_serve_sleep():
    with _serve_670() as service:
        reply = service.workflow_run({"workflow": "w", "code": (
            'workflow w {\n'
            '    step a { print("a1")\n        sleep(50i)\n        print("a2")\n        return 1i }\n'
            '    step b { print("b1")\n        return 2i }\n'
            '    step c after a { sleep(5i)\n        return workflow_wait("go", "x", {}) }\n'
            '    step d after c { sleep(5i)\n        return 3i }\n'
            '}\n')})
        assert reply["ok"], reply["error"]
        # A run prints its trace beside the program's lines; these are the program's.
        lines = [x for x in reply["stdout"].split() if x in ("a1", "a2", "b1")]
        assert lines == ["a1", "b1", "a2"], lines
        done = service.workflow_resume({"graph_id": reply["graph_id"], "resume_payload": {}})
        assert done["ok"], done["error"]
        assert done["result"]["steps"]["d"] == 3, done["result"]
    return "on a run and on a resume; an independent step ran while the other slept"


@probe("6.7.0: nodus check accepts a variable that starts as nil (#1200)")
def probe_670_check_nil():
    from nodus.tooling.runner import check_source

    for source in ('let a = nil\na = "x"\n', "let a = 0\na = a + 0.5\n"):
        result = check_source(source, "x.nd")
        assert result["ok"], (source, result.get("error"))
    assert not check_source('let a: string = "x"\na = nil\n', "x.nd")["ok"], "an annotation no longer binds"
    return "nil and a float counter pass; an annotated variable is still held to it"


@probe("README names the 6.7.0 surface")
def probe_readme_names_670_surface(repo: Path):
    text = _release_prose(repo, "6.7.0")
    missing = [n for n in ("6.7.0", "security", "nodus serve") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.7.0 surface appears in the README"


@probe("no stale '6.6.1 is current' claim survives")
def probe_no_stale_6_6_1_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.6\.1[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.6\.1"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.6.1 current: {', '.join(offenders)}"
    return "no document still calls 6.6.1 the current release"


@probe("6.7.1: runs started together on a cold project all succeed (#1205)")
def probe_671_cold_cache():
    import tempfile
    import threading

    from nodus import NodusRuntime

    workers, rounds, failures = 6, 6, []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        for n in range(rounds):
            root = Path(td) / f"p{n}"
            _project_671(root)
            gate = threading.Barrier(workers)

            def work(root=root, gate=gate):
                gate.wait(30)
                rt = NodusRuntime(timeout_ms=None, project_root=str(root))
                result = rt.run_file(str(root / "main.nd"))
                rt.shutdown()
                if not result["ok"] or result["stdout"].strip() != "4":
                    failures.append(result.get("error") or result["stdout"])

            threads = [threading.Thread(target=work) for _ in range(workers)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(120)
    assert not failures, f"{len(failures)} of {workers * rounds} failed, first: {failures[0]}"
    return f"{workers * rounds} runs, {workers} at a time"


def _project_671(root: Path) -> None:
    root.mkdir(parents=True)
    (root / "nodus.toml").write_text('[package]\nname = "p"\nversion = "0.1.0"\n', encoding="utf-8")
    for i in range(12):
        (root / f"m{i}.nd").write_text(f"export fn f(x) {{ return x + {i}i }}\n", encoding="utf-8")
    imports = "".join(f'import "./m{i}.nd" as m{i}\n' for i in range(12))
    (root / "main.nd").write_text(imports + "print(m3.f(1i))\n", encoding="utf-8")


@probe("6.7.1: a project whose .nodus/ cannot be written runs (#1205)")
def probe_671_unwritable_cache():
    import tempfile

    from nodus import NodusRuntime

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        root = Path(td) / "p"
        _project_671(root)
        (root / ".nodus").write_text("", encoding="utf-8")  # a file where the directory goes
        for _ in range(2):
            rt = NodusRuntime(timeout_ms=None, project_root=str(root))
            result = rt.run_file(str(root / "main.nd"))
            rt.shutdown()
            assert result["ok"], result["error"]
            assert result["stdout"].strip() == "4", result["stdout"]
    return "ran twice with a plain file in the way"


@probe("6.7.1: a payload resume and a replay find their own service's run (#1207)")
def probe_671_own_runner():
    import tempfile

    from nodus.orchestration.task_graph import set_default_dispatcher
    from nodus.services.server import RuntimeService
    from nodus_lang_workflow.runner import reset_default_workflow_runner

    code = ('workflow w {\n'
            '    step ask { return workflow_wait("approved") }\n'
            '    step done after ask { return "finished" }\n'
            '}\n')
    here = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            for action in ("workflow_resume", "workflow_replay"):
                services = []
                try:
                    for name in ("a", "b"):
                        services.append(RuntimeService(
                            workflow_store_backend="sqlite",
                            workflow_store_path=str(Path(td) / f"{action}-{name}.sqlite3")))
                        if name == "a":
                            started = services[0].workflow_run({"code": code, "filename": "w.nd"})
                            assert started["ok"], started
                    reply = getattr(services[0], action)({
                        "graph_id": started["graph_id"], "event_type": "approved",
                        "resume_payload": {"by": "ops"}})
                    assert reply["ok"], (action, reply.get("error"))
                finally:
                    for service in services:
                        service.close()
                    set_default_dispatcher(None)
                    reset_default_workflow_runner()
        finally:
            os.chdir(here)
    return "the first service's run, after a second one started"


@probe("README names the 6.7.1 fix")
def probe_readme_names_671_surface(repo: Path):
    text = _release_prose(repo, "6.7.1")
    missing = [n for n in ("6.7.1", "bytecode cache") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.7.1 fix appears in the README"


@probe("no stale '6.7.0 is current' claim survives")
def probe_no_stale_6_7_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.7\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.7\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.7.0 current: {', '.join(offenders)}"
    return "no document still calls 6.7.0 the current release"


@probe("6.8.0: no spelling or placement lets a guest write runtime state (GHSA-jcm2)")
def probe_680_state_floor():
    import tempfile

    from nodus import NodusRuntime
    from nodus_lang_workflow.store import SQLiteWorkflowStore

    here = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            os.makedirs(".nodus/cache")
            SQLiteWorkflowStore(path="moved.db")
            targets = [".NODUS/cache/x.nbc", "moved.db", "moved.db-wal"]
            if os.name == "nt":
                targets += [".nodus./cache/x.nbc", ".nodus::$INDEX_ALLOCATION/cache/x.nbc"]
            for target in targets:
                result = NodusRuntime(timeout_ms=None).run_source(
                    f'import "std:fs" as fs\nfs.write("{target}", "forged")\n')
                assert not result["ok"], f"the guest wrote {target}"
                assert "state directory" in result["error"]["message"], result["error"]
            result = NodusRuntime(timeout_ms=None).run_source(
                'import "std:fs" as fs\nfs.write("notes.txt", "see a/.nodus/b")\n')
            assert result["ok"], result["error"]
        finally:
            os.chdir(here)
    return f"{len(targets)} refused, an ordinary file written"


@probe("6.8.0: a subprocess redirect is checked as a file write (GHSA-jcm2)")
def probe_680_redirect():
    import json
    import tempfile

    from nodus import NodusRuntime
    from nodus.runtime.capability import FS_WRITE, DenyList

    argv = json.dumps([sys.executable, "-c", "print(1)"])
    here = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            os.makedirs(".nodus")
            for target, policy, allowed in ((".nodus/x", None, False),
                                            ("a.txt", DenyList(FS_WRITE), False),
                                            ("b.txt", None, True)):
                result = NodusRuntime(timeout_ms=None, allow_subprocess=True,
                                      capability_policy=policy).run_source(
                    'import "std:subprocess" as sp\n'
                    f'sp.run({argv}, {{"stdout": "{target}"}})\n')
                assert result["ok"] is allowed, (target, result["error"])
                assert os.path.exists(target) is allowed, target
        finally:
            os.chdir(here)
    return "state and a denied policy refused, an ordinary redirect written"


@probe("6.8.0: the local store refuses a store path (#1209)")
def probe_680_local_store_path():
    import tempfile

    from nodus_lang_workflow.store import create_workflow_store

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        for root in (None, td):
            try:
                create_workflow_store(backend="local", root=root, path=os.path.join(td, "r.db"))
            except ValueError as exc:
                assert "NODUS_WORKFLOW_STORE_ROOT" in str(exc), exc
            else:
                raise AssertionError(f"accepted with root={root!r}")
    return "refused with and without root="


@probe("6.8.0: the memory, tool and agent commands take --session (#1210)")
def probe_680_session_flag():
    import contextlib
    import io

    from nodus.cli.cli import main as nodus_main

    for command in ("memory-get", "memory-put", "memory-delete", "memory-keys",
                    "tool-call", "agent-call"):
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), contextlib.suppress(SystemExit):
            nodus_main(["nodus", command, "--help"])
        assert "--session" in shown.getvalue(), (command, shown.getvalue())
    return "all six"


@probe("6.8.0: nodus.services.api is gone (#1211)")
def probe_680_no_services_api():
    import importlib.util

    assert importlib.util.find_spec("nodus.services.api") is None
    return "not importable"


@probe("README names the 6.8.0 fix")
def probe_readme_names_680_surface(repo: Path):
    text = _release_prose(repo, "6.8.0")
    missing = [n for n in ("6.8.0", "security release", ".nodus/") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.8.0 fix appears in the README"


@probe("no stale '6.7.1 is current' claim survives")
def probe_no_stale_6_7_1_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.7\.1[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.7\.1"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.7.1 current: {', '.join(offenders)}"
    return "no document still calls 6.7.1 the current release"


@probe("6.9.0: allowed_commands limits every way to start a program (GHSA-wrxh)")
def probe_690_allowed_commands():
    import json
    import shutil
    import tempfile

    from nodus import NodusRuntime

    def run(source, *allowed):
        return NodusRuntime(timeout_ms=30_000, allow_subprocess=True,
                            allowed_commands=list(allowed)).run_source(source)

    argv = json.dumps([sys.executable, "-c", "print(1)"])
    for call in (f"subprocess_run({argv})", f"subprocess_spawn({argv})",
                 'subprocess_spawn_shell("echo hi")'):
        result = run(call, "only-this")
        assert not result["ok"], f"{call} started a program"
        assert "allowed_commands" in result["error"]["message"], result["error"]
    here = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.chdir(td)
        try:
            name = "git.exe" if os.name == "nt" else "git"
            source = r"C:\Windows\System32\whoami.exe" if os.name == "nt" else shutil.which("id")
            shutil.copy(source, name)
            for call in ("subprocess_run", "subprocess_spawn"):
                assert not run(f'{call}(["./{name}"])', "git", name)["ok"], f"{call} ran the guest's file"
        finally:
            os.chdir(here)
    result = run(f"let r = subprocess_spawn({argv})\nprint(r.wait())", sys.executable)
    assert result["ok"] and result["stdout"].strip() == "0", result
    return "unlisted, shell and same-named programs refused; a listed one runs"


@probe("6.9.0: a guest's filename does not move its import root (GHSA-wrxh)")
def probe_690_import_root():
    import json
    import tempfile

    from nodus import NodusRuntime
    from nodus.services.server import RuntimeService

    here = os.getcwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        for folder in ("root", "outside"):
            os.makedirs(os.path.join(td, folder))
            with open(os.path.join(td, folder, "helper.nd"), "w", encoding="utf-8") as fh:
                fh.write('export fn hi() { return "' + folder + '" }\n')
        os.chdir(os.path.join(td, "root"))
        try:
            open("nodus.toml", "w").close()
            code = 'import "./helper.nd" as h\nprint(h.hi())'
            for filename, reached in (("../outside/t.nd", False), ("t.nd", True)):
                for tool in ("nodus_execute", "nodus_check", "nodus_dis"):
                    args = json.dumps({"code": code, "filename": filename})
                    result = NodusRuntime(timeout_ms=30_000).run_source(
                        f'print(tool_call("{tool}", {args})["ok"])')
                    assert result["stdout"].strip() == str(reached).lower(), (tool, filename, result)
                service = RuntimeService(timeout_ms=30_000)
                try:
                    result = service.execute({"code": code, "filename": filename})
                finally:
                    service.close()
                assert result["ok"] is reached, (filename, result)
            assert os.listdir("../outside") == ["helper.nd"], os.listdir("../outside")
        finally:
            os.chdir(here)
    return "three tools and the server refused outside, working inside"


@probe("6.9.0: a redirect is checked against allowed_hosts (GHSA-wrxh)")
def probe_690_redirect_hosts():
    import http.server
    import threading

    from nodus import NodusRuntime

    reached = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/away":
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{self.server.server_port}/end")
            else:
                reached.append(self.headers["Host"])
                self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        source = f'let r = http_get("http://127.0.0.1:{server.server_port}/away")\nprint(r.status)'
        result = NodusRuntime(timeout_ms=30_000, allow_network=True,
                              allowed_hosts=["127.0.0.1"]).run_source(source)
        assert not result["ok"] and "allowed_hosts" in result["error"]["message"], result
        assert reached == [], reached
        result = NodusRuntime(timeout_ms=30_000, allow_network=True,
                              allowed_hosts=["127.0.0.1", "localhost"]).run_source(source)
        assert result["stdout"].strip() == "200", result
    finally:
        server.shutdown()
        server.server_close()
    return "refused to an unlisted host, followed to a listed one"


@probe("6.9.0: a host function is refused runtime state without a policy (GHSA-wrxh)")
def probe_690_host_function_floor():
    from nodus import NodusRuntime

    called = []
    runtime = NodusRuntime(timeout_ms=30_000)
    runtime.register_function("save", called.append, arity=1, requires="fs.write")
    assert not runtime.run_source('save(".nodus/x")')["ok"]
    assert called == [], called
    assert runtime.run_source('save("x")')["ok"] and called == ["x"], called
    return "state refused, an ordinary path passed on"


@probe("README names the 6.9.0 fix")
def probe_readme_names_690_surface(repo: Path):
    text = _release_prose(repo, "6.9.0")
    missing = [n for n in ("6.9.0", "security release", "allowed_commands") if n not in text]
    assert not missing, f"README does not mention: {', '.join(missing)}"
    return "the 6.9.0 fix appears in the README"


@probe("no stale '6.8.0 is current' claim survives")
def probe_no_stale_6_8_0_current(repo: Path):
    import re

    pattern = re.compile(
        r"6\.8\.0[^.\n]{0,60}(current|latest|live on PyPI)"
        r"|(current|latest)[^.\n]{0,40}6\.8\.0"
    )
    offenders = []
    for name in ("README.md", "llms.txt", "llms-full.txt", "CLAUDE.md",
                 "skills/nodus.skill", "skills/project-CLAUDE.md",
                 "skills/project-AGENTS.md"):
        path = repo / name
        if not path.is_file():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if pattern.search(line):
                offenders.append(f"{name}:{i}")
    assert not offenders, f"still calls 6.8.0 current: {', '.join(offenders)}"
    return "no document still calls 6.8.0 the current release"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="repo root for the prose probes (default: this checkout)",
    )
    parser.add_argument(
        "--require-installed",
        action="store_true",
        help=(
            "fail if `nodus` resolves inside --repo. Gate 10b validates the "
            "built wheel, and the repo-root `nodus.py` shim shadows an "
            "installed package whenever CWD is the repo."
        ),
    )
    args = parser.parse_args()

    # A probe that dies while *reporting* a failure is worse than no probe: it
    # turns a real finding into a traceback. Windows consoles default to cp1252,
    # and the artifacts this reads contain emoji.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    # Resolved path and version first, always. Validating the wrong tree is the
    # failure mode this header exists to make visible (5.0.3 shipped past 32
    # green probes run against a tree that was not the one being released).
    import nodus
    from nodus.support import version as version_module

    package_dir = Path(version_module.__file__).resolve().parents[1]
    print("=" * 72)
    print(f"  package   {package_dir}")
    print(f"  version   {version_module.__version__}")
    print(f"  import    {getattr(nodus, '__file__', '?')}")
    print(f"  repo      {args.repo}")
    print("=" * 72)

    # The wrong-tree trap, made mechanical. The repo-root `nodus.py` shim
    # inserts `src/` on `sys.path` and re-execs the package from there, so ANY
    # process whose CWD is the repo resolves `nodus` to the source tree no
    # matter what is installed. Python puts the working directory first on
    # `sys.path`, so this needs no PYTHONPATH and leaves no trace in `pip list`.
    #
    # 5.0.3 shipped past 32 green probes run against the wrong tree. 5.5.0 hit
    # it and caught it by reading this header; its eval wrote the cause up in
    # full. 5.6.0 hit it again anyway -- which is why it is a check now, and not
    # a paragraph in the previous release's eval where nobody reads it in time.
    # Specifically the source tree, not merely "somewhere under the repo": a
    # validation venv created inside the checkout resolves correctly and must
    # not be refused. The trap is `<repo>/src/nodus`, which is what the shim
    # points at.
    is_source_tree = False
    try:
        package_dir.relative_to(Path(args.repo).resolve() / "src")
        is_source_tree = True
    except ValueError:
        pass
    if is_source_tree:
        print()
        print("  !! `nodus` resolved INSIDE the repo, not to an installed package.")
        print("     To validate a wheel, run from a directory outside the repo:")
        print("     the repo-root nodus.py shim shadows site-packages via CWD.")
        if args.require_installed:
            print()
            print("  refusing to validate the source tree (--require-installed)")
            return 2
    print()

    probe_sum()
    probe_append_union()
    probe_assign_refused()
    probe_union_record()
    probe_conflict_precision()
    probe_graph_show(args.repo)
    probe_doctor()
    probe_completion()
    probe_publish_flag()
    probe_group_help()
    probe_event_retention()
    probe_pattern_selfcheck()
    probe_no_stale_fold_claim(args.repo)
    probe_policy_vocabulary(args.repo)
    probe_new_commands_listed()

    # 5.3.0
    probe_policy_sees_authority()
    probe_classification_total()
    probe_syscall_capability()
    probe_writable_paths()
    probe_manifest()
    probe_worker_warns()
    probe_conditional_edges(args.repo)
    probe_guard_error()
    probe_no_stale_capability_claim(args.repo)

    # 5.4.0
    probe_allow_failure()
    probe_try_finally()
    probe_channel_backpressure()
    probe_graph_does_not_execute(args.repo)
    probe_topology_validation()
    probe_waiting_resume_refused()
    probe_reject_and_revise()
    probe_persist_naming()
    probe_goal_waypoint()
    probe_check_enters_steps()
    probe_5_4_pattern_selfcheck()

    # --- 5.5.0 ---
    probe_step_entry_guard()
    probe_flow_shape_intact()
    probe_run_state_root()
    probe_floor_follows_state()
    probe_nodus_docs()
    probe_one_resolver()
    probe_lsp_indexes_steps()
    probe_no_false_undefined()
    probe_no_stale_5_4_current(args.repo)
    probe_skill_is_current(args.repo)
    probe_readme_absolute(args.repo)
    probe_debt_register_current(args.repo)
    probe_no_stale_5_4_claims(args.repo)

    # --- 5.6.0 ---
    probe_each_fanout()
    probe_each_edges()
    probe_workflow_parameters()
    probe_step_returns()
    probe_budget_limits()
    probe_unknown_type_name()
    probe_register_agent()
    probe_each_is_a_keyword()
    probe_service_close_joins()
    probe_no_stale_5_5_current(args.repo)
    probe_guide_documents_each(args.repo)
    probe_package_count(args.repo)

    # --- 5.7.0 ---------------------------------------------------------------
    probe_extern_declares_host_surface()
    probe_extern_preflight()
    probe_undeclared_file_unchanged()
    probe_host_function_schema()
    probe_wait_payload_schema()
    probe_compensation_unwind_order()
    probe_compensated_run_is_terminal()
    probe_failed_pass_does_not_satisfy()
    probe_fmt_keeps_each()
    probe_fmt_keeps_budget_limits()
    probe_new_keywords_named()
    probe_no_stale_5_6_current(args.repo)

    # --- 5.7.1 ---------------------------------------------------------------
    probe_step_deps_are_bound()

    # --- 5.8.0 ---------------------------------------------------------------
    probe_retry_until_carrier()
    probe_retry_until_implicit_cap()
    probe_cancel_runs_finally_not_catch()
    probe_cancel_releases_waiters()
    probe_cancelled_vocabulary()
    probe_workflow_cancel_verb()
    probe_toplevel_assignment()
    probe_builtin_import_refused()
    probe_named_runtime_steps()
    probe_plan_then_act_example(args.repo)
    probe_no_stale_5_7_current(args.repo)

    # 5.9.0
    probe_callback_into_module_in_step()
    probe_closure_returned_from_module()
    probe_cache_notices_content()
    probe_binary_file_io()
    probe_no_stale_580_claim(args.repo)

    # 5.10.0
    probe_serve_denies_submitted_code()
    probe_extensions_select_surfaces()
    probe_deliver_by_event_type()
    probe_store_transition_warning()
    probe_no_stale_590_claim(args.repo)
    probe_readme_serve_banner(args.repo)


    # --- 5.11.0 -------------------------------------------------------------
    probe_sleep_until_does_not_drift()
    probe_sleep_until_past_deadline_yields()
    probe_spawn_after_defers()
    probe_std_loop_every()
    probe_std_loop_run_after_naming()
    probe_program_sees_its_own_sleep()
    probe_barrier_state_cell()
    probe_barrier_conditional_writer_refused()
    probe_module_wraps_caller_closure(args.repo)
    probe_no_stale_5_10_current(args.repo)
    probe_readme_names_new_surface(args.repo)

    # --- 5.12.0 -------------------------------------------------------------
    probe_staged_reports_all_flips()
    probe_clean_staged_report_is_honest()
    probe_static_concurrent_write()
    probe_unknown_flag_refused()
    probe_staged_flip_category()
    probe_register_ships()
    probe_test_flags_are_real()
    probe_project_dir_message(args.repo)
    probe_readme_names_512_surface(args.repo)
    probe_no_stale_5_11_current(args.repo)
    probe_copy_builtin()
    probe_state_cell_ownership()
    probe_ensure_dir_refuses_a_file()
    probe_serve_filesystem_default()
    probe_readme_names_513_surface(args.repo)
    probe_no_stale_5_12_current(args.repo)

    # --- 5.14.0 -------------------------------------------------------------
    probe_serve_budget()
    probe_serve_breach_returns()
    probe_workflow_run_single_execution()
    probe_nested_cross_module_fan_out()
    probe_shared_trust_store()
    probe_workflow_run_time_limit_units()
    probe_readme_names_514_surface(args.repo)
    probe_no_stale_5_13_current(args.repo)
    probe_resume_reaches_host_tool()
    probe_parked_run_survives_age_bound()
    probe_resume_inherits_bounds()
    probe_terminal_cap_sees_aged_records()
    probe_readme_names_515_surface(args.repo)

    # --- 5.15.1 -------------------------------------------------------------
    probe_readme_names_5151_surface(args.repo)
    probe_no_stale_5_15_0_current(args.repo)

    # --- 5.16.0 -------------------------------------------------------------
    probe_durable_resume_after_crash()
    probe_durable_refuses_local_store()
    probe_checkpoint_outside_names_durable()
    probe_failed_resume_exits_1()
    probe_readme_names_516_surface(args.repo)
    probe_no_stale_5_15_1_current(args.repo)

    # --- 5.17.0 -------------------------------------------------------------
    probe_compile_matches_interpreted()
    probe_run_compile_flag()
    probe_string_builtins()
    probe_module_code_is_bounded()
    probe_module_calls_reuse_a_vm()
    probe_let_is_lexical()
    probe_bytecode_version_5()
    probe_no_stale_bytecode_claim(args.repo)
    probe_readme_names_517_surface(args.repo)
    probe_no_stale_5_16_0_current(args.repo)

    # --- 5.18.0 -------------------------------------------------------------
    probe_memory_ceiling_checked_on_exit()
    probe_out_of_memory_message()
    probe_join_and_repeat_are_linear()
    probe_str_join_builtin()
    probe_dis_survives_narrow_stdout()
    probe_readme_names_518_surface(args.repo)
    probe_no_stale_5_17_0_current(args.repo)

    # --- 5.19.0 -------------------------------------------------------------
    probe_compiles_by_default()
    probe_environment_turns_it_off()
    probe_no_compile_flag()
    probe_memory_message_quotes_the_limit()
    probe_no_opt_compiles()
    probe_fused_opcodes_stable(args.repo)
    probe_readme_names_519_surface(args.repo)
    probe_no_stale_5_18_0_current(args.repo)

    # --- 5.20.0 -------------------------------------------------------------
    probe_runner_compiles_by_default()
    probe_serve_compiles_by_default()
    probe_coverage_counts_lines()
    probe_readme_names_520_surface(args.repo)
    probe_no_stale_5_19_0_current(args.repo)

    # --- 5.21.0 -------------------------------------------------------------
    probe_library_run_loop_warns()
    probe_parallel_keeps_contract()
    probe_staged_scans_imports()
    probe_seven_flips_registered()
    probe_halt_borrows_no_line()
    probe_readme_names_521_surface(args.repo)
    probe_no_stale_5_20_0_current(args.repo)
    probe_600_register_all_landed()
    probe_600_rebuild_refuses_by_default()
    probe_600_removals()
    probe_600_migration_covers_landed(args.repo)
    probe_readme_names_600_surface(args.repo)
    probe_no_stale_5_21_0_current(args.repo)
    probe_601_store_recovers()
    probe_601_autosweep_reports()
    probe_601_error_prefix()
    probe_601_register_target()
    probe_readme_names_601_surface(args.repo)
    probe_no_stale_6_0_0_current(args.repo)
    probe_602_fmt_keeps_annotations()
    probe_602_fmt_keeps_flow_params()
    probe_602_refused_run_recorded_failed()
    probe_602_dynamic_runs_in_temporary()
    probe_readme_names_602_surface(args.repo)
    probe_no_stale_6_0_1_current(args.repo)
    probe_610_serve_refuses_direct_builtins()
    probe_readme_names_610_surface(args.repo)
    probe_no_stale_6_0_2_current(args.repo)
    probe_620_import_confined()
    probe_620_spawned_failure_exit_code()
    probe_620_extra_positional_refused()
    probe_620_rethrow_and_typeof()
    probe_readme_names_620_surface(args.repo)
    probe_no_stale_6_1_0_current(args.repo)
    probe_630_nodus_execute_confined()
    probe_630_nodus_execute_cli_jail()
    probe_630_extensions_inherited()
    probe_readme_names_630_surface(args.repo)
    probe_no_stale_6_2_0_current(args.repo)
    probe_640_syscall_record_payload()
    probe_640_host_tools_hidden()
    probe_640_integer_whole_number()
    probe_readme_names_640_surface(args.repo)
    probe_no_stale_6_3_0_current(args.repo)
    probe_650_dap_imports()
    probe_650_dap_stop_on_entry()
    probe_650_time_limit_seconds(args.repo)
    probe_readme_names_650_surface(args.repo)
    probe_no_stale_6_4_0_current(args.repo)
    probe_660_imported_workflow()
    probe_660_failing_coroutine()
    probe_readme_names_660_surface(args.repo)
    probe_no_stale_6_5_0_current(args.repo)
    probe_661_long_tool()
    probe_readme_names_661_surface(args.repo)
    probe_no_stale_6_6_0_current(args.repo)
    probe_670_own_output()
    probe_670_host_thread()
    probe_670_session_memory()
    probe_670_serve_sleep()
    probe_670_check_nil()
    probe_readme_names_670_surface(args.repo)
    probe_no_stale_6_6_1_current(args.repo)
    probe_671_cold_cache()
    probe_671_unwritable_cache()
    probe_671_own_runner()
    probe_readme_names_671_surface(args.repo)
    probe_no_stale_6_7_0_current(args.repo)
    probe_680_state_floor()
    probe_680_redirect()
    probe_680_local_store_path()
    probe_680_session_flag()
    probe_680_no_services_api()
    probe_readme_names_680_surface(args.repo)
    probe_no_stale_6_7_1_current(args.repo)
    probe_690_allowed_commands()
    probe_690_import_root()
    probe_690_redirect_hosts()
    probe_690_host_function_floor()
    probe_readme_names_690_surface(args.repo)
    probe_no_stale_6_8_0_current(args.repo)

    failed =[r for r in RESULTS if not r[0]]
    for ok, name, detail in RESULTS:
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {name}")
        if detail:
            print(f"       {detail}")
    print()
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} probes passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
