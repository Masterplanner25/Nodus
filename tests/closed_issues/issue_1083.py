"""Closed-issue test for #1083: `nodus dis` printed a listing that did not match.

Three defects:

1. Every section header was printed first and every body after, so each
   function's instructions sat under `Function main:` and the other headers
   were empty.
2. Each section was numbered from 0, while jump operands are absolute indices,
   so `JUMP_IF_FALSE 8` pointed at the line displayed as `7:`.
3. Source locations were printed whether or not `--loc` was given.

The listing is checked against the compiled bytecode itself, not against a
pinned string: every displayed index is the instruction's absolute index, so a
jump operand names a line that exists and holds the instruction it jumps to,
and each function's instructions sit under its own header.
"""

import contextlib
import io
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))  # noqa: E402

import nodus as lang  # noqa: E402
from nodus.compiler.compiler import display_name  # noqa: E402
from nodus.runtime.module_loader import ModuleLoader  # noqa: E402

SOURCE = """fn f(a) {
    if (a > 1i) {
        return a
    } else {
        return 0i
    }
}
fn g(n) {
    let total = 0i
    let i = 0i
    while (i < n) {
        total = total + i
        i = i + 1i
    }
    return total
}
let x = -5i
print(f(x))
print(g(3i))
"""

_LINE = re.compile(r"^  (\d+): (\S+)")


def _listing(path: str, *flags: str) -> list[str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = lang.main(["nodus", "dis", path, *flags])
    assert code == 0, out.getvalue()
    return out.getvalue().splitlines()


class DisListingMatchesTheBytecode(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = os.path.join(self._tmp.name, "dis.nd")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(SOURCE)
        loader = ModuleLoader(project_root=self._tmp.name)
        self.code, self.functions, _locs = loader.compile_only(
            SOURCE, module_name=self.path, base_dir=self._tmp.name
        )
        self.code = self.code["instructions"] if isinstance(self.code, dict) else self.code

    def _sections(self, lines: list[str]) -> dict[str, list[tuple[int, str]]]:
        sections: dict[str, list[tuple[int, str]]] = {}
        current = None
        for line in lines:
            if not line.startswith(" "):
                current = line.rstrip(":")
                sections[current] = []
                continue
            match = _LINE.match(line)
            self.assertIsNotNone(match, line)
            sections[current].append((int(match.group(1)), match.group(2)))
        return sections

    # closes: #1083
    def test_every_displayed_index_is_the_absolute_index(self):
        displayed = [
            (int(m.group(1)), m.group(2))
            for m in (_LINE.match(line) for line in _listing(self.path))
            if m
        ]
        self.assertEqual(displayed, [(ip, instr[0]) for ip, instr in enumerate(self.code)])

    # closes: #1083
    def test_each_jump_names_the_line_it_jumps_to(self):
        displayed = {
            int(m.group(1)): m.group(2)
            for m in (_LINE.match(line) for line in _listing(self.path))
            if m
        }
        jumps = [(ip, instr) for ip, instr in enumerate(self.code) if instr[0] in ("JUMP", "JUMP_IF_FALSE", "JUMP_IF_TRUE")]
        self.assertTrue(jumps, "the program should compile to some jumps")
        for ip, instr in jumps:
            with self.subTest(ip=ip, instr=instr):
                target = instr[1]
                self.assertIn(target, displayed)
                self.assertEqual(displayed[target], self.code[target][0])

    # closes: #1083
    def test_each_function_is_listed_under_its_own_header(self):
        sections = self._sections(_listing(self.path))
        for name, info in self.functions.items():
            header = f"Function {display_name(name)}"
            with self.subTest(function=header):
                self.assertIn(header, sections)
                self.assertTrue(sections[header], f"{header} is empty")
                self.assertEqual(sections[header][0][0], info.addr)

    # closes: #1083
    def test_locations_only_with_loc(self):
        plain = _listing(self.path)
        self.assertFalse([line for line in plain if line.endswith(")") and "(" in line and ":" in line.split("(")[-1]])
        with_loc = _listing(self.path, "--loc")
        self.assertTrue(any(re.search(r"\[\d+:\d+\]$", line) for line in with_loc))


if __name__ == "__main__":
    unittest.main()
