"""mobile-app-depot: get a mobile app build from a file or a store, read what it is, keep
it, and install it on a device.

    from mobile_app_depot import Shelf, Platform, add, get, install

    shelf = Shelf(Path("builds"))
    build = get(Platform.ANDROID, "org.wikipedia", "f-droid", shelf)
    install(build, "emulator-5554")

Parts, lowest first (tests/test_architecture.py keeps them so):
`errors`, `build` -> `files`, `frameworks`, `ports` -> `shelf` -> `android`, `ios`
-> `registry` -> `cli`.
"""

__version__ = "0.3.0"

from mobile_app_depot.build import Build, Platform, Release
from mobile_app_depot.errors import (
    BuildError,
    InstallFailed,
    NotABuild,
    SignInNeeded,
    StoreRefused,
    ToolMissing,
)
from mobile_app_depot.registry import add, get, install, installed, platform_of, stores
from mobile_app_depot.shelf import Shelf

__all__ = [
    "Build", "BuildError", "InstallFailed", "NotABuild", "Platform", "Release",
    "Shelf", "SignInNeeded", "StoreRefused", "ToolMissing", "__version__", "add", "get",
    "install", "installed", "platform_of", "stores",
]
