# Nodus Runtime Profiler

**Last reviewed:** 2026-12-02, against 6.1.0

The profiler is a lightweight, optional component that instruments the VM execution loop without altering language semantics. It provides quick, practical insight into runtime behavior.

## Architecture

- Implemented as `Profiler` in `src/nodus/runtime/profiler.py`.
- Stored on the VM (`VM.profiler`) and only used when `profiler.enabled` is `True`.
- Uses simple dictionaries for counts and timing to keep overhead low.
- Measures elapsed time with `time.perf_counter()` and reports in milliseconds.

## Opcode Counting

- Each VM instruction is recorded by opcode name.
- The VM execution loop checks `profiler.enabled` and calls `profiler.record_opcode(op)`.
- Counts are accumulated in `Profiler.opcode_counts`.

## Function Call Counting

- Each VM call site records a function call by name.
- Calls are aggregated in `Profiler.function_calls`.
- Names use the display-friendly name (e.g., nested function suffixes are stripped).

## Function Timing

- The profiler tracks a lightweight call stack of `(name, start_time)`.
- `enter_function(name)` pushes a timestamp.
- `exit_function(name)` pops and accumulates elapsed time in `Profiler.function_time`.
- Timing is inclusive (callee time is included in caller time).
- On exceptional unwinds, the VM exits profiler frames as call frames are discarded.

## CLI Usage

Human-readable report:

```bash
nodus profile examples/demo.nd
```

JSON output for automation:

```bash
nodus profile examples/demo.nd --json
```

`nodus profile` also takes `--step-limit`, `--time-limit` and `--output-limit`,
with `nodus run`'s defaults, including the 200 ms time limit.

Example JSON output (illustrative values; top-level code is not reported as a
function, and builtins such as `print` appear alongside user functions):

```json
{
  "runtime_ms": 8.3,
  "functions": [
    { "name": "process_items", "calls": 1, "time_ms": 2.3 }
  ],
  "opcodes": {
    "PUSH_CONST": 120,
    "CALL": 40,
    "ADD": 25
  }
}
```

## Notes

- Profiling is opt-in. If `VM.profiler` is `None` or disabled, the VM runs without profiling overhead beyond a single guard.
- The profiler is per-VM and does not currently isolate coroutine timing.
- Compile-to-Python is off under the profiler, so every call in the entry file is
  interpreted and counted.
- **Code in imported modules is not profiled** (#1084). Imported modules run on
  their own module VMs, and the profiler is attached only to the entry file's VM.
  A call into an imported function is counted, but it reports `0.0` ms, and the
  opcodes it executes are not counted. For example, a 20,000-iteration loop in an
  imported function shows as `heavy  1 call  0.000 ms` with no loop opcodes. To
  profile such code, copy it into the entry file for the profiling run.
- `runtime_ms` is measured from before the program is compiled, so on a short
  script it is mostly startup and compilation, not function time.
- With `--json`, the program's own stdout is not printed, only the report (#1084).
  `nodus profile --help` does not list the options (#1084).
