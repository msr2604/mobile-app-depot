"""Android: read APKs with aapt2, get them through apkeep, install them with adb."""

from functools import partial

from mobile_app_builds.build import Platform
from mobile_app_builds.ports import Kit

from .installer import AdbInstaller
from .reader import ApkReader, parse_badging
from .sources import STORES, ApkeepSource

__all__ = ["KIT", "STORES", "AdbInstaller", "ApkReader", "ApkeepSource", "parse_badging"]

KIT = Kit(
    platform=Platform.ANDROID,
    reader=ApkReader,
    sources={name: partial(ApkeepSource, name) for name in STORES},
    installer=AdbInstaller,
)
