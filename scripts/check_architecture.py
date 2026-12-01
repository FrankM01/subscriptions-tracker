"""Check import boundaries for shared code and the modules migrated in A3–A6.

Usage: python -m scripts.check_architecture
Legacy app.models/services/repositories/routers remain transitional until A12.
"""

import ast
from importlib.util import resolve_name
from pathlib import Path
import sys


def imports_for(source: str, module: str, *, package: bool = False) -> list[str]:
    dependencies = []
    parent = module if package else module.rpartition(".")[0]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            dependencies.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, parent)
            dependencies.extend(base + "." + alias.name if base else alias.name
                                for alias in node.names)
    return dependencies


def within(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


def allowed_dependency(module: str, dependency: str) -> bool:
    core_prefixes = ["app.shared.domain"]
    pure = within(module, "app.shared.domain")
    pieces = module.split(".")
    if len(pieces) >= 4 and pieces[:2] == ["app", "modules"]:
        own = ".".join(pieces[:3])
        layer = pieces[3]
        if layer in {"domain", "application"}:
            pure = True
            core_prefixes.append(own + ".domain")
            if layer == "application":
                core_prefixes.append(own + ".application")
        elif layer == "adapters" and dependency.startswith("app."):
            return within(dependency, own) or within(dependency, "app.shared")
    if pure:
        if dependency.startswith("app."):
            return any(within(dependency, prefix) for prefix in core_prefixes)
        return dependency.split(".")[0] in sys.stdlib_module_names | {"pydantic"}
    if within(module, "app.shared.infrastructure") and dependency.startswith("app."):
        return within(dependency, "app.shared.infrastructure") or within(dependency, "app.shared.domain")
    if within(module, "app.shared.http") and dependency.startswith("app."):
        return within(dependency, "app.shared")
    return True


def find_violations(app_root: Path) -> list[str]:
    violations = []
    for path in sorted(app_root.rglob("*.py")):
        parts = list(path.relative_to(app_root).with_suffix("").parts)
        package = parts[-1] == "__init__"
        if package:
            parts.pop()
        module = ".".join(["app", *parts])
        for dependency in imports_for(path.read_text(), module, package=package):
            if not allowed_dependency(module, dependency):
                violations.append(f"{module}: prohibited import {dependency}")
    return violations


def main() -> int:
    violations = find_violations(Path(__file__).resolve().parents[1] / "app")
    if violations:
        print("\n".join(violations))
        return 1
    print("Architecture imports valid (shared and modular code; legacy layers transitional until A12).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
