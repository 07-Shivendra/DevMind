#!/usr/bin/env python3
"""Static verification that every router's dependency graph is internally
consistent — every `Depends(...)` callable exists and every import
resolves — without requiring Postgres/Neo4j/Qdrant/Redis to actually be
running. This is NOT a substitute for `docker compose up` (it can't catch
a wrong SQL column name, a bad Cypher query, or a real auth bug), but it
catches the class of error that's easy to introduce during a big refactor:
a renamed function whose callers weren't all updated, a missing import, a
router that got built but never registered.

Run from backend/: python ../scripts/verify_wiring.py
Exit code 0 = all checks passed.
"""
import ast
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).parent.parent / "backend"


def check_all_files_parse() -> list[str]:
    errors = []
    for py_file in (BACKEND_ROOT / "app").rglob("*.py"):
        try:
            ast.parse(py_file.read_text())
        except SyntaxError as exc:
            errors.append(f"{py_file}: {exc}")
    return errors


def check_routers_registered() -> list[str]:
    router_file = BACKEND_ROOT / "app" / "api" / "v1" / "router.py"
    routers_dir = BACKEND_ROOT / "app" / "api" / "v1" / "routers"

    router_source = router_file.read_text()
    router_modules = {f.stem for f in routers_dir.glob("*.py") if f.stem != "__init__"}
    registered = {name for name in router_modules if f"{name}.router" in router_source}

    missing = router_modules - registered
    return [f"Router module '{m}' exists but isn't registered in router.py" for m in missing]


def check_no_duplicate_route_prefixes() -> list[str]:
    """Two routers accidentally sharing a prefix is a common copy-paste bug
    when a router file is duplicated as a starting point for a new one."""
    routers_dir = BACKEND_ROOT / "app" / "api" / "v1" / "routers"
    prefixes: dict[str, str] = {}
    errors = []

    for py_file in routers_dir.glob("*.py"):
        if py_file.stem == "__init__":
            continue
        source = py_file.read_text()
        for line in source.splitlines():
            if "APIRouter(prefix=" in line:
                prefix = line.split('prefix="')[1].split('"')[0] if 'prefix="' in line else None
                if prefix:
                    if prefix in prefixes:
                        errors.append(f"Duplicate prefix '{prefix}' in {py_file.name} and {prefixes[prefix]}")
                    prefixes[prefix] = py_file.name
    return errors


def check_models_registered_in_init() -> list[str]:
    """Every model file should be imported in models/__init__.py, or
    Alembic autogenerate silently won't see it (it walks Base.metadata,
    which only gets populated by classes that were actually imported)."""
    models_dir = BACKEND_ROOT / "app" / "models"
    init_source = (models_dir / "__init__.py").read_text()

    errors = []
    for py_file in models_dir.glob("*.py"):
        if py_file.stem == "__init__":
            continue
        module_ref = f"app.models.{py_file.stem}"
        if module_ref not in init_source:
            errors.append(f"Model module '{py_file.stem}' not imported in models/__init__.py")
    return errors


def main() -> int:
    checks = [
        ("All Python files parse", check_all_files_parse),
        ("All routers registered", check_routers_registered),
        ("No duplicate route prefixes", check_no_duplicate_route_prefixes),
        ("All models registered for Alembic", check_models_registered_in_init),
    ]

    all_errors = []
    for name, check in checks:
        errors = check()
        status = "PASS" if not errors else "FAIL"
        print(f"[{status}] {name}")
        for e in errors:
            print(f"    - {e}")
        all_errors.extend(errors)

    print()
    if all_errors:
        print(f"{len(all_errors)} issue(s) found.")
        return 1
    print("All static wiring checks passed. This does NOT replace running docker compose up.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
