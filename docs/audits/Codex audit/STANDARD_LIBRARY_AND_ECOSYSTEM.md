# Standard library and ecosystem

Target: Masterplanner25/Nodus, commit `6bcedc61b1f5b2afee54c45205fc6b6adfc0e61c`, source version **6.7.0**. Date: 2026-12-30, America/Phoenix. Reports follow the user's explicit `docs/audits/Codex audit` destination exception to the outside-repository constraint. Implementation files remain read-only.

Classifications: **I** implementation inspection; **X** execution; **H** historical evidence; **D** documented, not independently verified; **A** architectural inference; **C** contradicted claim/interpretation; **U** unable to determine. Evidence IDs resolve to pinned source paths/line ranges in [EVIDENCE_LEDGER.md](EVIDENCE_LEDGER.md). Presence of an implementation is not proof of universal correctness.

The shipped language distribution includes .nd standard modules and Python builtin implementations, plus nodus_lang_workflow and nodus_lang_schema discovered under src. Most standard modules are thin language facades over native builtins; substantial scheduling, persistence, host effects and validation live in Python. A Nodus-authored facade should not be counted as an independently implemented HTTP client or database. [I: E01/E39–E43/E75/E78]

| Category | In-tree implementation | Dependencies / maturity boundary |
|---|---|---|
| Core collections/math/strings/JSON | .nd functions plus VM/Python builtins | Python values/numeric behavior; no proof of universal compatibility |
| Filesystem/env/subprocess | Standard facades and gated host builtins | Python/OS services and configured path/command policy |
| Time/async/channel | Builtins, scheduler and virtual clock | Cooperative semantics; host I/O can remain blocking |
| Agent/tool | Registered host callables, schemas and facades | No core LLM inference or autonomous tool selection |
| Memory/identity/effects | Python-backed storage/clone and registry APIs | Process-local defaults and optional persistent host stores |
| Retry/circuit breaker | Facades and companion bridges/fallbacks | Optional nodus-retry; absence is not full companion validation |
| Workflow persistence | Bundled Python framework; JSON and SQLite | SQLite transactions; schema/claim/rebuild obligations |
| Schema/contracts | Bundled host schema package | Optional schema dependency and protocol/handler correctness |
| HTTP/server | Optional httpx/FastAPI/uvicorn extras and stdlib server path | Different execution paths require separate testing |
| MCP/A2A/SDK/UI integrations | Claimed separate first-party projects | Not language core; external repos not deeply inspected |
| packages scaffolds | Python-first incubator projects | Presence/version metadata does not establish publication |

References E01/E37–E43/E55–E57/E68/E78. Categories not traced line by line remain sampled, not certified.

`packages/README.md` explicitly describes proposed incubators and canonical Python contracts for future wrappers. The sample nodus-http folder declares distribution name nodus-http-spec, not a guarantee it is the published companion users install. Directory count, distribution count and independently usable library count must therefore remain separate. There are ten immediate scaffold directories; the README's historic list names fewer, itself an example of why filesystem and publication evidence must be checked. [I: E55/E56; X: inventory]

Current public project metadata describes 36 PyPI projects counting nodus-lang, although one sentence calls them 36 standalone companions. This audit verified the current nodus-lang package metadata/release page only; it did not install or inspect all 35 other projects. The full ecosystem claim remains D. No functionality from sibling workspaces or authenticated private tools was attributed to core. [D: E02/E57; external metadata URLs in ledger]

The dependency footprint is small by default: tzdata plus conditional tomli, with optional extras for HTTP, server, schema and retry. This is not dependency-free portability: the isolated -S runtime could not construct without the declared tzdata package on Windows. Copying the installed pure-data tzdata package restored execution. That is an installation dependency, not a compiler defect. [I: E01; X]

Duplication exists at boundaries rather than proving unnecessary copies: root compatibility shims, source/bundled examples, doc-index mirrors, production/reference compilers, and host/native-library adapters. Some are deliberate distribution surfaces; drift protection matters more than raw duplicate counts. No full dependency-minimization or license provenance review was performed. [I: E01/E44–E46/E75/E77; A]

Ecosystem breadth creates pressure on core API changes because companions subclass/embed runtime behavior and optional installations change test reach. Downstream suite and constraint gates mitigate it, but broad unbounded companion ranges shift compatibility detection to testing rather than making it disappear. External release trains and source-versus-wheel mismatches remain structural costs. [I/D: E51/E65/E73; A]
