"""Persistent runtime dependency graph for incremental module compilation."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from nodus.runtime.bytecode_cache import publish_cache_file
from nodus.tooling.project import NODUS_DIRNAME


DEPS_FILENAME = "deps.json"


@dataclass
class DependencyNode:
    module_path: str
    imported_modules: list[str]
    last_compiled_mtime: int
    # #1106: each import as written, with what it resolved to, so a later run can
    # ask whether it still resolves there. `None` for an entry written before
    # this was recorded: it cannot be checked, so the module counts as stale.
    import_specs: list[tuple[str, str]] | None = None

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "imports": list(self.imported_modules),
            "mtime": self.last_compiled_mtime,
        }
        if self.import_specs is not None:
            payload["specs"] = [[raw, resolved] for raw, resolved in self.import_specs]
        return payload


class DependencyGraph:
    def __init__(self, project_root: str):
        self.project_root = os.path.abspath(project_root)
        self.modules: dict[str, DependencyNode] = {}

    @property
    def path(self) -> str:
        return os.path.join(self.project_root, NODUS_DIRNAME, DEPS_FILENAME)

    def get(self, module_path: str) -> DependencyNode | None:
        return self.modules.get(os.path.abspath(module_path))

    def update_module(
        self,
        module_path: str,
        imported_modules: list[str],
        last_compiled_mtime: int,
        import_specs: list[tuple[str, str]] | None = None,
    ) -> None:
        normalized = os.path.abspath(module_path)
        self.modules[normalized] = DependencyNode(
            module_path=normalized,
            imported_modules=sorted(os.path.abspath(path) for path in imported_modules),
            last_compiled_mtime=int(last_compiled_mtime),
            import_specs=(
                None if import_specs is None
                else [(str(raw), os.path.abspath(resolved)) for raw, resolved in import_specs]
            ),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "modules": {
                path: self.modules[path].to_dict()
                for path in sorted(self.modules)
            }
        }

    def forget_module(self, module_path: str) -> None:
        self.modules.pop(os.path.abspath(module_path), None)

    def save(self) -> bool:
        """Write the graph. False if it could not be: a module it does not name
        is recompiled, so losing a write costs time and not correctness."""
        text = json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"
        return publish_cache_file(self.path, text.encode("utf-8"))

    @classmethod
    def load(cls, project_root: str | None) -> "DependencyGraph | None":
        if project_root is None:
            return None
        graph = cls(project_root)
        if not os.path.isfile(graph.path):
            return graph
        try:
            with open(graph.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except Exception:
            return graph
        modules = payload.get("modules", {}) if isinstance(payload, dict) else {}
        if not isinstance(modules, dict):
            return graph
        for raw_path, raw_node in modules.items():
            if not isinstance(raw_path, str) or not isinstance(raw_node, dict):
                continue
            imports = raw_node.get("imports", [])
            mtime = raw_node.get("mtime", 0)
            if not isinstance(imports, list):
                continue
            raw_specs = raw_node.get("specs")
            specs = None
            if isinstance(raw_specs, list) and all(
                isinstance(item, list) and len(item) == 2 and all(isinstance(x, str) for x in item)
                for item in raw_specs
            ):
                specs = [(item[0], item[1]) for item in raw_specs]
            graph.modules[os.path.abspath(raw_path)] = DependencyNode(
                module_path=os.path.abspath(raw_path),
                imported_modules=sorted(os.path.abspath(str(path)) for path in imports),
                last_compiled_mtime=int(mtime),
                import_specs=specs,
            )
        return graph
