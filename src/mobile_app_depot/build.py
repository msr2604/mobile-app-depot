"""What a build is: the plain data every other part passes around. Uses nothing else here.

A `Build` is one version of one app for one platform, as files on disk: one APK, a base
APK with its splits, or one IPA. It says what the files are (the app's id, name and
version, read from the files themselves, never guessed from a file name) and how to check
them again (a SHA-256 per file).
"""

import hashlib
import re
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Any

# An Android package or an iOS bundle id: letters, digits, `_` and `-`, dot-separated.
# Checked before an id reaches any command or folder name.
APP_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)+")


class Platform(StrEnum):
    ANDROID = "android"
    IOS = "ios"


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._]", "_", text)[:40] or "none"


def check_app_id(app_id: str) -> str:
    """`app_id` if it looks like com.example.app, else ValueError."""
    if not APP_ID.fullmatch(app_id) or len(app_id) > 255:
        raise ValueError(f"not an app id like com.example.app: {app_id!r}")
    return app_id


@dataclass(frozen=True)
class Release:
    """Which version of an app this is: the one people see, and the build number under it."""
    version: str                     # versionName / CFBundleShortVersionString
    build_number: str                # versionCode / CFBundleVersion
    # Android's build number goes up with every release and alone says which is newer; its
    # version is free text ("2.7.50621", then "r/50622"). Apple's may begin again at 1 with
    # each version, so there the version comes first.
    by_number: bool = field(default=False, compare=False)

    @property
    def order(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Sorts the releases of one app, oldest first: by version, then build number (the
        other way round when `by_number`). Only numbers count, part by part, so 1.9 is
        before 1.10 and no number is ever compared with a word. Of a version like
        "1.2-beta" only "1.2" counts."""
        found = re.search(r"[0-9]+(?:\.[0-9]+)*", self.version)
        version, number = _numbers(found.group() if found else ""), _numbers(self.build_number)
        return (number, version) if self.by_number else (version, number)

    def __str__(self) -> str:
        return f"{self.version or 'no version'} ({self.build_number or 'no build number'})"


def _numbers(text: str) -> tuple[int, ...]:
    """The numbers in `text`, without zeros at the end: 1.0 and 1.0.0 are the same."""
    # 18 digits at most: Python refuses to turn a very long text into a number
    parts = [int(n) for n in re.findall(r"[0-9]{1,18}", text)]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


@dataclass(frozen=True)
class Build:
    platform: Platform
    app_id: str                      # Android package or iOS bundle id
    name: str                        # the name people see under the icon
    version: str                     # versionName / CFBundleShortVersionString
    build_number: str                # versionCode / CFBundleVersion
    files: tuple[Path, ...]          # the main file first (base APK, IPA), then splits
    sha256: tuple[str, ...]          # one per file, same order
    framework: str = "native"        # native, flutter, react-native (from the files)
    abis: tuple[str, ...] = ()       # Android native code: arm64-v8a, x86_64... (none: any)
    min_os: str = ""                 # minSdkVersion / MinimumOSVersion
    source: str = ""                 # where it came from: "file", "f-droid", "app-store"...
    # anything else a reader found; "note" is a plain sentence for the person who adds it
    extra: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        check_app_id(self.app_id)
        if not self.files or len(self.files) != len(self.sha256):
            raise ValueError("a build has at least one file and one SHA-256 per file")

    @property
    def release(self) -> Release:
        return Release(self.version, self.build_number, self.platform is Platform.ANDROID)

    @property
    def key(self) -> str:
        """What tells the kept builds of one app apart, safe as a folder name: the version,
        the build number and a short hash of the files. The hash is needed: an app built
        again on your own machine keeps its version, and two stores may sign one version
        differently."""
        digest = hashlib.sha256("".join(self.sha256).encode()).hexdigest()[:8]
        return f"{_safe(self.version)}-{_safe(self.build_number)}-{digest}"

    def moved(self, files: tuple[Path, ...]) -> "Build":
        """The same build, its files now at `files` (same names, same order)."""
        if [f.name for f in files] != [f.name for f in self.files]:
            raise ValueError("moved files must keep their names and order")
        return replace(self, files=files)

    def to_json(self) -> dict[str, Any]:
        """For build.json. File paths are kept as names: the folder says where they are."""
        return {
            "platform": self.platform.value, "app_id": self.app_id, "name": self.name,
            "version": self.version, "build_number": self.build_number,
            "files": [f.name for f in self.files], "sha256": list(self.sha256),
            "framework": self.framework, "abis": list(self.abis), "min_os": self.min_os,
            "source": self.source, "extra": dict(self.extra),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any], folder: Path) -> "Build":
        names = [str(n) for n in data["files"]]
        if any(Path(n).name != n or n in ("", ".", "..") for n in names):
            raise ValueError("build.json names a file outside its folder")
        return cls(
            platform=Platform(data["platform"]), app_id=str(data["app_id"]),
            name=str(data.get("name", "")), version=str(data.get("version", "")),
            build_number=str(data.get("build_number", "")),
            files=tuple(folder / n for n in names),
            sha256=tuple(str(s) for s in data["sha256"]),
            framework=str(data.get("framework", "native")),
            abis=tuple(str(a) for a in data.get("abis", ())),
            min_os=str(data.get("min_os", "")), source=str(data.get("source", "")),
            extra={str(k): str(v) for k, v in dict(data.get("extra", {})).items()},
        )
