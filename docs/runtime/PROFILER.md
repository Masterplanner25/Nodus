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
with `nodus run`'s defaults, including the 200 ms time limit. `nodus profile
--help` lists every option.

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
  },
  "stdout": "the program's own output\n"
}
```

The program's own output goes in `stdout`, so the command's stdout stays a single
JSON document. Through 6.1.0 it was dropped (#1084).

## Notes

- Profiling is opt-in. If `VM.profiler` is `None` or disabled, the VM runs without profiling overhead beyond a single guard.
- One profiler covers the whole run. It does not isolate coroutine timing.
- Compile-to-Python is off under the profiler, so every call is interpreted and
  counted.
- Code in imported modules is profiled like the entry file: imported modules run
  on their own module VMs, and each is handed the run's profiler, as it is the
  coverage observer. Through 6.1.0 they were not (#1084): an imported function
  reported its call count and `0.0` ms, and none of its opcodes were counted.
- `runtime_ms` is measured from before the program is compiled, so on a short
  script it is mostly startup and compilation, not function time.
