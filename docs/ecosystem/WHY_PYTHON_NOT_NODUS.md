# Why the ecosystem packages are written in Python, not Nodus

**Status:** design rationale · **Last reviewed:** 2026-12-04, against nodus-lang 6.1.0

A recurring question: Nodus is our language — so why is (nearly) every companion
package (`nodus-a2a`, `nodus-agent`, `nodus-auth`, `nodus-approvals`, …) written
in **Python** instead of in Nodus itself? The exception is `nodus-scheduler`
(`packages/nodus-scheduler/`), written in Nodus, and unpublished because no channel
for a `.nd` package exists (#88).

The short answer: **Nodus is a Python-hosted language, and most of these packages
exist to connect Nodus *to* the outside (Python/native) world — so they have to
live on the host side.** It is a deliberate staging decision, not an accident.

## The reasons, in order of weight

1. **Nodus runs *on* Python.** The `.nd` interpreter, VM, and stdlib all execute
   in CPython. Anything that plugs into the runtime — host functions (`_ext_*`,
   `nm_*`), `attach_to_runtime`, the SDK bridges that return maps — *is* the host
   boundary. You cannot write the host boundary in the guest language; that is
   circular. So every runtime-integrating library is Python by definition.

2. **Their actual job is interop with things Nodus cannot reach.** Look at what
   they wrap: `bcrypt` / `PyJWT` (auth), `sqlalchemy` (store-sql), `fastapi`
   (sdk), the MCP protocol SDK, Redis, PyO3/Rust (native-memory-engine). Nodus has
   no FFI to arbitrary Python/C libraries. The package *is* the glue that makes
   `bcrypt` callable from a Nodus program. Rewriting that glue in Nodus would first
   require Nodus to call Python — the opposite direction.

3. **Nodus can compile itself, and that answered the cost question.**
   `examples/expr_compiler.nd` was the first probe and surfaced gaps since closed
   (`match` #308, `break`/`continue` #309, a `fmt` escape bug #310);
   `examples/tiny_vm.nd` added a bytecode compiler and stack VM. Then #173 ported the
   real frontend, compiler and optimizer to Nodus (`examples/selfhost/`): the four
   files compile themselves to bytecode identical to what the Python pipeline
   produces, positions included. **Expressiveness is no longer the blocker.** The
   cost is: about 8 s on CPython against 0.81 s for the Python pipeline, roughly 10×
   (`examples/selfhost/README.md` has the measurements). On that answer it was
   decided on 2026-11-29 that the self-hosted pipeline stays a proof and a check
   against the Python one, not the default compiler, and the VM stays in Python. The
   same arithmetic applies to libraries: pure logic *can* be written in Nodus, and
   runs slower than the Python it would replace.

4. **Velocity and maturity.** Python brings mature testing (pytest), packaging
   (PyPI, wheels), typing, and debuggers. The standard bootstrapping order is: build
   the ecosystem in the host language first, then migrate selected pieces to the
   guest language *as it earns it* (Rule of Three — don't rewrite in Nodus until the
   rewrite is a win, not a fight).

## There is already Nodus-written code

The distinction is not "no Nodus code" — it is **"Nodus for language-level surface,
Python for host integration."** The stdlib modules (`src/nodus/stdlib/*.nd` —
strings, math, fs, json) *are* Nodus; they are thin wrappers over Python builtins.
This is codified in the README's "Shared design rules": Python-first APIs are the
canonical contract, Nodus builtins are thin wrappers over them.

## Which packages could migrate to Nodus later

Two categories:

- **Host-boundary packages (stay Python permanently):** anything wrapping a Python/
  native library or plugging into the runtime — `nodus-auth`, `nodus-store-sql`,
  `nodus-sdk`, `nodus-mcp`, `nodus-native-memory-engine`, the bridges. These *are*
  the host boundary; they cannot be Nodus.

- **Pure-logic packages (candidate for self-hosting):** the ones marked "no
  nodus-lang dependency" — `nodus-a2a` (AgentCoordinator), `nodus-approvals`,
  `nodus-agent`. These are pure coordination/algorithm code with no runtime
  plumbing — exactly the shape `expr_compiler.nd` proved Nodus can express. They are
  Python today for maturity, velocity and speed, and are the natural first
  candidates if a Nodus version is ever wanted. `nodus-scheduler` shows the shape:
  pure functions over `std:` modules, with its tests in `.nd`.

## Bottom line

Python-hosted-language + interop-focused-ecosystem means the runtime-integrating
packages will always be Python. The pure-logic packages are the migration frontier.
The language can now express them (`examples/selfhost/` compiles Nodus in Nodus);
what gates a move is whether it is a win, and at roughly 10× the cost of the Python
equivalent it has not been one yet.
