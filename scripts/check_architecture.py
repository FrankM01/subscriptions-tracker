"""Validate backend boundaries, retired imports and local dependency cycles.

Usage: python -m scripts.check_architecture
Only parses source: does not import application code or open a database.
"""

import ast
from importlib.util import resolve_name
from pathlib import Path
import sys

RETIRED = (
    "app.models", "app.services", "app.repositories", "app.routers", "app.utils",
    "app.database", "app.db_models", "app.auth", "app.frontend",
    "app.database_operations", "app.sqlite_to_postgres",
)


def within(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


def imports_for(source: str, module: str, *, package: bool = False) -> list[str]:
    dependencies = []
    parent = module if package else module.rpartition(".")[0]
    tree = ast.parse(source)
    # Resolve aliases for the supported dynamic import forms as well as static imports.
    importlib_names = {"importlib"}
    import_functions = {"__import__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                dependencies.append(alias.name)
                if alias.name == "importlib":
                    importlib_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, parent)
            dependencies.extend(base + "." + alias.name if base else alias.name for alias in node.names)
            if base == "importlib":
                import_functions.update(alias.asname or alias.name for alias in node.names if alias.name == "import_module")
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        dynamic = (isinstance(function, ast.Name) and function.id in import_functions) or (
            isinstance(function, ast.Attribute) and function.attr == "import_module"
            and isinstance(function.value, ast.Name) and function.value.id in importlib_names)
        if not dynamic:
            continue
        argument = node.args[0] if node.args else next((kw.value for kw in node.keywords if kw.arg == "name"), None)
        if not isinstance(argument, ast.Constant) or not isinstance(argument.value, str):
            dependencies.append("<dynamic>")
            continue
        target = argument.value
        if target.startswith("."):
            package_argument = node.args[1] if len(node.args) > 1 else next((kw.value for kw in node.keywords if kw.arg == "package"), None)
            if not isinstance(package_argument, ast.Constant) or not isinstance(package_argument.value, str):
                dependencies.append("<dynamic>")
                continue
            target = resolve_name(target, package_argument.value)
        dependencies.append(target)
    return dependencies


def allowed_dependency(module: str, dependency: str) -> bool:
    if any(within(dependency, prefix) for prefix in (*RETIRED, "tests", "scripts", "migrations")):
        return False
    pure_prefixes = ["app.shared.domain"]
    pure = within(module, "app.shared.domain")
    pieces = module.split(".")
    if len(pieces) >= 3 and pieces[:2] == ["app", "modules"]:
        own = ".".join(pieces[:3])
        layer = pieces[3] if len(pieces) >= 4 else None
        if layer in {"domain", "application"}:
            pure = True
            pure_prefixes.append(own + ".domain")
            if layer == "application":
                pure_prefixes.append(own + ".application")
        elif dependency.startswith("app."):
            return within(dependency, own) or within(dependency, "app.shared")
    if pure:
        if dependency.startswith("app."):
            return any(within(dependency, prefix) for prefix in pure_prefixes)
        return dependency.split(".")[0] in sys.stdlib_module_names | {"pydantic"}
    if not dependency.startswith("app."):
        return True
    if within(module, "app.shared.infrastructure"):
        return within(dependency, "app.shared.infrastructure") or within(dependency, "app.shared.domain")
    if within(module, "app.shared"):
        return within(dependency, "app.shared")
    if module == "app.main":
        return within(dependency, "app.bootstrap")
    if module == "app.bootstrap":
        return within(dependency, "app.modules") or within(dependency, "app.shared") or within(dependency, "app.orm_registry")
    if module == "app.orm_registry":
        return within(dependency, "app.shared.infrastructure.database") or (
            dependency.startswith("app.modules.") and ".adapters.persistence.records" in dependency)
    if within(module, "app.operations"):
        return within(dependency, "app.operations") or within(dependency, "app.shared") or within(dependency, "app.orm_registry") or (
            dependency.startswith("app.modules.") and ".adapters.persistence." in dependency)
    return False


def dependency_cycles(graph: dict[str, set[str]]) -> list[str]:
    """Report a deterministic closed path for each encountered back edge."""
    visited: set[str] = set()
    active: set[str] = set()
    trail: list[str] = []
    cycles = []

    def visit(node: str) -> None:
        if node in active:
            cycles.append(" -> ".join([*trail[trail.index(node):], node]))
            return
        if node in visited:
            return
        visited.add(node)
        active.add(node)
        trail.append(node)
        for target in sorted(graph[node]):
            visit(target)
        trail.pop()
        active.remove(node)

    for node in sorted(graph):
        visit(node)
    return cycles


def classified_source(module: str) -> bool:
    if module in {"app", "app.main", "app.bootstrap", "app.orm_registry", "app.modules", "app.shared"}:
        return True
    if within(module, "app.operations"):
        return True
    parts = module.split(".")
    if parts[:2] == ["app", "modules"]:
        return len(parts) == 3 or (len(parts) >= 4 and parts[3] in {"domain", "application", "adapters"})
    return any(within(module, prefix) for prefix in ("app.shared.domain", "app.shared.http", "app.shared.infrastructure"))


def find_violations(app_root: Path) -> list[str]:
    violations = []
    modules = {}
    for path in sorted(app_root.rglob("*.py")):
        parts = list(path.relative_to(app_root).with_suffix("").parts)
        package = parts[-1] == "__init__"
        if package:
            parts.pop()
        modules[".".join(["app", *parts])] = (path, package)
    graph: dict[str, set[str]] = {name: set() for name in modules}
    for module, (path, package) in modules.items():
        if any(within(module, prefix) for prefix in RETIRED):
            violations.append(f"{module}: retired source location")
        elif not classified_source(module):
            violations.append(f"{module}: unclassified source location")
        for dependency in imports_for(path.read_text(), module, package=package):
            if dependency == "<dynamic>":
                violations.append(f"{module}: dynamic module paths cannot be checked")
                continue
            if not allowed_dependency(module, dependency):
                violations.append(f"{module}: prohibited import {dependency}")
            if dependency.startswith("app."):
                candidate = dependency
                while candidate not in modules and "." in candidate:
                    candidate = candidate.rpartition(".")[0]
                if candidate in modules:
                    graph[module].add(candidate)
    # Operational/test consumers may reach adapters, but may not use removed facades.
    for directory in ("scripts", "tests", "migrations"):
        for path in sorted((app_root.parent / directory).rglob("*.py")):
            relative = path.relative_to(app_root.parent)
            module = ".".join(relative.with_suffix("").parts)
            for dependency in imports_for(path.read_text(), module, package=path.name == "__init__.py"):
                if any(within(dependency, prefix) for prefix in RETIRED):
                    violations.append(f"{relative}: retired import {dependency}")
    violations.extend(f"dependency cycle: {cycle}" for cycle in dependency_cycles(graph))
    return violations


def main() -> int:
    violations = find_violations(Path(__file__).resolve().parents[1] / "app")
    if violations:
        print("\n".join(violations))
        return 1
    print("Backend architecture valid; no retired imports or dependency cycles.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
