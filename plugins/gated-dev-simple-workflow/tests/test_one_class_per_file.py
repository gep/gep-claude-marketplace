"""CLAUDE.md, Python style (binding): one class per file, no nested classes, in shipped code and tests alike."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"__pycache__", ".venv", ".lake"}


def python_files() -> list[Path]:
    files = [p for d in ("scripts", "hooks", "tests") for p in (ROOT / d).rglob("*.py")]
    return sorted(p for p in files if not SKIP & set(p.parts))


def test_the_scan_finds_files():
    assert len(python_files()) > 10


def test_every_file_holds_at_most_one_class():
    offenders = {}
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = [n.name for n in tree.body if isinstance(n, ast.ClassDef)]
        if len(names) > 1:
            offenders[str(path.relative_to(ROOT))] = names
    assert offenders == {}


def test_no_class_is_nested():
    offenders = []
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for outer in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
            for inner in ast.walk(outer):
                if inner is not outer and isinstance(inner, ast.ClassDef):
                    offenders.append(f"{path.relative_to(ROOT)}: {outer.name}.{inner.name}")
    assert offenders == []
