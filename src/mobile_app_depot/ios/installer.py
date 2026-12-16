"""Installing an iOS build: `xcrun devicectl` for a real device, `xcrun simctl` for a
simulator. The IPA's `.app` is unpacked with `ditto` (which keeps links and modes) first.

The device is always named by its UDID (from `xcrun devicectl list devices`): with more
than one phone near a Mac, guessing could install on the wrong one.

An App Store build is encrypted for the Apple ID that got it: it runs only on a real
device signed into that Apple ID, never on a simulator.
"""

import json
import tempfile
from pathlib import Path
from typing import Any

from mobile_app_depot.build import Build, Platform, Release, check_app_id
from mobile_app_depot.errors import BuildError, InstallFailed, NotABuild
from mobile_app_depot.files import run

from .reader import parse_info, release_of
from .tools import ditto, xcrun


class DevicectlInstaller:
    platform = Platform.IOS

    def __init__(self, xcrun_tool: str | None = None, ditto_tool: str | None = None) -> None:
        self._xcrun = xcrun_tool
        self._ditto = ditto_tool

    def _run(self, *args: str, timeout: float = 120) -> str:
        return run([self._xcrun or xcrun(), *args], timeout=timeout, what=f"xcrun {args[0]}")

    def _json(self, *args: str, timeout: float = 120) -> Any:
        """A devicectl command's `--json-output`, read from a file of our own."""
        with tempfile.TemporaryDirectory(prefix="app-depot-") as work:
            out = Path(work) / "out.json"
            self._run("devicectl", *args, "--json-output", str(out), "--quiet",
                      timeout=timeout)
            try:
                return json.loads(out.read_text(encoding="utf-8"))
            except (OSError, ValueError) as err:
                raise BuildError(f"devicectl gave no readable answer: {err}") from None

    def simulated(self, device: str) -> bool:
        """Whether `device` (a UDID) is a simulator. Raises InstallFailed if unknown."""
        if not device:
            raise InstallFailed("name the device by its UDID (see `xcrun devicectl list "
                                "devices`); none is picked for you")
        answer = self._json("list", "devices")
        for each in answer.get("result", {}).get("devices", []):
            hardware = each.get("hardwareProperties", {})
            if device in (hardware.get("udid"), each.get("identifier")):
                return bool(hardware.get("reality") == "simulated")
        if self._is_simulator(device):       # devicectl may list real devices only
            return True
        raise InstallFailed(f"no device {device} is known to devicectl; is it plugged in, "
                            "unlocked and trusted?")

    def _is_simulator(self, device: str) -> bool:
        try:
            listed = json.loads(self._run("simctl", "list", "devices", "--json"))
        except (BuildError, ValueError):
            return False
        return any(each.get("udid") == device for group in listed.get("devices", {}).values()
                   for each in group)

    def installed(self, app_id: str, device: str) -> Release | None:
        check_app_id(app_id)
        if self.simulated(device):
            try:
                app = self._run("simctl", "get_app_container", device, app_id, timeout=60)
            except BuildError:
                return None
            try:                             # a simulator's apps are folders on this Mac
                return release_of(parse_info((Path(app.strip()) / "Info.plist").read_bytes()))
            except (OSError, NotABuild):
                return Release("", "")       # it is there, but does not say which it is
        answer = self._json("device", "info", "apps", "--device", device,
                            "--include-default-apps", "--bundle-id", app_id)
        apps = answer.get("result", {}).get("apps", [])
        return next((Release(str(a.get("version") or ""), str(a.get("bundleVersion") or ""))
                     for a in apps if a.get("bundleIdentifier") == app_id), None)

    def install(self, build: Build, device: str) -> None:
        if build.platform is not Platform.IOS:
            raise InstallFailed(f"{build.app_id} is an {build.platform.value} build")
        simulator = self.simulated(device)
        platforms = set(filter(None, build.extra.get("platforms", "").split(",")))
        if simulator and build.extra.get("fairplay") == "yes":
            raise InstallFailed(
                f"{build.app_id} {build.version} is an App Store build, encrypted for the "
                "Apple ID that got it: it runs only on a real iPhone signed into that "
                "Apple ID, not on a simulator")
        if simulator and platforms and "iPhoneSimulator" not in platforms:
            raise InstallFailed(f"{build.app_id} is built for a real device "
                                f"({', '.join(sorted(platforms))}), not a simulator")
        if not simulator and platforms and platforms <= {"iPhoneSimulator"}:
            raise InstallFailed(f"{build.app_id} is built for a simulator, not a device")
        with tempfile.TemporaryDirectory(prefix="app-depot-") as work:
            app = self._unpack(build.files[0], Path(work))
            try:
                if simulator:
                    self._run("simctl", "install", device, str(app), timeout=600)
                else:
                    self._run("devicectl", "device", "install", "app", "--device", device,
                              str(app), timeout=900)
            except BuildError as err:
                raise InstallFailed(f"{build.app_id} was not installed: {err}") from None

    def _unpack(self, ipa: Path, into: Path) -> Path:
        try:
            run([self._ditto or ditto(), "-x", "-k", str(ipa), str(into)], timeout=600,
                what="ditto")
        except BuildError as err:
            raise InstallFailed(f"{ipa.name} could not be unpacked: {err}") from None
        apps = [p for p in (into / "Payload").glob("*.app") if p.is_dir()]
        if len(apps) != 1:
            raise InstallFailed(f"{ipa.name}: expected one Payload/<Name>.app")
        return apps[0]
