"""mobile-app-builds: get a mobile app build from a file or a store, read what it is, keep
it, and install it on a device.

    from mobile_app_builds import Shelf, Platform, add, get, install

    shelf = Shelf(Path("builds"))
    build = get(Platform.ANDROID, "org.wikipedia", "f-droid", shelf)
    install(build, "emulator-5554")

Parts, lowest first (tests/test_architecture.py keeps them so):
`errors`, `build` -> `files`, `frameworks`, `ports` -> `shelf` -> `android`, `ios`
-> `registry` -> `cli`.
"""

__version__ = "0.1.0"

from mobile_app_builds.build import Build, Platform
from mobile_app_builds.errors import (
    BuildError,
    InstallFailed,
    NotABuild,
    SignInNeeded,
    StoreRefused,
    ToolMissing,
)
from mobile_app_builds.registry import add, get, install, stores
from mobile_app_builds.shelf import Shelf

__all__ = [
    "Build", "BuildError", "InstallFailed", "NotABuild", "Platform", "Shelf",
    "SignInNeeded", "StoreRefused", "ToolMissing", "__version__", "add", "get", "install",
    "stores",
]
