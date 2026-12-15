import zipfile
from pathlib import Path

import pytest

from helpers import BASE, SPLIT, apk, fake_aapt2, fake_tool
from mobile_app_builds import NotABuild, Platform, Shelf
from mobile_app_builds.android import AdbInstaller, ApkeepSource, ApkReader, parse_badging
from mobile_app_builds.build import Build
from mobile_app_builds.errors import InstallFailed, SignInNeeded, StoreRefused


def test_badging_is_read() -> None:
    b = parse_badging(BASE)
    assert (b.package, b.version_code, b.version_name, b.label, b.min_sdk, b.split) == (
        "org.example.app", "42", "1.2.3", "Example", "24", "")
    assert b.abis == ("arm64-v8a", "x86_64")
    assert parse_badging(SPLIT).split == "config.xxhdpi"


def test_one_apk(tmp_path: Path) -> None:
    file = apk(tmp_path / "app.apk", "lib/arm64-v8a/libflutter.so")
    reader = ApkReader(fake_aapt2(tmp_path / "bin", {"app.apk": BASE}))
    assert reader.can_read(file)
    build = reader.read(file, into=tmp_path / "work")
    assert (build.app_id, build.name, build.version, build.key) == (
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


def test_shelf_keeps_a_build_once(tmp_path: Path) -> None:
    file = apk(tmp_path / "app.apk")
    build = ApkReader(fake_aapt2(tmp_path / "bin", {"app.apk": BASE})).read(
        file, into=tmp_path / "w")
    shelf = Shelf(tmp_path / "shelf")
    kept = shelf.put(build)
    assert kept.files[0].parent == tmp_path / "shelf" / "android" / "org.example.app" / "42"
    assert shelf.put(build) == kept
    assert shelf.latest(Platform.ANDROID, "org.example.app") == kept
    other = Build(**{**build.__dict__, "sha256": ("0" * 64,)})
    with pytest.raises(Exception, match="already kept"):
        shelf.put(other)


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
