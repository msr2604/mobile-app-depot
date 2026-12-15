"""The package's parts and the one-way rules between them.

- base: `errors`, `build` (nothing else)
- helpers: `files` (errors), `frameworks` (nothing), `ports` (build)
- keeping builds: `shelf` (build, errors, files)
- platforms: `android`, `ios` (build, errors, files, frameworks, ports); never each other
- the one place that knows every platform: `registry`
- the command: `cli` (registry, build, errors, shelf, and the version from __init__)
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "mobile_app_builds"
PACKAGE = "mobile_app_builds"
PLATFORM = {"build", "errors", "files", "frameworks", "ports"}

ALLOWED: dict[str, set[str]] = {
    "errors": set(),
    "build": set(),
    "files": {"errors"},
    "frameworks": set(),
    "ports": {"build"},
    "shelf": {"build", "errors", "files"},
    "android": PLATFORM,
    "ios": PLATFORM,
    "registry": {"android", "ios", "build", "errors", "ports", "shelf"},
    "cli": {"__init__", "registry", "build", "errors", "shelf"},
    "__init__": {"build", "errors", "registry", "shelf"},
    "__main__": {"cli"},
}


def _part(path: Path) -> str:
    return path.relative_to(ROOT).with_suffix("").parts[0]


def _uses(path: Path) -> set[str]:
    used: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            bits = node.module.split(".")
            if bits[0] == PACKAGE and len(bits) > 1:
                used.add(bits[1])
            elif bits[0] == PACKAGE:     # `from mobile_app_builds import android`: a part
                for alias in node.names:
                    sub = ROOT / alias.name
                    used.add(alias.name if sub.is_dir() or sub.with_suffix(".py").exists()
                             else "__init__")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bits = alias.name.split(".")
                if bits[0] == PACKAGE:
                    used.add(bits[1] if len(bits) > 1 else "__init__")
    return used


def test_every_part_uses_only_what_it_may() -> None:
    wrong = []
    for path in sorted(ROOT.rglob("*.py")):
        part = _part(path)
        assert part in ALLOWED, f"{part} is a new part: add it to ALLOWED"
        extra = _uses(path) - ALLOWED[part] - {part}
        if extra:
            wrong.append(f"{path.relative_to(ROOT)} uses {sorted(extra)}")
    assert not wrong, "\n".join(wrong)


def test_only_standard_library_and_itself() -> None:
    outside = set()
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                     [node.module] if isinstance(node, ast.ImportFrom) and node.module
                     and node.level == 0 else [])
            for name in names:
                top = name.split(".")[0]
                if top != PACKAGE and top not in sys.stdlib_module_names:
                    outside.add(top)
    assert not outside
