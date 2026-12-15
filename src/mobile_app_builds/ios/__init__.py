"""iOS: read IPAs, get them from the App Store through ipatool, install them on a device
with `xcrun devicectl`.

Not built yet: KIT is None until it is, and the registry then says iOS is not supported.
It will give the same three parts as android/ (a Reader, Sources by name, an Installer)
as a `Kit` named KIT.
"""

from mobile_app_builds.ports import Kit

KIT: Kit | None = None
