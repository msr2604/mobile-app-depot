"""What an Android build is, read with `aapt2 dump badging`.

Takes one APK, a folder of split APKs (base + `split_*.apk`), or a bundle that holds them
(`.apks`, `.xapk`). The base APK is the one aapt2 reports with no `split=`.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from mobile_app_builds.build import Build, Platform
from mobile_app_builds.errors import BuildError, NotABuild
from mobile_app_builds.files import is_zip, run, sha256, unpack, zip_names
from mobile_app_builds.frameworks import guess

from .tools import aapt2

BUNDLES = (".apks", ".xapk", ".apkm")
_FIELD = re.compile(r"(\w[\w-]*)='([^']*)'")


@dataclass(frozen=True)
class Badging:
    """The parts of `aapt2 dump badging` this package uses."""
    package: str = ""
    version_code: str = ""
    version_name: str = ""
    split: str = ""
    label: str = ""
    min_sdk: str = ""
    abis: tuple[str, ...] = field(default=())


def parse_badging(text: str) -> Badging:
    found: dict[str, str] = {}
    abis: tuple[str, ...] = ()
    for line in text.splitlines():
        head, _, rest = line.partition(":")
        if head == "package":
            fields = dict(_FIELD.findall(rest))
            found.update(package=fields.get("name", ""), version_code=fields.get(
                "versionCode", ""), version_name=fields.get("versionName", ""),
                split=fields.get("split", ""))
        elif head == "application-label" and "label" not in found:
            found["label"] = rest.strip().strip("'")
        elif head == "sdkVersion":
            found["min_sdk"] = rest.strip().strip("'")
        elif head == "native-code":
            abis = tuple(re.findall(r"'([^']+)'", rest))
    return Badging(**found, abis=abis)


class ApkReader:
    platform = Platform.ANDROID

    def __init__(self, tool: str | None = None) -> None:
        self._tool = tool

    def can_read(self, path: Path) -> bool:
        if path.is_dir():
            return any(path.glob("*.apk"))
        return path.suffix.lower() in (".apk", *BUNDLES) and is_zip(path)

    def read(self, path: Path, *, into: Path) -> Build:
        apks = self._apks(path, into)
        badges = [(apk, self._badging(apk)) for apk in apks]
        bases = [(apk, b) for apk, b in badges if not b.split]
        if len(bases) != 1:
            raise NotABuild(f"{path.name}: expected one base APK, found {len(bases)}")
        base_apk, base = bases[0]
        if not base.package:
            raise NotABuild(f"{base_apk.name}: aapt2 found no package name")
        others = [(apk, b) for apk, b in badges if b.split]
        if any(b.package != base.package for _, b in others):
            raise NotABuild(f"{path.name}: the split APKs belong to another app")
        files = (base_apk, *sorted((apk for apk, _ in others), key=lambda p: p.name))
        abis = base.abis or tuple(a for _, b in others for a in b.abis)
        try:
            build = Build(
                platform=Platform.ANDROID, app_id=base.package,
                name=base.label or base.package, version=base.version_name,
                build_number=base.version_code, files=files,
                sha256=tuple(sha256(f) for f in files),
                framework=guess((n for f in files for n in zip_names(f)), ios=False),
                abis=abis, min_os=base.min_sdk, source="file")
        except ValueError as err:
            raise NotABuild(f"{path.name}: {err}") from None
        return build

    def _apks(self, path: Path, into: Path) -> list[Path]:
        if path.is_dir():
            apks = sorted(p for p in path.glob("*.apk") if p.is_file())
        elif path.suffix.lower() in BUNDLES:
            apks = unpack(path, into, keep=(".apk",))
        else:
            apks = [path]
        if not apks or not all(is_zip(a) for a in apks):
            raise NotABuild(f"{path.name}: no readable APK in it")
        return apks

    def _badging(self, apk: Path) -> Badging:
        try:
            text = run([self._tool or aapt2(), "dump", "badging", str(apk)], timeout=120,
                       what="aapt2 dump badging")
        except BuildError as err:
            raise NotABuild(f"{apk.name} is not an APK aapt2 can read: {err}") from None
        return parse_badging(text)
