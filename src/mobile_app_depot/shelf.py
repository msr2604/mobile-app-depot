"""Where builds are kept. Uses `build`, `files`, `errors`.

    <root>/<platform>/<app_id>/<key>/build.json    what the build is (Build.to_json)
    <root>/<platform>/<app_id>/<key>/<files>       its files, under their own names

`key` is the version, the build number and a short hash of the files, so two different
builds that share a version are both kept. Folders from version 0.2.0 are named by the
build number alone; they are read like the others (what is in build.json counts, not the
folder's name).

Any number of processes may keep and read builds at once: a build is copied into a
`.partial` folder of its own, then renamed into place whole. A folder that is damaged is
passed over with a warning, so it never hides the other builds.
"""

import contextlib
import json
import logging
import os
import shutil
import time
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mobile_app_depot.build import APP_ID, Build, Platform, check_app_id
from mobile_app_depot.errors import BuildError
from mobile_app_depot.files import sha256

MANIFEST = "build.json"
KEPT_AT = "kept_at"             # in build.json: when the build was last added, in UTC
PARTIAL = ".partial"            # the end of the name of a folder still being filled
LEFT_OVER = 24 * 3600           # seconds after which a .partial folder is a dead one's

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Shelf:
    root: Path

    def folder(self, platform: Platform, app_id: str, key: str) -> Path:
        safe_key = "".join(c if c.isalnum() or c in "._-" else "_" for c in key)
        return self._app(platform, app_id) / (safe_key if safe_key.strip(".") else "unknown")

    def put(self, build: Build) -> Build:
        """Keep `build` (copying its files in) and return it as kept. A build whose files
        are kept already is not copied again: it becomes the one last added."""
        here = self.folder(build.platform, build.app_id, build.key)
        try:
            for folder, kept, _ in self._found(build.platform, build.app_id):
                if kept.sha256 == build.sha256:
                    # what was read now counts: an older version may have read less
                    again = replace(build, files=kept.files)
                    _write_manifest(folder, again)
                    return again
            here.parent.mkdir(parents=True, exist_ok=True)
            _remove_left_over(here.parent)
            return self._copy(build, here)
        except OSError as err:
            raise BuildError(f"{build.app_id} {build.release} could not be kept in "
                             f"{here.parent}: {err.strerror or err}") from None

    def get(self, platform: Platform, app_id: str, key: str) -> Build | None:
        """The build kept in the folder `key`, or None. Raises BuildError if damaged."""
        found = self._read(self.folder(platform, app_id, key))
        return found[0] if found else None

    def latest(self, platform: Platform, app_id: str) -> Build | None:
        """The newest kept release of `app_id` (see `Release.order`), or None. Of two builds
        of one release, the one added last."""
        builds = self.all(platform, app_id)
        return builds[-1] if builds else None

    def all(self, platform: Platform, app_id: str) -> list[Build]:
        """Every kept build of `app_id` that can be read, oldest first."""
        found = sorted(self._found(platform, app_id), key=lambda f: (f[1].release.order, f[2]))
        return [build for _, build, _ in found]

    def apps(self, platform: Platform) -> list[str]:
        """The ids of the apps that have a folder here."""
        top = self.root / platform.value
        return sorted(d.name for d in _folders(top) if APP_ID.fullmatch(d.name))

    def _app(self, platform: Platform, app_id: str) -> Path:
        return self.root / platform.value / check_app_id(app_id)

    def _copy(self, build: Build, here: Path) -> Build:
        tmp = here.with_name(uuid.uuid4().hex + PARTIAL)       # nobody else's
        tmp.mkdir()
        try:
            for src, digest in zip(build.files, build.sha256, strict=True):
                dst = tmp / src.name
                shutil.copyfile(src, dst)
                if sha256(dst) != digest:
                    raise BuildError(f"{src.name} changed while it was being kept")
            kept = build.moved(tuple(here / f.name for f in build.files))
            _write_manifest(tmp, kept)
            self._place(tmp, here)
            return kept
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def _place(self, tmp: Path, here: Path) -> None:
        """Rename `tmp` to `here`. The name holds a hash of the files, so a folder already
        there is this same build: just kept by another process (then that one stays), or
        damaged (then it makes way)."""
        for tries_left in reversed(range(5)):       # others may be doing the same
            try:
                os.replace(tmp, here)
                return
            except OSError:
                if self._whole(here):
                    return
                if not tries_left:
                    raise
                old = here.with_name(uuid.uuid4().hex + PARTIAL)
                with contextlib.suppress(FileNotFoundError):
                    os.replace(here, old)
                shutil.rmtree(old, ignore_errors=True)

    def _whole(self, folder: Path) -> bool:
        try:
            return self._read(folder) is not None
        except BuildError:
            return False

    def _found(self, platform: Platform, app_id: str) -> list[tuple[Path, Build, str]]:
        """Each kept build that can be read: its folder, the build, when it was added."""
        found = []
        for folder in _folders(self._app(platform, app_id)):
            try:
                read = self._read(folder)
            except BuildError as err:
                log.warning("%s; it is passed over", err)
                continue
            if read:
                found.append((folder, *read))
        return found

    def _read(self, folder: Path) -> tuple[Build, str] | None:
        """The build in `folder` and when it was added; None when none is there."""
        manifest = folder / MANIFEST
        try:
            data: Any = json.loads(manifest.read_text(encoding="utf-8"))
            build = Build.from_json(data, folder)
            added = data.get(KEPT_AT) or _when(manifest.stat().st_mtime)
        except (FileNotFoundError, NotADirectoryError):
            return None
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as err:
            raise BuildError(f"{manifest} is damaged ({type(err).__name__}: {err})") from None
        if not all(f.is_file() for f in build.files):
            raise BuildError(f"{folder} is missing some of its files; remove it and add "
                             "the build again")
        return build, str(added)


def _folders(top: Path) -> list[Path]:
    """The folders in `top`, without those still being filled."""
    try:
        return sorted(d for d in top.iterdir() if d.is_dir() and not d.name.endswith(PARTIAL))
    except (FileNotFoundError, NotADirectoryError):
        return []


def _when(seconds: float) -> str:
    """A time as text that sorts in order."""
    return datetime.fromtimestamp(seconds, UTC).isoformat(timespec="microseconds")


def _write_manifest(folder: Path, build: Build) -> None:
    """build.json written whole: a reader sees the old one or the new one."""
    tmp = folder / f".{uuid.uuid4().hex}.tmp"
    data = {**build.to_json(), KEPT_AT: _when(time.time())}
    try:
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, folder / MANIFEST)
    finally:
        tmp.unlink(missing_ok=True)


def _remove_left_over(app: Path) -> None:
    """Clear away what a process that was killed left half copied (it can be gigabytes)."""
    for folder in app.glob(f"*{PARTIAL}"):
        try:
            dead = time.time() - folder.stat().st_mtime > LEFT_OVER
        except OSError:
            continue
        if dead:
            shutil.rmtree(folder, ignore_errors=True)
