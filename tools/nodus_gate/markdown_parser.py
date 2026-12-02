"""Markdown code-block extractor for nodus_gate.

Extracts fenced code blocks with their type annotation and source location.
Supports four fence types:
  - ``nodus``                — run, verify no error
  - ``nodus-no-run``         — static symbol extraction only, no execution
  - ``nodus-expect=output``  — run, verify output against next plain block
  - ``nodus-skip``           — ignored by all phases
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path


_FENCE_OPEN = re.compile(r"^```(\S*)(?:\s+(.*))?$")
_FENCE_CLOSE = re.compile(r"^```\s*$")


_ND_ALIASES = {"nd": "nodus", "nd-no-run": "nodus-no-run",
               "nd-expect=output": "nodus-expect=output", "nd-skip": "nodus-skip"}


def _content_digest(source: str) -> str:
    """Stable 12-hex digest of a code block's normalized source."""
    lines = [ln.rstrip() for ln in source.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    normalized = "\n".join(lines)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


@dataclass
class CodeBlock:
    fence_type: str          # e.g. "nodus", "nodus-no-run", "nodus-expect=output"
    source: str              # the code content (no surrounding ```)
    file_path: str           # absolute path to the source markdown file
    start_line: int          # 1-based line number of the opening fence
    options: str             # anything after the fence type on the opening line
    # For nodus-expect=output: the expected output block (set during extraction)
    expected_output: str | None = None

    @property
    def should_run(self) -> bool:
        return self.fence_type in ("nodus", "nodus-expect=output")

    def _rel(self, root: str) -> str:
        return os.path.relpath(self.file_path, root).replace("\\", "/")

    def line_key(self, root: str) -> str:
        """Legacy allowlist key: ``block:<relpath>:<line>``.

        Kept for backward compatibility. Fragile — any edit that adds or
        removes a line above the block silently invalidates the entry, which
        then suppresses nothing. Prefer :meth:`content_key`.
        """
        return f"block:{self._rel(root)}:{self.start_line}"

    def content_key(self, root: str) -> str:
        """Stable allowlist key: ``blockhash:<relpath>:<12-hex>``.

        Hashes the block's normalized source instead of its position, so an
        entry survives edits elsewhere in the file. Scoped by path so the same
        snippet in two documents is suppressed independently — moving a block
        between files is rare and deserves a fresh look.

        Normalization strips trailing whitespace per line and leading/trailing
        blank lines, and is line-ending agnostic, so a CRLF/LF checkout
        difference cannot change the key.
        """
        return f"blockhash:{self._rel(root)}:{_content_digest(self.source)}"

    @property
    def expect_output(self) -> bool:
        return self.fence_type == "nodus-expect=output"

    @property
    def is_static_only(self) -> bool:
        """True for nodus-no-run: static symbol extraction applies but no run."""
        return self.fence_type == "nodus-no-run"

    @property
    def is_skip(self) -> bool:
        return self.fence_type == "nodus-skip"

    @property
    def timeout_ms(self) -> int:
        """Return per-block timeout in ms, or default 10000."""
        opts = self.options or ""
        m = re.search(r"timeout=(\d+)(s|ms)?", opts)
        if not m:
            return 10_000
        value = int(m.group(1))
        unit = m.group(2) or "ms"
        return value * 1000 if unit == "s" else value


def extract_blocks(path: str | Path) -> list[CodeBlock]:
    """Extract all Nodus code blocks from a markdown file."""
    path = str(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return []

    blocks: list[CodeBlock] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\n")
        m = _FENCE_OPEN.match(line)
        if m:
            fence_type = m.group(1)
            options = (m.group(2) or "").strip()
            start = i + 1  # 1-based
            body_lines: list[str] = []
            i += 1
            while i < len(lines):
                inner = lines[i].rstrip("\n")
                if _FENCE_CLOSE.match(inner):
                    break
                body_lines.append(lines[i])
                i += 1
            # Normalize legacy ``nd`` aliases to ``nodus`` form
            normalized_type = _ND_ALIASES.get(fence_type, fence_type)
            block = CodeBlock(
                fence_type=normalized_type,
                source="".join(body_lines),
                file_path=path,
                start_line=start,
                options=options,
            )
            blocks.append(block)
        i += 1

    # Second pass: pair nodus-expect=output blocks with their expected output
    for idx, block in enumerate(blocks):
        if not block.expect_output:
            continue
        # Look for the next plain (no nodus* type) code block as the output companion
        for j in range(idx + 1, len(blocks)):
            nxt = blocks[j]
            if nxt.fence_type.startswith("nodus"):
                break  # another nodus block before an output block
            # Plain block (fence_type doesn't start with "nodus")
            block.expected_output = nxt.source
            break

    # Remove non-nodus blocks (plain output companions etc.) from the returned list
    return [b for b in blocks if b.fence_type.startswith("nodus")]


def collect_doc_files(
    root: str | Path,
    *,
    include_design: bool = False,
) -> list[str]:
    """Return sorted list of markdown files to scan."""
    root = Path(root)
    patterns = [
        "docs/language/*.md",
        "docs/guide/*.md",
        "docs/policy/*.md",
        "docs/runtime/*.md",
        # Added 2026-09-07. The static phase checks `std:` module and CLI
        # references in prose, which is most of what a security matrix is made
        # of -- and this directory was outside the scan while SECURITY_MATRIX.md
        # named flags and modules nothing verified.
        "docs/security/*.md",
        # Added 2026-09-07. TESTING.md's two Python examples had three
        # unresolvable imports and an assertion that raises KeyError; nothing
        # scanned this directory, so nothing said so.
        "docs/tooling/*.md",
        "docs/migration/*.md",
        # Added 2026-12-02. llms.txt links NODUS.md as the project summary, and
        # nothing scanned it: it called channels typed, listed a `foreach` that
        # was removed at BUG-014, and said the current version was 4.1.1.
        "docs/onboarding/*.md",
        "llms.txt",
        # llms-full.txt was omitted while llms.txt was listed, so the file 5.5.0
        # ships inside the wheel for agents to read was the one nothing checked.
        # Its workflow example had not parsed since it was written (`after []`).
        "llms-full.txt",
        "README.md",
    ]
    if include_design:
        patterns.append("docs/design/**/*.md")

    files: set[str] = set()
    for pattern in patterns:
        for p in root.glob(pattern):
            if p.is_file():
                files.add(str(p))

    # Also try docs/language/ top-level files directly
    lang = root / "docs" / "language"
    if lang.is_dir():
        for p in lang.glob("*.md"):
            files.add(str(p))

    return sorted(files)
