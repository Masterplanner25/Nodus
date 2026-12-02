"""Closed-issue test for #1077: commands ignored extra positional arguments.

`nodus install stray`, `nodus run a.nd stray`, `nodus init a b` and most other
commands exited 0 with the extra word dropped. #791 (5.12.0) made flags data,
so an undeclared flag is refused centrally; positionals had no declaration.
Each dispatch branch read `positional[0]`, or nothing, and dropped the rest.
#1064 was the costly case: `nodus add pkg "^1.0.0"` lost its constraint and
pinned a version outside it.

Each command in `nodus.cli.commands.COMMANDS` now declares `max_args`, and
each subcommand its entry in `subcommand_args`. Dispatch refuses anything more
before the command's body runs. The table walk below covers every command,
including the ones whose bodies have side effects (`logout` deletes a saved
token) or block (`serve`, `lsp`, `repl`), because the check runs before any
body does. A command added later with no declaration takes no arguments, so
it is refused by default rather than silently accepting them.
"""

import contextlib
import io
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT / "src"))  # noqa: E402

from nodus.cli import cli  # noqa: E402
from nodus.cli.commands import COMMANDS  # noqa: E402
from nodus.cli.flags import UnexpectedArgumentsError  # noqa: E402

#: Commands that read any number of positionals, or whose bare form dispatches
#: on a subcommand word the branch itself validates. Listed by name so a
#: variadic declaration is a decision someone wrote down, not a default.
UNBOUNDED = {"fmt", "workflow", "cache"}

TOP_LEVEL = sorted(name for name in COMMANDS)
SUBCOMMANDS = sorted(
    (name, sub) for name, entry in COMMANDS.items() for sub in entry.subcommands
)


def test_unbounded_commands_are_the_ones_listed():
    assert {n for n, e in COMMANDS.items() if e.max_args is None} == UNBOUNDED


@pytest.mark.parametrize("name", [n for n, e in COMMANDS.items() if e.subcommands])
def test_every_subcommand_declares_its_arguments(name):
    entry = COMMANDS[name]
    assert set(entry.subcommand_args) == set(entry.subcommands)


# closes: #1077
@pytest.mark.parametrize("name", [n for n in TOP_LEVEL if n not in UNBOUNDED])
def test_one_argument_past_the_limit_is_refused(name):
    limit = COMMANDS[name].max_args
    assert limit is not None
    # A word that is not a subcommand, so the command-level limit applies.
    words = [f"operand{i}" for i in range(limit)] + ["stray"]

    cli._reject_undeclared_arguments(name, words[:-1])
    with pytest.raises(UnexpectedArgumentsError) as caught:
        cli._reject_undeclared_arguments(name, words)
    assert caught.value.extra == ["stray"]


# closes: #1077
@pytest.mark.parametrize("name,sub", SUBCOMMANDS)
def test_one_argument_past_a_subcommand_limit_is_refused(name, sub):
    limit = COMMANDS[name].subcommand_args[sub]
    assert limit is not None, f"{name} {sub} is unbounded; list it if that is intended"
    words = [sub] + [f"operand{i}" for i in range(limit)] + ["stray"]

    cli._reject_undeclared_arguments(name, words[:-1])
    with pytest.raises(UnexpectedArgumentsError) as caught:
        cli._reject_undeclared_arguments(name, words)
    assert caught.value.extra == ["stray"]


def test_fmt_still_takes_many_files():
    cli._reject_undeclared_arguments("fmt", ["--check", "a.nd", "b.nd", "c.nd"])


def test_a_flag_value_is_not_counted_as_an_argument():
    cli._reject_undeclared_arguments("run", ["--time-limit", "5", "a.nd", "--step-limit", "9"])
    cli._reject_undeclared_arguments("install", ["--registry", "https://example.invalid"])


def _main(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["nodus", *argv])
    return code, out.getvalue(), err.getvalue()


# closes: #1077
def test_run_refuses_the_extra_word_and_does_not_run_the_program(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.nd").write_text('print("ran")\n', encoding="utf-8")

    code, out, err = _main("run", "a.nd", "stray")

    assert code == 1
    assert "ran" not in out
    assert "'nodus run' takes at most 1 argument" in err
    assert "'stray'" in err

    # The backward-compatible `nodus a.nd` form is labelled as `run`.
    code, out, err = _main("a.nd", "stray")
    assert code == 1
    assert "ran" not in out
    assert "'nodus run'" in err


def test_install_refuses_before_touching_the_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "nodus.toml").write_text(
        '[package]\nname = "s"\nversion = "0.1.0"\n', encoding="utf-8"
    )

    code, _out, err = _main("install", "stray")

    assert code == 1
    assert "'nodus install' takes no arguments" in err
    assert not (tmp_path / "nodus.lock").exists()


def test_init_refuses_rather_than_initialising(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    code, _out, err = _main("init", "somewhere")

    assert code == 1
    assert "'somewhere'" in err
    assert not (tmp_path / "nodus.toml").exists()


def test_control_the_forms_that_read_their_arguments_still_work(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.nd").write_text('print("ran")\n', encoding="utf-8")

    code, out, _err = _main("run", "a.nd")
    assert code == 0
    assert "ran" in out

    code, _out, _err = _main("check", "a.nd")
    assert code == 0
