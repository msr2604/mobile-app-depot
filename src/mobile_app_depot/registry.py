"""The two things callers do, put together from the platforms' kits:

- `add(path)`: a build file you have -> read it -> keep it on the shelf
- `get(platform, app_id, store)`: the newest free build from a store -> read -> keep

plus `install(build, device)`. The only part that knows which platforms exist.
"""

import shutil
import tempfile
from dataclasses import replace
from pathlib import Path

from mobile_app_depot import android, ios
from mobile_app_depot.build import Build, Platform, check_app_id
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
        raise BuildError(f"no {platform.value} store named {store!r}; one of "
                         f"{', '.join(stores(platform))}")
    return made()


def installer(platform: Platform) -> Installer:
    return kit(platform).installer()


def add(path: Path, shelf: Shelf, *, origin: str = "file") -> Build:
    """Read the build at `path` and keep a copy on `shelf`."""
    if not path.exists():
        raise NotABuild(f"{path} does not exist")
    with tempfile.TemporaryDirectory(prefix="app-depot-") as work:
        build = reader_for(path).read(path, into=Path(work))
        return shelf.put(replace(build, source=origin))


def get(platform: Platform, app_id: str, store: str, shelf: Shelf) -> Build:
    """Download the newest free build of `app_id` from `store`, read it and keep it."""
    check_app_id(app_id)
    store_source = source(platform, store)
    work = Path(tempfile.mkdtemp(prefix="app-depot-"))
    try:
        got = store_source.fetch(app_id, into=work / "download")
        build = kit(platform).reader().read(got, into=work / "unpacked")
        if build.app_id != app_id:
            raise NotABuild(f"{store} gave {build.app_id}, not {app_id}")
        return shelf.put(replace(build, source=store))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def install(build: Build, device: str) -> None:
    installer(build.platform).install(build, device)
