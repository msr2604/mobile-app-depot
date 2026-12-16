"""The shelf: which build is the newest, and what one bad folder or a second process does."""

import hashlib
import json
import logging
import multiprocessing
import os
import zipfile
import zlib
from pathlib import Path

import pytest

from helpers import BASE, apk, fake_aapt2
from mobile_app_depot import NotABuild, Platform, Release, Shelf, cli, files
from mobile_app_depot.build import Build
from mobile_app_depot.errors import BuildError

APP = "org.example.app"


def make(folder: Path, version: str, number: str, content: str = "",
         app_id: str = APP) -> Build:
    content = content or f"{version} {number}"
    digest = hashlib.sha256(content.encode()).hexdigest()
    file = folder / digest[:12] / "app.ipa"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)
    return Build(Platform.IOS, app_id, "Example", version, number, (file,), (digest,))


def newest(shelf: Shelf) -> Build:
    found = shelf.latest(Platform.IOS, APP)
    assert found is not None
    return found


# --- which is newer


@pytest.mark.parametrize(("older", "newer"), [
    (("1.0", "1.9"), ("1.0", "1.10")),
    (("1.9", "5"), ("1.10", "1")),
    (("2.0", "1"), ("2.1", "1")),
    (("2.0", "900"), ("2.1", "1")),                  # iOS build numbers may begin again
    (("1.0", "9"), ("1.0", "10")),
    (("1.0-beta", "1"), ("1.0", "2")),
    (("1.0-c0ffee", "7"), ("1.0-9a", "8")),          # a commit's hash says nothing
    (("r/50621-r-2026-12-30", "50621"), ("r/50622-r-2026-12-02", "50622")),
    (("1.0", ""), ("1.0", "1")),
    (("", ""), ("1", "")),
])
def test_releases_sort_by_number(older: tuple[str, str], newer: tuple[str, str]) -> None:
    assert Release(*older).order < Release(*newer).order


def test_android_goes_by_the_build_number_as_the_system_does() -> None:
    """Wikipedia's version names changed shape: "2.7.50621..." and then "r/50622..."."""
    old = Release("2.7.50621-r-2026-11-30", "50621", by_number=True)
    new = Release("r/50622-r-2026-12-02", "50622", by_number=True)
    assert old.order < new.order
    assert new.order < Release("1.0", "50623", by_number=True).order


def test_any_two_releases_can_be_compared() -> None:
    odd = ["", "1", "1.0", "1.a", "a.1", "beta", "..", "1..2", "9" * 5000, "\u0661.\u0662", "-"]
    sorted(Release(a, b).order for a in odd for b in odd)
    assert Release("1.0", "1").order == Release("1.0.0", "1.0").order


def test_the_newest_is_the_highest_version_whatever_the_order_added(tmp_path: Path) -> None:
    shelf = Shelf(tmp_path / "shelf")
    for version, number in [("1.10", "1"), ("1.9", "7"), ("1.9", "10")]:
        shelf.put(make(tmp_path, version, number))
    assert [str(b.release) for b in shelf.all(Platform.IOS, APP)] == [
        "1.9 (7)", "1.9 (10)", "1.10 (1)"]
    assert newest(shelf).version == "1.10"


# --- keeping


def test_a_build_is_kept_once(tmp_path: Path) -> None:
    shelf, build = Shelf(tmp_path / "shelf"), make(tmp_path, "1.0", "1")
    kept = shelf.put(build)
    assert kept.files[0].parent == shelf.folder(Platform.IOS, APP, build.key)
    assert shelf.put(build) == kept == newest(shelf) == shelf.get(Platform.IOS, APP, build.key)
    assert len(shelf.all(Platform.IOS, APP)) == 1


def test_one_release_built_twice_keeps_both_and_the_last_added_wins(tmp_path: Path) -> None:
    shelf = Shelf(tmp_path / "shelf")
    one, two = make(tmp_path, "1.0", "1", "one"), make(tmp_path, "1.0", "1", "two")
    shelf.put(one)
    shelf.put(two)
    assert len(shelf.all(Platform.IOS, APP)) == 2
    assert newest(shelf).sha256 == two.sha256
    shelf.put(one)                                   # back to the first: it is the last added
    assert newest(shelf).sha256 == one.sha256
    assert len(shelf.all(Platform.IOS, APP)) == 2


def as_kept_by_0_2_0(shelf: Shelf, build: Build) -> Path:
    here = shelf.root / "ios" / APP / build.build_number
    here.mkdir(parents=True)
    (here / "app.ipa").write_bytes(build.files[0].read_bytes())
    (here / "build.json").write_text(json.dumps(build.to_json()))
    return here


def test_a_folder_kept_by_0_2_0_is_read(tmp_path: Path) -> None:
    shelf, old = Shelf(tmp_path / "shelf"), make(tmp_path, "1.0", "7", "old")
    here = as_kept_by_0_2_0(shelf, old)
    assert newest(shelf).files == (here / "app.ipa",)
    assert shelf.put(old).files == (here / "app.ipa",)       # not kept a second time
    again = shelf.put(make(tmp_path, "1.0", "7", "built again"))
    assert newest(shelf) == again
    assert len(shelf.all(Platform.IOS, APP)) == 2


# --- what is damaged or half done


@pytest.mark.parametrize("manifest", ["", "{", "[]", "null", "{}", '{"files": 3}', "\xff"])
def test_a_damaged_build_does_not_hide_the_others(
        tmp_path: Path, manifest: str, caplog: pytest.LogCaptureFixture,
        capsys: pytest.CaptureFixture[str]) -> None:
    shelf = Shelf(tmp_path / "shelf")
    good, bad = shelf.put(make(tmp_path, "1.0", "1")), shelf.put(make(tmp_path, "2.0", "1"))
    shelf.put(make(tmp_path, "1.0", "1", app_id="org.example.other"))
    (bad.files[0].parent / "build.json").write_bytes(manifest.encode("latin-1"))
    with caplog.at_level(logging.WARNING):
        assert newest(shelf) == good
    assert "is damaged" in caplog.text
    assert cli.main(["--shelf", str(shelf.root), "list", "--platform", "ios"]) == 0
    assert "org.example.other" in capsys.readouterr().out
    with pytest.raises(BuildError, match="damaged"):
        shelf.get(Platform.IOS, APP, bad.key)
    assert shelf.put(make(tmp_path, "2.0", "1")) == newest(shelf)        # added again: whole


def test_a_folder_still_being_filled_is_not_a_build(tmp_path: Path) -> None:
    shelf = Shelf(tmp_path / "shelf")
    good = shelf.put(make(tmp_path, "1.0", "1"))
    late = shelf.put(make(tmp_path, "2.0", "1")).files[0].parent
    left = late.rename(late.with_name("2.partial"))
    assert newest(shelf) == good
    os.utime(left, (0, 0))                           # a process killed long ago
    shelf.put(make(tmp_path, "1.1", "1"))
    assert not left.exists()


def test_a_shelf_that_cannot_be_written_is_said_plainly(tmp_path: Path) -> None:
    (tmp_path / "shelf").write_text("a file, not a folder")
    with pytest.raises(BuildError, match="could not be kept"):
        Shelf(tmp_path / "shelf").put(make(tmp_path, "1.0", "1"))


def _keep(root: Path, versions: list[str], start: "multiprocessing.synchronize.Barrier",
          said: "multiprocessing.Queue[str]") -> None:
    start.wait()
    for version in versions:
        try:
            Shelf(root / "shelf").put(make(root / str(os.getpid()), version, "1"))
            Shelf(root / "shelf").latest(Platform.IOS, APP)
        except Exception as err:
            said.put(f"{type(err).__name__}: {err}")
    said.put("")


def test_processes_may_keep_the_same_builds_at_once(tmp_path: Path) -> None:
    spawn = multiprocessing.get_context("spawn")
    start, said = spawn.Barrier(4), spawn.Queue()
    versions = [f"1.{n}" for n in range(15)]
    workers = [spawn.Process(target=_keep, args=(tmp_path, versions, start, said))
               for _ in range(4)]
    for worker in workers:
        worker.start()
    errors = []
    for _ in workers:
        while error := said.get(timeout=60):
            errors.append(error)
    for worker in workers:
        worker.join()
    assert errors == []
    kept = Shelf(tmp_path / "shelf").all(Platform.IOS, APP)
    assert [b.version for b in kept] == versions
    assert not list((tmp_path / "shelf").rglob("*.partial"))


# --- odd zips: refused with a message, never a traceback


def _change(path: Path, at: bytes, offset: int, to: bytes) -> None:
    data = bytearray(path.read_bytes())
    for i in range(len(data) - 4):
        if data[i:i + 4] == at:
            data[i + offset:i + offset + len(to)] = to
    path.write_bytes(bytes(data))


def _odd(path: Path, kind: str) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("base.apk", b"words " * 500)
    if kind == "damaged":
        start = 30 + len("base.apk")
        _change(path, b"PK\x03\x04", start, b"\xff" * 12)
    else:                                # in the list of contents, and in the member's head
        offset, value = (8, b"\x01\x00") if kind == "encrypted" else (10, b"\x63\x00")
        _change(path, b"PK\x01\x02", offset, value)
        _change(path, b"PK\x03\x04", offset - 2, value)
    return path


@pytest.mark.parametrize("kind", ["damaged", "encrypted", "unknown compression"])
def test_odd_zips_are_refused(tmp_path: Path, kind: str) -> None:
    file = _odd(tmp_path / "app.xapk", kind)
    with pytest.raises((zlib.error, RuntimeError)), zipfile.ZipFile(file) as z:
        z.read("base.apk")                           # what Python itself does
    with pytest.raises(NotABuild):
        files.unpack(file, tmp_path / "w", (".apk",))
    with pytest.raises(NotABuild):
        files.zip_read(file, "base.apk")


def test_too_much_in_all_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = tmp_path / "app.xapk"
    with zipfile.ZipFile(bundle, "w") as z:
        for name in ("a.apk", "b.apk", "c.apk"):
            z.writestr(name, b"x" * 400)
    monkeypatch.setattr(files, "MAX_TOTAL", 1000)
    with pytest.raises(NotABuild, match="would unpack to"):
        files.unpack(bundle, tmp_path / "w", (".apk",))
    assert not list((tmp_path / "w").iterdir())
    with pytest.raises(NotABuild, match="would unpack to"):
        files.zip_names(bundle)


# --- the command


def test_the_command_says_what_it_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("AAPT2", fake_aapt2(tmp_path / "bin", {"base.apk": BASE}))
    inner, game = apk(tmp_path / "base.apk"), tmp_path / "game.xapk"
    with zipfile.ZipFile(game, "w") as z:
        z.write(inner, "base.apk")
        z.writestr("Android/obb/org.example.app/main.42.obb", b"\0")
    assert cli.main(["--shelf", str(tmp_path / "shelf"), "add", str(game)]) == 0
    out = capsys.readouterr().out
    assert "1.2.3 (42)" in out
    assert "note: it comes with OBB data (main.42.obb)" in out
    assert cli.main(["--shelf", str(tmp_path / "shelf"), "get", APP, "--from", "steam"]) == 1
    assert "no store named 'steam'" in capsys.readouterr().err
    assert cli.main(["read", str(tmp_path / "none.apk")]) == 1
    assert "does not exist" in capsys.readouterr().err
