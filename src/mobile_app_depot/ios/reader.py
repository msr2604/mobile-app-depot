"""What an iOS build is, read from its Info.plist with `plistlib`.

Takes an `.ipa` (a zip holding `Payload/<Name>.app/`) or a built `.app` folder. A folder
is packed into an IPA in `into`, so a build is always one file the shelf can keep.

`extra` notes two things the installer needs:
- `fairplay`: "yes" for an App Store build (it has `SC_Info/`). Such a build is encrypted
  for the Apple ID that got it and runs only on a real device signed into that Apple ID.
- `platforms`: CFBundleSupportedPlatforms, e.g. "iPhoneOS" (a device) or
  "iPhoneSimulator" (a simulator).
"""

import os
import plistlib
import re
import stat
import zipfile
from pathlib import Path
from typing import Any

from mobile_app_depot.build import Build, Platform, Release
from mobile_app_depot.errors import NotABuild
from mobile_app_depot.files import MAX_MEMBERS, is_zip, sha256, zip_names, zip_read
from mobile_app_depot.frameworks import guess

_APP_PLIST = re.compile(r"Payload/([^/]+\.app)/Info\.plist")


def parse_info(data: bytes) -> dict[str, Any]:
    """An Info.plist, binary or XML. Raises NotABuild."""
    try:
        info = plistlib.loads(data)
    except Exception as err:     # a broken one raises almost anything, ExpatError included
        raise NotABuild(f"Info.plist cannot be read: {err}") from None
    if not isinstance(info, dict):
        raise NotABuild("Info.plist is not a dictionary")
    return info


class IpaReader:
    platform = Platform.IOS

    def can_read(self, path: Path) -> bool:
        if path.is_dir():
            return path.suffix.lower() == ".app" and (path / "Info.plist").is_file()
        return path.suffix.lower() == ".ipa" and is_zip(path)

    def read(self, path: Path, *, into: Path) -> Build:
        ipa = pack_app(path, into) if path.is_dir() else path
        names = zip_names(ipa)
        plists = [m.group(1) for n in names if (m := _APP_PLIST.fullmatch(n))]
        if len(plists) != 1:
            raise NotABuild(f"{path.name}: expected one Payload/<Name>.app, found "
                            f"{len(plists)}")
        app = f"Payload/{plists[0]}/"
        info = parse_info(zip_read(ipa, f"{app}Info.plist"))
        bundle_id = _text(info, "CFBundleIdentifier")
        if not bundle_id:
            raise NotABuild(f"{path.name}: Info.plist has no CFBundleIdentifier")
        platforms = info.get("CFBundleSupportedPlatforms", [])
        extra = {"fairplay": "yes" if any(n.startswith(f"{app}SC_Info/") for n in names)
                 else "no"}
        if isinstance(platforms, list) and platforms:
            extra["platforms"] = ",".join(str(p) for p in platforms)
        release = release_of(info)
        try:
            return Build(
                platform=Platform.IOS, app_id=bundle_id,
                name=_text(info, "CFBundleDisplayName") or _text(info, "CFBundleName")
                or bundle_id,
                version=release.version, build_number=release.build_number,
                files=(ipa,), sha256=(sha256(ipa),),
                framework=guess((n[len(app) - 1:] for n in names if n.startswith(app)),
                                ios=True),
                min_os=_text(info, "MinimumOSVersion"), source="file", extra=extra)
        except ValueError as err:
            raise NotABuild(f"{path.name}: {err}") from None


def release_of(info: dict[str, Any]) -> Release:
    return Release(_text(info, "CFBundleShortVersionString"), _text(info, "CFBundleVersion"))


def _text(info: dict[str, Any], key: str) -> str:
    value = info.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def pack_app(app: Path, into: Path) -> Path:
    """The `.app` folder `app` as `into/<Name>.ipa`, links and file modes kept. A link is
    stored as a link (never followed), so nothing outside the folder is packed."""
    into.mkdir(parents=True, exist_ok=True)
    ipa = into / f"{app.stem}.ipa"
    try:
        # dates before 1980 do not fit in a zip: they are moved to 1980, not refused
        with zipfile.ZipFile(ipa, "x", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            _pack(app, z)
    except OSError as err:
        raise NotABuild(f"{app.name} could not be packed: {err}") from None
    return ipa


def _pack(app: Path, z: zipfile.ZipFile) -> None:
    count = 0
    for folder, dirs, files in os.walk(app):
        dirs.sort()
        here = Path(folder)
        for name in sorted(files) + [d for d in dirs if (here / d).is_symlink()]:
            count += 1
            if count > 50 * MAX_MEMBERS:
                raise NotABuild(f"{app.name} has too many files to be an app")
            full = here / name
            inside = f"Payload/{app.name}/{full.relative_to(app).as_posix()}"
            if full.is_symlink():
                entry = zipfile.ZipInfo(inside)
                entry.external_attr = (stat.S_IFLNK | 0o755) << 16
                z.writestr(entry, os.readlink(full))
            else:
                z.write(full, inside)
