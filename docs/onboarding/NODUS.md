# Nodus

## What Nodus Is

An orchestration DSL and embedded runtime for hosting agentic systems. `workflow`, `goal`, `step` and `after` are real keywords with parse-time dependency checking; coroutines are a hybrid (a `YIELD` opcode and a VM-level `Coroutine`, with `spawn`/`channel`/`send`/`recv` as builtins); task graphs are a runtime library the compiler feeds. There is no model in the core — agent calls cross a typed boundary to a handler your host registers. The tool registry is MCP-shaped and bridged to the MCP protocol by the `nodus-mcp` companion package.

## Who It Is For

- Developers building multi-step AI agents who need expressive orchestration without the complexity of Python async/await
- Platform teams embedding a scripting layer in a Python application that needs controlled execution, sandboxing, and tool injection
- Anyone wiring together tools via MCP (Model Context Protocol) or A2A (Agent-to-Agent)

## Creator

Nodus is created and maintained by Shawn Knight as part of the Masterplan Infinite Weave ecosystem. See [llms.txt](../../llms.txt) for the full canonical concept definitions.

## Architecture

```
lexer → parser/AST → module loader → compiler → bytecode → stack VM → scheduler
```

The scheduler is cooperative: coroutines yield explicitly, enabling deterministic execution of concurrent agent workflows without OS threads.

## Design Philosophy

- orchestration as a language concern, not a library concern
- clarity over cleverness
- explicit control flow
- embeddable by design — `NodusRuntime` is the primary API

## Language Capabilities

**Core language**
- numbers (float + integer `42i`), booleans, strings, nil
- lists, maps, records
- functions, closures, recursion
- control flow: if/while/try/catch/finally/throw; `for name in iterable` and C-style `for (init; cond; inc)`; break/continue and the match expression (v4.1.0). There is no `foreach`
- imports, namespaces, explicit exports

**Orchestration**
- coroutines + scheduler (cooperative, deterministic)
- channels (message passing between coroutines; a channel carries any value)
- task graph runtime with persistence and checkpoint/resume
- workflow and goal DSL (lowered to task graphs)

**AI-native standard library (v4.0)**
- `std:tool` — register and dispatch tools; MCP-shaped namespaced registry (wire protocol via `nodus-mcp`)
- `std:identity` — trace_id, session_id, execution_unit_id propagated automatically
- `std:effects` — EXACTLY_ONCE idempotency for retryable operations
- `std:sys` — versioned syscall dispatch with uniform response envelope
- `std:memory` — share, recall, forget across namespaces
- `std:retry` — retry.call with configurable policy
- `std:circuit_breaker` — three-state breaker pattern

**I/O and data**
- `std:http` — HTTP client with async variants and SSE streaming
- `std:subprocess` — process execution with async concurrency
- `std:fs` — file reads and writes, confined to the project root (or `allowed_paths` when embedded)
- `std:json`, `std:math`, `std:strings`, `std:encoding`, `std:hash`, `std:path`, `std:collections`
- `std:time`, `std:secrets`

**Testing**
- `std:test` — built-in assertion framework for `.nd` test files

## Ecosystem

Nodus ships as `nodus-lang` on PyPI. The surrounding ecosystem is a set of standalone companion packages covering agent coordination, MCP integration, memory, observability, circuit breaking, auth, queues, and more; [the ecosystem guide](../guide/ecosystem.md) has the current list and count. A unified SDK installs them together:

```bash
pip install nodus-sdk[agent,sql,fastapi]
```

Key companion packages:
- `nodus-mcp` — MCP client + server, implementing the 2026-07-28 RC specification
- `nodus-extension` — typed, versioned, sandboxed plugin framework
- `nodus-sdk` — unified entry point for the full ecosystem

## Python Embedding

`NodusRuntime` is the host API for running Nodus inside Python applications:

```python
from nodus import NodusRuntime

def lookup(key):
    return {"alice": 42}.get(key)

rt = NodusRuntime(timeout_ms=None)
rt.register_function("lookup", lookup, arity=1)
result = rt.run_source('print(lookup("alice"))')
print(result["ok"], result["stdout"])  # True 42
```

`run_source` returns a result dict rather than raising for a program error,
so check `result["ok"]`. Subprocess, network and environment access are off
until granted (`allow_subprocess=True` and so on), and `allowed_paths=[...]`
confines file access.

## File Extension

Primary extension: `.nd`

## CLI Reference

```
nodus run [file]       Run a script or project
nodus check [file]     Validate syntax and imports
nodus fmt <file>...    Format in-place
nodus repl             Interactive shell
nodus test [path]      Run .nd test files (*_test.nd)
nodus status           Show the project and entry point here
nodus stability        Show which surfaces are stable vs experimental
nodus init             Create a new project
nodus install          Install dependencies
nodus add <pkg>        Add a dependency
nodus remove <pkg>     Remove a dependency
nodus serve            Start the HTTP API server
nodus lsp              Start the Language Server
nodus dap              Start the Debug Adapter
nodus workflow <cmd>   Manage workflow runs
nodus goal-run <file>  Run a goal
nodus dis <file>       Disassemble to bytecode
nodus ast <file>       Print the AST
nodus profile <file>   Profile execution
```

## AI Assistant Assets

Nodus ships assistant-oriented context files for the two supported coding environments:

- **Claude Code**
  Use `skills/project-CLAUDE.md` as your project-root `CLAUDE.md` and save `skills/nodus.skill` as `.claude/skills/nodus/SKILL.md`. It is a Markdown file with skill frontmatter; under its own name in `.claude/commands/` it is not loaded, because only `.md` files there are.
- **Codex**
  Use `skills/project-AGENTS.md` as your project-root `AGENTS.md` and install the `skills/nodus/` folder into `$CODEX_HOME/skills/nodus` or `~/.codex/skills/nodus`.

The project file provides always-on guardrails for the language. The skill provides deeper reference material and examples on demand.

## Current Stage

Published on PyPI (`pip install nodus-lang`); `nodus --version` prints the installed version. The v4.0 cycle added the AI-native stdlib above and the companion package ecosystem; v5 made embedded runtimes deny subprocess, network and environment access by default and added durable workflow state; 6.0.0 was a breaking release with no new features (`docs/migration/v6.0-staged-flips.md`). `nodus stability` shows which surfaces are stable and which experimental, and [`CHANGELOG.md`](../../CHANGELOG.md) has the full history.
