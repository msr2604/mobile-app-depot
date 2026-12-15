"""Where builds are kept, so a store is asked once per version. Uses `build`, `files`, `errors`.

    <root>/<platform>/<app_id>/<key>/build.json    what the build is (Build.to_json)
    <root>/<platform>/<app_id>/<key>/<files>       its files, under their own names

`key` is the build number (else the version). A build already on the shelf with the same
files is kept as it is; one with the same key but other files is refused, since a store
never ships two different builds under one build number.
"""

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from mobile_app_builds.build import Build, Platform, check_app_id
from mobile_app_builds.errors import BuildError
from mobile_app_builds.files import sha256

MANIFEST = "build.json"


@dataclass(frozen=True)
class Shelf:
    root: Path

    def folder(self, platform: Platform, app_id: str, key: str) -> Path:
        safe_key = "".join(c if c.isalnum() or c in "._-" else "_" for c in key) or "unknown"
        return self.root / platform.value / check_app_id(app_id) / safe_key

    def put(self, build: Build) -> Build:
        """Keep `build` (copying its files in) and return it as kept."""
        here = self.folder(build.platform, build.app_id, build.key)
        kept = self._read(here)
        if kept is not None:
            if kept.sha256 != build.sha256:
                raise BuildError(f"{build.app_id} {build.key} is already kept with other "
                                 f"files ({here}); remove that folder to replace it")
            return kept
        tmp = here.with_name(here.name + ".partial")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        files = tuple(tmp / f.name for f in build.files)
        for src, dst, digest in zip(build.files, files, build.sha256, strict=True):
            shutil.copyfile(src, dst)
            if sha256(dst) != digest:
                shutil.rmtree(tmp, ignore_errors=True)
                raise BuildError(f"{src.name} changed while it was being kept")
        moved = build.moved(tuple(here / f.name for f in build.files))
        (tmp / MANIFEST).write_text(json.dumps(moved.to_json(), indent=2) + "\n",
                                    encoding="utf-8")
        os.replace(tmp, here)
        return moved

    def get(self, platform: Platform, app_id: str, key: str) -> Build | None:
        return self._read(self.folder(platform, app_id, key))

    def latest(self, platform: Platform, app_id: str) -> Build | None:
        """The kept build of `app_id` with the highest build number (numbers compare as
        numbers), or None."""
        builds = self.all(platform, app_id)
        return max(builds, key=_order) if builds else None

    def all(self, platform: Platform, app_id: str) -> list[Build]:
        top = self.root / platform.value / check_app_id(app_id)
        if not top.is_dir():
            return []
        found = (self._read(d) for d in sorted(top.iterdir()) if d.is_dir())
        return [b for b in found if b is not None]

    def _read(self, folder: Path) -> Build | None:
        manifest = folder / MANIFEST
        if not manifest.is_file():
            return None
        try:
            build = Build.from_json(json.loads(manifest.read_text(encoding="utf-8")), folder)
        except (ValueError, KeyError, TypeError) as err:
            raise BuildError(f"{manifest} is damaged: {err}") from None
        if not all(f.is_file() for f in build.files):
            raise BuildError(f"{folder} is missing some of its files; remove it and add "
                             "the build again")
        return build


def _order(build: Build) -> tuple[int, str]:
    number = build.build_number
    return (int(number), "") if number.isdigit() else (-1, build.key)
