"""iOS: read IPAs and `.app` folders, get them from the App Store through ipatool, install
them with `xcrun devicectl` (a device) or `xcrun simctl` (a simulator)."""

from mobile_app_depot.build import Platform
from mobile_app_depot.ports import Kit

from .installer import DevicectlInstaller
from .lookup import StoreApp, free_app, lookup, store_ref
from .reader import IpaReader, pack_app, parse_info
from .sources import AppStoreSource

__all__ = ["KIT", "AppStoreSource", "DevicectlInstaller", "IpaReader", "StoreApp",
           "free_app", "lookup", "pack_app", "parse_info", "store_ref"]

KIT = Kit(
    platform=Platform.IOS,
    reader=IpaReader,
    sources={AppStoreSource.name: AppStoreSource},
    installer=DevicectlInstaller,
)
