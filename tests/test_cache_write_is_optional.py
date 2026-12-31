"""A run never fails because its cache could not be written (#1205) or re-read (#1206).

Runs of one project at the same time wrote each bytecode entry through one shared
`.tmp` name, and an `OSError` from that write became the program's own failure:
41 of 60 threaded runs and 12 of 36 `nodus run` processes on a cold project.
The cache saves work; it does not decide whether a program runs.
"""

import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nodus import NodusRuntime  # noqa: E402
from nodus.runtime.bytecode_cache import (  # noqa: E402
    cache_dir,
    cache_path,
    clear_bytecode_cache,
    source_mtime_ns,
)
from nodus.runtime.dependency_graph import DependencyGraph  # noqa: E402
from nodus.runtime.module_loader import ModuleLoader  # noqa: E402

MODULES = 12


class CacheWriteIsOptional(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _project(self, name: str) -> str:
        root = os.path.join(self._tmp.name, name)
        os.makedirs(root)
        self._write(root, "nodus.toml", '[package]\nname = "p"\nversion = "0.1.0"\n')
        lines = []
        for i in range(MODULES):
            self._write(root, f"m{i}.nd", f"export fn f(x) {{ return x + {i} }}\n")
            lines.append(f'import "./m{i}.nd" as m{i}')
        self._write(root, "main.nd", "\n".join(lines) + '\nprint("got " + str(m3.f(1)))\n')
        return root

    @staticmethod
    def _write(root: str, name: str, text: str) -> str:
        path = os.path.join(root, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    @staticmethod
    def _run(root: str) -> dict:
        runtime = NodusRuntime(timeout_ms=None, project_root=root)
        return runtime.run_file(os.path.join(root, "main.nd"))

    def _assert_ran(self, result: dict) -> None:
        self.assertTrue(result["ok"], result.get("error"))
        self.assertIn("got 4", result["stdout"])

    # closes: #1205
    def test_runs_started_together_on_a_cold_project_all_succeed(self):
        workers = 6
        for round_no in range(4):
            root = self._project(f"race{round_no}")
            barrier = threading.Barrier(workers)
            results = []

            def work():
                barrier.wait()
                results.append(self._run(root))

            threads = [threading.Thread(target=work) for _ in range(workers)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(workers, len(results))
            for result in results:
                self._assert_ran(result)
            left = [n for n in os.listdir(cache_dir(root)) if n.endswith(".tmp")]
            self.assertEqual([], left)

    def test_a_cache_directory_that_cannot_exist_does_not_fail_the_run(self):
        root = self._project("blocked")
        # A plain file where `.nodus/` goes: both writers fail, on every platform.
        self._write(root, ".nodus", "")
        self._assert_ran(self._run(root))
        self._assert_ran(self._run(root))

    def test_a_module_whose_entry_was_not_written_is_not_recorded_as_fresh(self):
        root = self._project("stale")
        module = os.path.join(root, "m3.nd")
        self._assert_ran(self._run(root))
        self.assertIsNotNone(DependencyGraph.load(root).get(module))

        entry = cache_path(root, module, source_mtime_ns(module))
        os.remove(entry)
        os.makedirs(os.path.join(entry, "in-the-way"))
        self._assert_ran(self._run(root))
        self.assertIsNone(DependencyGraph.load(root).get(module))

    # closes: #1206
    def test_an_entry_that_goes_away_during_the_load_does_not_fail_it(self):
        root = self._project("cleared")
        self._assert_ran(self._run(root))
        main = os.path.join(root, "main.nd")
        loader = ModuleLoader(project_root=root)
        build = loader._build_metadata

        def build_then_lose_the_cache(module_id, **kwargs):
            metadata = build(module_id, **kwargs)
            if module_id == os.path.abspath(main):
                self.assertIsNone(metadata.parsed, "the load was not served from the cache")
                clear_bytecode_cache(root)
            return metadata

        loader._build_metadata = build_then_lose_the_cache
        self.assertTrue(loader.load_module_from_path(main).initialized)


if __name__ == "__main__":
    unittest.main()
