import zipfile
from pathlib import Path

import pytest

from helpers import BASE, BASE_37, SPLIT, apk, fake_aapt2, fake_tool
from mobile_app_depot import NotABuild, Platform, Release
from mobile_app_depot.android import AdbInstaller, ApkeepSource, ApkReader, parse_badging
from mobile_app_depot.build import Build
from mobile_app_depot.errors import InstallFailed, SignInNeeded, StoreRefused


def test_badging_is_read() -> None:
    b = parse_badging(BASE)
    assert (b.package, b.version_code, b.version_name, b.label, b.min_sdk, b.split) == (
        "org.example.app", "42", "1.2.3", "Example", "24", "")
    assert b.abis == ("arm64-v8a", "x86_64")
    assert parse_badging(SPLIT).split == "config.xxhdpi"


def test_badging_of_build_tools_37_is_read() -> None:
    b = parse_badging(BASE_37)
    assert (b.package, b.version_code, b.label, b.min_sdk) == (
        "org.example.app", "42", "Example", "24")
    assert b.abis == ("x86_64", "arm64-v8a", "armeabi-v7a", "x86")


def test_one_apk(tmp_path: Path) -> None:
    file = apk(tmp_path / "app.apk", "lib/arm64-v8a/libflutter.so")
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {"app.apk": BASE}))
    assert reader.can_read(file)
    build = reader.read(file, into=tmp_path / "work")
    assert (build.app_id, build.name, build.version, build.build_number) == (
        "org.example.app", "Example", "1.2.3", "42")
    assert build.framework == "flutter"
    assert build.files == (file,)
    assert len(build.sha256[0]) == 64


def test_a_bundle_of_splits_is_unpacked_base_first(tmp_path: Path) -> None:
    base, split = apk(tmp_path / "x" / "base.apk"), apk(tmp_path / "x" / "split_config.apk")
    bundle = tmp_path / "app.xapk"
    with zipfile.ZipFile(bundle, "w") as z:
        z.write(split, "split_config.apk")
        z.write(base, "base.apk")
        z.writestr("icon.png", b"\0")
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {"base.apk": BASE,
                                                     "split_config.apk": SPLIT}))
    build = reader.read(bundle, into=tmp_path / "work")
    assert [f.name for f in build.files] == ["base.apk", "split_config.apk"]
    assert all(f.parent == tmp_path / "work" for f in build.files)


def test_a_bundle_cannot_write_outside_its_folder(tmp_path: Path) -> None:
    bundle = tmp_path / "evil.apks"
    with zipfile.ZipFile(bundle, "w") as z:
        z.writestr("../../.bashrc.apk", b"x")
    with pytest.raises(NotABuild):
        ApkReader("/bin/false").read(bundle, into=tmp_path / "work")
    assert not (tmp_path / ".bashrc.apk").exists()


def test_not_one_base_is_refused(tmp_path: Path) -> None:
    folder = tmp_path / "splits"
    apk(folder / "a.apk")
    apk(folder / "b.apk")
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {"a.apk": SPLIT, "b.apk": SPLIT}))
    with pytest.raises(NotABuild, match="one base"):
        reader.read(folder, into=tmp_path / "work")


def test_a_file_that_is_not_an_apk(tmp_path: Path) -> None:
    text = tmp_path / "notes.apk"
    text.write_text("hello")
    assert not ApkReader("/bin/false").can_read(text)


def bundle_of(path: Path, *names: str) -> Path:
    """A bundle whose `.apk` members are zips (as APKs are)."""
    part = apk(path.parent / "part" / "part.apk")
    with zipfile.ZipFile(path, "w") as z:
        for name in names:
            z.write(part, name) if name.endswith(".apk") else z.writestr(name, b"\0")
    return path


def test_a_bundletool_file_is_read_by_its_splits(tmp_path: Path) -> None:
    bundle = bundle_of(tmp_path / "app.apks", "toc.pb", "splits/base-master.apk",
                       "splits/base-xxhdpi.apk", "standalones/standalone-x86.apk",
                       "instant/instant-base-master.apk")
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {
        "instant-base-master.apk": BASE, "base-master.apk": BASE, "base-xxhdpi.apk": SPLIT,
        "standalone-x86.apk": BASE}))
    build = reader.read(bundle, into=tmp_path / "work")
    assert [f.name for f in build.files] == ["base-master.apk", "base-xxhdpi.apk"]


def test_a_bundletool_file_for_old_phones_only(tmp_path: Path) -> None:
    bundle = bundle_of(tmp_path / "app.apks", "standalones/standalone.apk")
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {"standalone.apk": BASE}))
    assert len(reader.read(bundle, into=tmp_path / "work").files) == 1


def test_obb_data_that_is_left_out_is_said(tmp_path: Path) -> None:
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {"base.apk": BASE}))
    plain = bundle_of(tmp_path / "plain.xapk", "base.apk")
    assert reader.read(plain, into=tmp_path / "a").extra == {}
    game = bundle_of(tmp_path / "game.xapk", "base.apk",
                     "Android/obb/org.example.app/main.42.org.example.app.obb")
    note = reader.read(game, into=tmp_path / "b").extra["note"]
    assert "OBB data (main.42.org.example.app.obb)" in note
    assert "not kept or installed" in note


def test_fdroid_fetch_returns_the_file(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path / "bin", "apkeep", 'echo x > "$5/$2.apk"; echo ok\n')
    got = ApkeepSource("f-droid", tool).fetch("org.example.app", into=tmp_path / "dl")
    assert got == tmp_path / "dl" / "org.example.app.apk"


def test_store_says_nothing_is_refused(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path / "bin", "apkeep", "echo 'checkin failed'\n")
    with pytest.raises(StoreRefused, match="limit"):
        ApkeepSource("f-droid", tool).fetch("org.example.app", into=tmp_path / "dl")


def test_google_play_without_its_sign_in_file(tmp_path: Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APKEEP_INI", str(tmp_path / "none.ini"))
    with pytest.raises(SignInNeeded):
        ApkeepSource("google-play", "/bin/false").fetch("org.example.app", into=tmp_path)


def test_an_app_id_is_checked_before_any_command(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="app id"):
        ApkeepSource("f-droid", "/bin/false").fetch("x; rm -rf /", into=tmp_path)


def _build(tmp_path: Path, n: int, abis: tuple[str, ...] = ()) -> Build:
    files = tuple(apk(tmp_path / f"{i}.apk") for i in range(n))
    return Build(Platform.ANDROID, "org.example.app", "Example", "1", "1", files,
                 tuple("0" * 64 for _ in files), abis=abis)


def test_install_one_or_many(tmp_path: Path) -> None:
    log = tmp_path / "adb.log"
    tool = fake_tool(tmp_path / "bin", "adb",
                     f'echo "$@" >> {log}\ncase "$*" in *getprop*) echo x86_64,arm64-v8a;; '
                     f'*) echo Success;; esac\n')
    AdbInstaller(tool).install(_build(tmp_path, 1, ("arm64-v8a",)), "emulator-5554")
    AdbInstaller(tool).install(_build(tmp_path, 2), "emulator-5554")
    said = log.read_text().splitlines()
    assert said[1].startswith("-s emulator-5554 install -r ")
    assert said[2].startswith("-s emulator-5554 install-multiple -r ")


def test_install_refuses_code_for_another_cpu(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path / "bin", "adb", "echo x86_64\n")
    with pytest.raises(InstallFailed, match="native code"):
        AdbInstaller(tool).install(_build(tmp_path, 1, ("armeabi-v7a",)), "")


# --- which release a phone has

DUMPSYS = """Key Set Manager:
  [org.example.app]
Packages:
  Package [org.example.app] (4f2a1c):
    versionCode=42 minSdk=24 targetSdk=37
    versionName=1.2.3 beta
Hidden system packages:
  Package [org.example.app] (99aa00):
    versionCode=7 minSdk=24 targetSdk=30
    versionName=1.0"""


def phone(tmp_path: Path, dumpsys: str) -> AdbInstaller:
    return AdbInstaller(fake_tool(tmp_path / "bin", "adb", f"""case "$*" in
  *"pm list"*) echo package:org.example.app.beta; echo package:org.example.app;;
  *dumpsys*) cat <<'EOF'
{dumpsys}
EOF
;; esac
"""))


def test_the_release_on_a_phone(tmp_path: Path) -> None:
    adb = phone(tmp_path, DUMPSYS)
    assert adb.installed("org.example.app", "emulator-5554") == Release("1.2.3 beta", "42")
    assert adb.installed("org.example", "emulator-5554") is None
    unnamed = phone(tmp_path, "  Package [org.example.app] (1):\n    versionCode=3 minSdk=1\n"
                              "    versionName=null")
    assert unnamed.installed("org.example.app", "") == Release("", "3")
