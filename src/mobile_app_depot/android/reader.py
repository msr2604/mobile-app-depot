"""What an Android build is, read with `aapt2 dump badging`.

Takes one APK, a folder of split APKs (base + `split_*.apk`), or a bundle that holds them
(`.apks`, `.xapk`). The base APK is the one aapt2 reports with no `split=`.

A bundletool `.apks` may hold the app twice: as splits, and as whole APKs for phones older
than splits ("standalones") or for instant use. The splits are the ones read.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from mobile_app_depot.build import Build, Platform
from mobile_app_depot.errors import BuildError, NotABuild
from mobile_app_depot.files import is_zip, run, sha256, unpack, zip_names
from mobile_app_depot.frameworks import guess

from .tools import aapt2

BUNDLES = (".apks", ".xapk", ".apkm")
WHOLE_COPIES = ("standalones/", "instant/")      # in a bundletool .apks, besides `splits/`
OBB_NOTE = ("it comes with OBB data ({files}), extra files that some games need. They are not "
            "kept or installed, so the app may not work")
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
    """Read what aapt2 printed. Build-tools 37 says `minSdkVersion`, older ones `sdkVersion`.
    An app for both 32 and 64 bit lists one kind of CPU as `native-code` and the others as
    `alt-native-code`: it runs on all of them."""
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
        elif head in ("minSdkVersion", "sdkVersion"):
            found["min_sdk"] = rest.strip().strip("'")
        elif head in ("native-code", "alt-native-code"):
            abis += tuple(a for a in re.findall(r"'([^']+)'", rest) if a not in abis)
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
            raise NotABuild(f"{path.name}: expected one base APK, found {len(bases)}"
                            + (" (a bundle for several kinds of phone? make it for one, with "
                               "bundletool's --connected-device)" if bases else ""))
        base_apk, base = bases[0]
        if not base.package:
            raise NotABuild(f"{base_apk.name}: aapt2 found no package name")
        others = [(apk, b) for apk, b in badges if b.split]
        if any(b.package != base.package for _, b in others):
            raise NotABuild(f"{path.name}: the split APKs belong to another app")
        files = (base_apk, *sorted((apk for apk, _ in others), key=lambda p: p.name))
        abis = base.abis or tuple(a for _, b in others for a in b.abis)
        note = _obb_note(path)
        try:
            build = Build(
                platform=Platform.ANDROID, app_id=base.package,
                name=base.label or base.package, version=base.version_name,
                build_number=base.version_code, files=files,
                sha256=tuple(sha256(f) for f in files),
                framework=guess((n for f in files for n in zip_names(f)), ios=False),
                abis=abis, min_os=base.min_sdk, source="file",
                extra={"note": note} if note else {})
        except ValueError as err:
            raise NotABuild(f"{path.name}: {err}") from None
        return build

    def _apks(self, path: Path, into: Path) -> list[Path]:
        if path.is_dir():
            apks = sorted(p for p in path.glob("*.apk") if p.is_file())
        elif path.suffix.lower() in BUNDLES:
            split = any(n.startswith("splits/") for n in zip_names(path))
            apks = unpack(path, into, keep=(".apk",), skip=WHOLE_COPIES if split else ())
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


def _obb_note(path: Path) -> str:
    """What to say of the OBB data in a bundle or a folder ("" when it has none)."""
    if path.is_dir():
        names = sorted(p.name for p in path.glob("*.obb"))
    else:
        names = zip_names(path) if path.suffix.lower() in BUNDLES else []
    obbs = [n.rsplit("/", 1)[-1] for n in names if n.lower().endswith(".obb")]
    return OBB_NOTE.format(files=", ".join(obbs)) if obbs else ""
