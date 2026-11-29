"""`fmt` preserves every field of every node it renders (#656).

`test_formatter_completeness.py` walks the AST **node list** and fails when a node
*type* has no formatter case. That is what stops a new node from being silently
corrupted, and it works.

It cannot see a new **field** on an existing node. `each_var` / `each_source` were
added to `WorkflowStep` by #480 and the completeness test stayed green, because
the node was still "handled" — while `fmt` rewrote `each page in discover` as
`after discover` and dropped the loop variable. The result still parsed, still
ran, and reported `ok: true` while producing different output:

    original    {"discover": [1, 2], "render": [10, 20]}
    after fmt   {"discover": [1, 2]}

This closes that gap at the level it lives on. It parses a corpus, formats it,
re-parses, and compares the two ASTs **structurally** — every field, recursively.
`Base` excludes `_tok` and `_module` from `__eq__`, so node equality is exactly
the structural comparison this needs.

A field is covered **once a case here exercises it**: if the formatter does not
render it, the re-parsed tree differs and this fails, naming the case.

**The corpus is hand-maintained, so that "once" is the whole cost.** An earlier
revision of this docstring said any new field was covered "by construction",
which is not true and is the more dangerous claim: `barrier` (#578) shipped with
no case here and nobody noticed, because a green run looks the same either way.
It was found by *formatting a program that used the field*, during Stage 5 of
5.11.0 -- not by reading this file. Add the case when you add the field.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))  # noqa: E402

from nodus.frontend.lexer import tokenize  # noqa: E402
from nodus.frontend.parser import Parser  # noqa: E402
from nodus.tooling.formatter import format_source  # noqa: E402

#: Each entry exercises a *field*, not just a node type. Add to this whenever a
#: node gains one — that is cheaper than rediscovering #656.
CORPUS = {
    # #101 added `annotations` to FnDef in 4.0.1 and added no case here. The
    # FnDef header never printed them, so `fmt` deleted `@exactly_once` and
    # `@retry` and left a valid function without its guarantee (#1052). Found
    # writing a fixture for the self-hosted compiler (#173).
    "bare annotation": """
@exactly_once
fn charge(a) { return a }
""",
    "annotation with arguments, and an empty argument list": """
@retry(attempts: 3i, delay_ms: 10i, backoff: 2.0)
fn tuned() { return 1i }
@retry()
fn empty() { return 2i }
""",
    "stacked annotations on an exported and a nested fn": """
export @retry(attempts: 2i)
@exactly_once
fn outer(k) {
    @exactly_once
    fn inner(v) { v + 1i }
    return inner(k)
}
""",
    # #481 added `params` to WorkflowDef and GoalDef in 5.6.0 and added no case
    # here. Both headers were printed without them, so `fmt` turned a working
    # parameterised workflow into one that refused its own arguments -- and
    # `fmt --check` pushed that rewrite on anyone who ran it. Found writing a
    # fixture for the self-hosted lowering (#173).
    "workflow with parameters": """
workflow build(mode, label) {
    step a { return mode + label }
}
""",
    "workflow with a typed parameter": """
workflow build(mode: string, count: int) {
    state n = 0i
    step a { n = count
        return mode }
}
""",
    "goal with parameters": """
goal reach(target) {
    step a { checkpoint "done"
        return target }
}
""",
    # #578 added `barrier` as a field on a state-cell declaration and did not
    # add a case here -- found by Stage 5 of the 5.11.0 release, by formatting a
    # program that used it. `fmt` happened to render it correctly, so nothing
    # was broken; nothing was *pinned* either, which is the state #656 was in
    # the day before it broke.
    "state cell with a barrier": """
workflow w {
    state total = 0i with { barrier: true }
    step a { total = 1i
        return 1i }
    step reader { return total }
}
""",
    "state cell with barrier and a fold": """
workflow w {
    state total = 0i with { barrier: true, merge: "sum" }
    step a { total += 1i
        return 1i }
    step b { total += 1i
        return 2i }
    step reader { return total }
}
""",
    "mapped step": """
workflow w {
    step discover { return [1i] }
    step render each page in discover { return page }
}
""",
    "mapped step with a downstream join": """
workflow w {
    step discover { return [1i] }
    step render each page in discover { return page }
    step publish after render { return 1i }
}
""",
    "step with multiple deps": """
workflow w {
    step a { return 1i }
    step b { return 2i }
    step c after a, b { return 3i }
}
""",
    "step guard": """
workflow w {
    step a { checkpoint "ready"
        return 1i }
    step b after a when reached("ready") { return 2i }
}
""",
    "step options": """
workflow w {
    step a with { retries: 2i, timeout_ms: 500i } { return 1i }
}
""",
    "state cell with options": """
workflow w {
    state total = 0i with { merge: "sum" }
    step a { total = total + 1i
        return total }
}
""",
    "goal pursuit": """
workflow tune {
    step a { checkpoint "good"
        return 1i }
}
goal reach over tune {
    until reached("good")
    budget { max_iterations: 3i }
}
""",
    "goal step with each": """
goal g {
    step discover { return [1i] }
    step render each page in discover { return page }
}
""",
    "compensation handler": """
workflow saga {
    step reserve { return "r" }
    step charge after reserve { return "c" }
    step release compensates reserve { return "released" }
}
""",
    "extern declaration": """
extern delegate(who: string, task: string) -> string
fn main() { print(delegate("a", "b")) }
""",
    "function with types": """
fn add(a: int, b: int) -> int { return a + b }
""",
    "try/catch/finally": """
fn main() {
    try { throw "x" } catch (e) { print("c") } finally { print("f") }
}
""",
    "match": """
fn main() {
    let x = 1i
    match x { 1i => print("one"), _ => print("other") }
}
""",
    "destructuring let": """
fn main() {
    let [a, b] = [1i, 2i]
    print(a + b)
}
""",
    # #950: `else_branch` holds either a Block or, for `else if`, an If. The
    # formatter handled only the Block, so every `else if` crashed it. One field
    # with two node types is exactly what a node-level completeness check misses.
    "else if": """
fn f(x) {
    if (x == 1i) { print(1) } else if (x == 2i) { print(2) }
}
""",
    "else if chain ending in else": """
fn f(x) {
    if (x == 1i) { print(1) } else if (x == 2i) { print(2) } else if (x == 3i) {
        // three
        print(3)
    } else { print(4) }
}
""",
    "else if at module level": """
if (true) { print(1) } else if (false) { print(2) }
""",
}


class FormatterRoundTripTests(unittest.TestCase):
    def _parse(self, source: str):
        return Parser(tokenize(source)).parse()

    def test_every_corpus_entry_round_trips_structurally(self):
        for label, source in CORPUS.items():
            with self.subTest(label):
                before = self._parse(source)
                formatted = format_source(source)
                after = self._parse(formatted)
                self.assertEqual(
                    before, after,
                    f"`fmt` changed the AST of {label!r}. A field is being "
                    f"dropped or rewritten — that is #656's shape, and it "
                    f"produces a file that still parses and does something "
                    f"else.\n\n--- formatted ---\n{formatted}",
                )

    def test_formatting_is_idempotent(self):
        """A second pass must be a no-op; otherwise `fmt --check` never settles."""
        for label, source in CORPUS.items():
            with self.subTest(label):
                once = format_source(source)
                self.assertEqual(once, format_source(once), label)

    # closes: #950
    def test_an_else_if_chain_renders_on_the_closing_brace_line(self):
        """The reported crash, asserted on the text.

        Before the fix this raised `AttributeError: 'If' object has no attribute
        'stmts'`. The text check also pins the shape: a chain stays a chain
        rather than becoming `else { if ... }`, which would round-trip
        structurally only if the parser happened to collapse it.
        """
        formatted = format_source(
            "fn f(x) {\n"
            "    if (x == 1i) { print(1) } else if (x == 2i) { print(2) } else { print(3) }\n"
            "}\n"
        )
        self.assertEqual(
            formatted,
            "fn f(x) {\n"
            "    if (x == 1i) {\n"
            "        print(1)\n"
            "    } else if (x == 2i) {\n"
            "        print(2)\n"
            "    } else {\n"
            "        print(3)\n"
            "    }\n"
            "}\n",
        )

    # closes: #657
    def test_a_goal_budget_renders_only_what_is_declared(self):
        """#488 made the bounds individually optional and added `limits`.

        The formatter printed both dimensions unconditionally — so a
        single-dimension budget crashed with `Unknown expr node: None` — and
        never read `limits`, so formatting silently erased a spend bound. The
        third assertion is the one that matters: a crash is loud, a dropped
        bound is not.
        """
        flow = 'workflow t { step a { checkpoint "g"\n        return 1i } }\n'

        only_iterations = format_source(
            flow + 'goal r over t { until reached("g") budget { max_iterations: 3i } }\n'
        )
        self.assertIn("budget { max_iterations: 3i }", only_iterations)

        only_deadline = format_source(
            flow + 'goal r over t { until reached("g") budget { deadline_ms: 500i } }\n'
        )
        self.assertIn("budget { deadline_ms: 500i }", only_deadline)

        with_limits = format_source(
            flow
            + 'goal r over t { until reached("g") '
            + "budget { max_iterations: 3i, limits: { tokens: 100i } } }\n"
        )
        self.assertIn("limits: { tokens: 100i }", with_limits)

    # closes: #656
    def test_a_mapped_step_keeps_its_loop_variable(self):
        """The reported case, asserted on the text as well as the AST.

        The structural test above already covers it; this one fails with the
        actual symptom rather than an AST diff, because that is what someone
        hitting it will search for.
        """
        formatted = format_source(
            "workflow w {\n"
            "    step discover { return [1i] }\n"
            "    step render each page in discover { return page }\n"
            "}\n"
        )
        self.assertIn("each page in discover", formatted)
        self.assertNotIn("step render after discover", formatted)


if __name__ == "__main__":
    unittest.main()
