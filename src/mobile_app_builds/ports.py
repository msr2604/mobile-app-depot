"""The three jobs, as interfaces. Each platform gives one of each; tests give stand-ins.

- `Reader`: what is this file? (an APK, a folder of splits, an IPA) -> a `Build`
- `Source`: get an app's file from somewhere (a store, a mirror) into a folder
- `Installer`: put a `Build` on a device, and tell whether an app is there

Keeping them apart means a new store is one new `Source`, and a new kind of device is one
new `Installer`, with nothing else changed.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from mobile_app_builds.build import Build, Platform


@runtime_checkable
class Reader(Protocol):
    platform: Platform

    def can_read(self, path: Path) -> bool:
        """`path` looks like this platform's kind of build (by its name and first bytes)."""
        ...

    def read(self, path: Path, *, into: Path) -> Build:
        """What the build at `path` is. A bundle (APKS, XAPK) is unpacked into `into`;
        a plain file is read where it is. Raises NotABuild."""
        ...


@runtime_checkable
class Source(Protocol):
    name: str                         # "f-droid", "google-play", "app-store"...
    platform: Platform

    def fetch(self, app_id: str, *, into: Path) -> Path:
        """Download the newest free build of `app_id` into the folder `into`, and return
        the file (or folder of splits) to hand to a Reader. Raises SignInNeeded,
        StoreRefused or ToolMissing; never retries a refusal."""
        ...


@runtime_checkable
class Installer(Protocol):
    platform: Platform

    def installed(self, app_id: str, device: str) -> bool:
        ...

    def install(self, build: Build, device: str) -> None:
        """Install (or replace) `build` on `device`. Raises InstallFailed."""
        ...


@dataclass(frozen=True)
class Kit:
    """All one platform gives: its reader, its stores by name, its installer. Each platform
    package (android, ios) has one, named KIT; the registry knows nothing else of them."""
    platform: Platform
    reader: Callable[[], Reader]
    sources: Mapping[str, Callable[[], Source]]
    installer: Callable[[], Installer]
