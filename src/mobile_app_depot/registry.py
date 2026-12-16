"""The two things callers do, put together from the platforms' kits:

- `add(path)`: a build file you have -> read it -> keep it on the shelf
- `get(platform, app_id, store)`: the newest free build from a store -> read -> keep

plus `install(build, device)` and `installed(platform, app_id, device)`, which release a
device has. The only part that knows which platforms exist.
"""

import tempfile
from dataclasses import replace
from pathlib import Path

from mobile_app_depot import android, ios
from mobile_app_depot.build import Build, Platform, Release, check_app_id
from mobile_app_depot.errors import BuildError, NotABuild
from mobile_app_depot.ports import Installer, Kit, Reader, Source
from mobile_app_depot.shelf import Shelf


def kits() -> dict[Platform, Kit]:
    found = {android.KIT.platform: android.KIT}
    if ios.KIT is not None:
        found[ios.KIT.platform] = ios.KIT
    return found


def kit(platform: Platform) -> Kit:
    try:
        return kits()[platform]
    except KeyError:
        raise BuildError(f"{platform.value} builds are not supported yet") from None


def stores(platform: Platform) -> tuple[str, ...]:
    return tuple(kit(platform).sources)


def platform_of(store: str) -> Platform:
    """The platform whose store `store` is: "app-store" is iOS. Raises BuildError."""
    for platform in kits():
        if store in stores(platform):
            return platform
    known = "; ".join(f"{', '.join(stores(p))} ({p.value})" for p in kits())
    raise BuildError(f"no store named {store!r}; one of {known}")


def reader_for(path: Path) -> Reader:
    for each in kits().values():
        reader = each.reader()
        if reader.can_read(path):
            return reader
    raise NotABuild(f"{path.name} is not an app build this can read (an APK, a folder of "
                    "split APKs, an APKS/XAPK bundle" + (", an IPA or an .app folder)" if ios.KIT
                                                         else ")"))


def source(platform: Platform, store: str) -> Source:
    made = kit(platform).sources.get(store)
    if made is None:
        its = platform_of(store)         # raises when no platform has it
        raise BuildError(f"{store} is an {its.value} store, not an {platform.value} one; "
                         f"{platform.value} has {', '.join(stores(platform))}")
    return made()


def installer(platform: Platform) -> Installer:
    return kit(platform).installer()


def read(path: Path, *, into: Path) -> Build:
    """What the build at `path` is; a bundle is unpacked into `into`. Raises NotABuild."""
    if not path.exists():
        raise NotABuild(f"{path} does not exist")
    try:
        return reader_for(path).read(path, into=into)
    except OSError as err:               # no right to read it, a disk that is full...
        raise NotABuild(f"{path} could not be read: {err}") from None


def add(path: Path, shelf: Shelf, *, origin: str = "file") -> Build:
    """Read the build at `path` and keep a copy on `shelf`."""
    with tempfile.TemporaryDirectory(prefix="app-depot-", ignore_cleanup_errors=True) as work:
        return shelf.put(replace(read(path, into=Path(work)), source=origin))


def get(platform: Platform, app_id: str, store: str, shelf: Shelf) -> Build:
    """The newest free build of `app_id` in `store`: downloaded, read and kept. Where the
    store says its version first (the App Store), a build kept from it already is not
    downloaded again."""
    check_app_id(app_id)
    store_source = source(platform, store)
    offered = store_source.newest(app_id)
    for kept in reversed(shelf.all(platform, app_id) if offered else []):
        if (kept.version, kept.source) == (offered, store):
            return shelf.put(kept)       # now the one last added
    with tempfile.TemporaryDirectory(prefix="app-depot-", ignore_cleanup_errors=True) as work:
        got = store_source.fetch(app_id, into=Path(work) / "download")
        build = read(got, into=Path(work) / "unpacked")
        if (build.platform, build.app_id) != (platform, app_id):
            raise NotABuild(f"{store} gave {build.app_id}, not {app_id}")
        return shelf.put(replace(build, source=store))


def install(build: Build, device: str) -> None:
    installer(build.platform).install(build, device)


def installed(platform: Platform, app_id: str, device: str) -> Release | None:
    """The release of `app_id` on `device`, or None when the app is not there."""
    return installer(platform).installed(app_id, device)
