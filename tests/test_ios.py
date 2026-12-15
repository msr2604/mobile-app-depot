import json
import plistlib
import zipfile
from pathlib import Path

import pytest

from helpers import fake_tool
from mobile_app_depot import NotABuild, Platform, Shelf, registry
from mobile_app_depot.build import Build
from mobile_app_depot.errors import BuildError, InstallFailed, SignInNeeded, StoreRefused
from mobile_app_depot.ios import (
    AppStoreSource,
    DevicectlInstaller,
    IpaReader,
    free_app,
    lookup,
    store_ref,
)

INFO = {"CFBundleIdentifier": "org.example.app", "CFBundleName": "Ex",
        "CFBundleDisplayName": "Example", "CFBundleShortVersionString": "1.2.3",
        "CFBundleVersion": "42", "MinimumOSVersion": "16.0",
        "CFBundleSupportedPlatforms": ["iPhoneOS"]}
DEVICE, SIM = "00008000-TEST", "AAAA-SIM"


def ipa(path: Path, *names: str, info: dict[str, object] | None = None,
        fmt: plistlib.PlistFormat = plistlib.FMT_BINARY) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Payload/Example.app/Info.plist", plistlib.dumps(info or INFO, fmt=fmt))
        for name in names:
            z.writestr(f"Payload/Example.app/{name}", b"\0")
    return path


# --- reading


def test_an_ipa_is_read(tmp_path: Path) -> None:
    file = ipa(tmp_path / "app.ipa", "Frameworks/Flutter.framework/Flutter")
    reader = IpaReader()
    assert reader.can_read(file)
    build = reader.read(file, into=tmp_path / "work")
    assert (build.app_id, build.name, build.version, build.key, build.min_os) == (
        "org.example.app", "Example", "1.2.3", "42", "16.0")
    assert build.framework == "flutter"
    assert build.extra == {"fairplay": "no", "platforms": "iPhoneOS"}
    assert build.files == (file,)


def test_an_xml_plist_and_a_name_fallback(tmp_path: Path) -> None:
    info = {k: v for k, v in INFO.items() if k != "CFBundleDisplayName"}
    file = ipa(tmp_path / "app.ipa", "main.jsbundle", info=info, fmt=plistlib.FMT_XML)
    build = IpaReader().read(file, into=tmp_path / "work")
    assert (build.name, build.framework) == ("Ex", "react-native")


def test_an_app_store_build_is_marked_fairplay(tmp_path: Path) -> None:
    file = ipa(tmp_path / "app.ipa", "SC_Info/Example.sinf")
    assert IpaReader().read(file, into=tmp_path / "w").extra["fairplay"] == "yes"


def test_an_app_folder_is_packed_into_an_ipa(tmp_path: Path) -> None:
    app = tmp_path / "Example.app"
    (app / "Frameworks").mkdir(parents=True)
    (app / "Info.plist").write_bytes(plistlib.dumps(INFO))
    (app / "Example").write_bytes(b"\0")
    (app / "Example").chmod(0o755)
    (app / "Frameworks" / "link").symlink_to("../Example")
    reader = IpaReader()
    assert reader.can_read(app)
    build = reader.read(app, into=tmp_path / "work")
    assert build.files == (tmp_path / "work" / "Example.ipa",)
    with zipfile.ZipFile(build.files[0]) as z:
        link = z.getinfo("Payload/Example.app/Frameworks/link")
        assert z.read(link) == b"../Example"
        assert (z.getinfo("Payload/Example.app/Example").external_attr >> 16) & 0o111


def test_not_an_ipa(tmp_path: Path) -> None:
    empty = tmp_path / "empty.ipa"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("hello.txt", b"x")
    with pytest.raises(NotABuild, match="one Payload"):
        IpaReader().read(empty, into=tmp_path / "w")
    text = tmp_path / "notes.ipa"
    text.write_text("hello")
    assert not IpaReader().can_read(text)
    bad = ipa(tmp_path / "bad.ipa", info={"CFBundleName": "x"})
    with pytest.raises(NotABuild, match="CFBundleIdentifier"):
        IpaReader().read(bad, into=tmp_path / "w")


def test_the_registry_knows_ios(tmp_path: Path) -> None:
    assert registry.stores(Platform.IOS) == ("app-store",)
    file = ipa(tmp_path / "app.ipa")
    kept = registry.add(file, Shelf(tmp_path / "shelf"))
    assert kept.files[0].parent == tmp_path / "shelf" / "ios" / "org.example.app" / "42"


# --- the App Store's lookup


def answer(price: float = 0.0, bundle: str = "org.example.app") -> bytes:
    return json.dumps({"resultCount": 1, "results": [
        {"trackId": 123, "bundleId": bundle, "trackName": "Example", "version": "1.2.3",
         "price": price, "currency": "USD"}]}).encode()


def test_store_refs() -> None:
    assert store_ref("https://apps.apple.com/us/app/wikipedia/id324715238?l=en") == (
        "id", "324715238")
    assert store_ref("324715238") == ("id", "324715238")
    assert store_ref("org.example.app") == ("bundleId", "org.example.app")
    with pytest.raises(ValueError, match="app id"):
        store_ref("https://example.com/id1")


def test_lookup_asks_only_for_the_app() -> None:
    asked: list[str] = []

    def fetch(url: str, timeout: float) -> bytes:
        asked.append(url)
        return answer()

    app = lookup("org.example.app", fetch=fetch)
    assert (app.track_id, app.name, app.free) == (123, "Example", True)
    assert asked == ["https://itunes.apple.com/lookup?bundleId=org.example.app&country=us"]


def test_a_paid_or_missing_app_is_refused() -> None:
    with pytest.raises(StoreRefused, match="only free"):
        free_app("org.example.app", fetch=lambda u, t: answer(price=0.99))
    with pytest.raises(StoreRefused, match="no app"):
        lookup("org.example.app", fetch=lambda u, t: b'{"resultCount":0,"results":[]}')


def test_a_lookup_that_does_not_answer() -> None:
    def fetch(url: str, timeout: float) -> bytes:
        raise TimeoutError("slow")

    with pytest.raises(BuildError, match="did not answer"):
        lookup("org.example.app", fetch=fetch)


# --- ipatool

SIGNED_IN = 'auth) echo \'{"success":true}\';;\n'


def ipatool(folder: Path, download: str, log: Path) -> str:
    """A stand-in ipatool: `auth info` says signed in; `download` runs `download`."""
    return fake_tool(folder, "ipatool", f'echo "$@" >> {log}\ncase "$1" in\n  {SIGNED_IN}'
                     f'  download) {download};;\n  purchase) echo \'{{"success":true}}\';;\n'
                     "esac\n")


def test_a_free_app_is_downloaded(tmp_path: Path) -> None:
    log = tmp_path / "log"
    tool = ipatool(tmp_path / "bin", 'echo x > "$7"; echo \'{"success":true}\'', log)
    got = AppStoreSource(tool, fetch=lambda u, t: answer()).fetch(
        "org.example.app", into=tmp_path / "dl")
    assert got == tmp_path / "dl" / "org.example.app.ipa"
    said = log.read_text().splitlines()
    assert said[0] == "auth info --format json --non-interactive"
    assert said[1].startswith("download --app-id 123 --bundle-identifier org.example.app ")


def test_signed_out_gives_the_command_to_run(tmp_path: Path) -> None:
    tool = fake_tool(tmp_path / "bin", "ipatool",
                     'echo \'{"error":"failed to get account","success":false}\'; exit 1\n')
    with pytest.raises(SignInNeeded, match="ipatool auth login"):
        AppStoreSource(tool, fetch=lambda u, t: answer()).fetch("org.example.app",
                                                                into=tmp_path)


def test_a_licence_is_got_once_then_the_limit_is_a_refusal(tmp_path: Path) -> None:
    log = tmp_path / "log"
    tool = ipatool(tmp_path / "bin", "echo '{\"error\":\"license is required\","
                   "\"success\":false}' >&2; exit 1", log)
    with pytest.raises(StoreRefused, match="20 hours"):
        AppStoreSource(tool, fetch=lambda u, t: answer()).fetch("org.example.app",
                                                                into=tmp_path / "dl")
    verbs = [line.split()[0] for line in log.read_text().splitlines()]
    assert verbs == ["auth", "download", "purchase", "download"]


def test_an_account_is_never_repeated(tmp_path: Path) -> None:
    log = tmp_path / "log"
    tool = ipatool(tmp_path / "bin", "echo 'no app for person@example.com' >&2; exit 1", log)
    with pytest.raises(StoreRefused) as caught:
        AppStoreSource(tool, fetch=lambda u, t: answer()).fetch("org.example.app",
                                                                into=tmp_path / "dl")
    assert "@" not in str(caught.value)


def test_a_paid_app_never_reaches_ipatool(tmp_path: Path) -> None:
    with pytest.raises(StoreRefused, match="only free"):
        AppStoreSource("/nonexistent/ipatool", fetch=lambda u, t: answer(9.99)).fetch(
            "org.example.app", into=tmp_path)


# --- installing


def xcrun(folder: Path, log: Path, apps: str = "[]") -> str:
    devices = json.dumps({"result": {"devices": [
        {"identifier": "X", "hardwareProperties": {"udid": DEVICE, "reality": "physical"}},
        {"identifier": SIM, "hardwareProperties": {"udid": SIM, "reality": "simulated"}}]}})
    return fake_tool(folder, "xcrun", f"""echo "$@" >> {log}
out=""; prev=""
for a in "$@"; do [ "$prev" = "--json-output" ] && out="$a"; prev="$a"; done
case "$*" in
  *"list devices"*) echo '{devices}' > "$out";;
  *"info apps"*) echo '{{"result":{{"apps":{apps}}}}}' > "$out";;
  *get_app_container*) exit 1;;
esac
""")


def ditto(folder: Path) -> str:
    return fake_tool(folder, "ditto", 'mkdir -p "$4/Payload/Example.app"\n')


def ios_build(tmp_path: Path, **extra: str) -> Build:
    file = ipa(tmp_path / "app.ipa")
    return Build(Platform.IOS, "org.example.app", "Example", "1", "1", (file,), ("0" * 64,),
                 extra=extra)


def test_install_on_a_device(tmp_path: Path) -> None:
    log = tmp_path / "log"
    installer = DevicectlInstaller(xcrun(tmp_path / "bin", log), ditto(tmp_path / "bin"))
    installer.install(ios_build(tmp_path, fairplay="yes", platforms="iPhoneOS"), DEVICE)
    said = log.read_text().splitlines()
    assert said[0].startswith("devicectl list devices --json-output ")
    assert said[-1].startswith(f"devicectl device install app --device {DEVICE} ")
    assert said[-1].endswith("/Payload/Example.app")


def test_install_on_a_simulator(tmp_path: Path) -> None:
    log = tmp_path / "log"
    installer = DevicectlInstaller(xcrun(tmp_path / "bin", log), ditto(tmp_path / "bin"))
    installer.install(ios_build(tmp_path, fairplay="no", platforms="iPhoneSimulator"), SIM)
    assert log.read_text().splitlines()[-1].startswith(f"simctl install {SIM} ")


def test_an_app_store_build_is_refused_on_a_simulator(tmp_path: Path) -> None:
    log = tmp_path / "log"
    installer = DevicectlInstaller(xcrun(tmp_path / "bin", log), "/nonexistent/ditto")
    with pytest.raises(InstallFailed, match="not on a simulator"):
        installer.install(ios_build(tmp_path, fairplay="yes"), SIM)
    with pytest.raises(InstallFailed, match="real device"):
        installer.install(ios_build(tmp_path, platforms="iPhoneOS"), SIM)


def test_the_device_must_be_named_and_known(tmp_path: Path) -> None:
    installer = DevicectlInstaller(xcrun(tmp_path / "bin", tmp_path / "log"), "/bin/false")
    with pytest.raises(InstallFailed, match="UDID"):
        installer.install(ios_build(tmp_path), "")
    with pytest.raises(InstallFailed, match="no device"):
        installer.install(ios_build(tmp_path), "someone-else")


def test_installed(tmp_path: Path) -> None:
    yes = xcrun(tmp_path / "a", tmp_path / "log", '[{"bundleIdentifier":"org.example.app"}]')
    assert DevicectlInstaller(yes).installed("org.example.app", DEVICE)
    no = xcrun(tmp_path / "b", tmp_path / "log")
    assert not DevicectlInstaller(no).installed("org.example.app", DEVICE)
    assert not DevicectlInstaller(no).installed("org.example.app", SIM)
    assert f"devicectl device info apps --device {DEVICE} " in (tmp_path / "log").read_text()
