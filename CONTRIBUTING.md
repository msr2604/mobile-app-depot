# Contributing

Thanks for helping! Keep it small and plain.

## 🚀 Set up and check

```bash
make setup     # a virtual environment with the dev tools
make check     # ruff, mypy (strict) and pytest: what CI runs
```

## 🧩 Rules between the parts

Each part may use only the parts listed for it. `tests/test_architecture.py` fails if
one reaches further.

| Part | May use |
|---|---|
| `errors`, `build`, `frameworks` | nothing |
| `files` | `errors` |
| `ports` | `build` |
| `shelf` | `build`, `errors`, `files` |
| `android`, `ios` | `build`, `errors`, `files`, `frameworks`, `ports`; never each other |
| `registry` | the platforms, `build`, `errors`, `ports`, `shelf` |
| `cli` | `registry`, `build`, `errors`, `shelf` |

Standard library only. Other programs (aapt2, adb, apkeep, ipatool, xcrun, ditto) are started with a fixed
argument list, never through a shell.

## ➕ A new store or platform

- A store: a class with `name`, `platform`, `newest(app_id)` (the version on offer, or ""
  if only a download tells) and `fetch(app_id, *, into)`, added to its
  platform's `KIT.sources`.
- A platform: a folder with a Reader, Sources and an Installer, and a `KIT`. Add it to
  `registry.kits()` and to the table above.

Tests use stand-in tools (small shell scripts) and never download anything.

## 🏷️ Releasing

1. Bump `__version__` in `src/mobile_app_depot/__init__.py` and `version` in
   CITATION.cff. Add a CHANGELOG entry.
2. Publish a GitHub release `vX.Y.Z`. The release workflow checks it, builds it and, once
   a maintainer approves the `pypi` environment, publishes it to PyPI.

PyPI trusts the workflow ("trusted publishing"), set up once on PyPI with: owner
`msr2604`, repository `mobile-app-depot`, workflow `release.yml`, environment `pypi`.
