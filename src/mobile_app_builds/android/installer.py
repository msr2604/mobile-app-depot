"""Installing an Android build with adb: `install` for one APK, `install-multiple` for a
base with its splits. `-r` replaces an older copy and keeps nothing else of it."""

from mobile_app_builds.build import Build, Platform, check_app_id
from mobile_app_builds.errors import BuildError, InstallFailed
from mobile_app_builds.files import run

from .tools import adb


class AdbInstaller:
    platform = Platform.ANDROID

    def __init__(self, tool: str | None = None) -> None:
        self._tool = tool

    def _adb(self, device: str, *args: str, timeout: float = 60) -> str:
        serial = ["-s", device] if device else []
        return run([self._tool or adb(), *serial, *args], timeout=timeout, what="adb")

    def installed(self, app_id: str, device: str) -> bool:
        listed = self._adb(device, "shell", "pm", "list", "packages", check_app_id(app_id))
        return f"package:{app_id}" in listed.split()

    def abis(self, device: str) -> tuple[str, ...]:
        """The device's ABIs, best first (arm64-v8a, ...)."""
        said = self._adb(device, "shell", "getprop", "ro.product.cpu.abilist").strip()
        return tuple(a for a in said.split(",") if a)

    def install(self, build: Build, device: str) -> None:
        if build.platform is not Platform.ANDROID:
            raise InstallFailed(f"{build.app_id} is an {build.platform.value} build")
        if build.abis:
            mine = self.abis(device)
            if mine and not set(build.abis) & set(mine):
                raise InstallFailed(
                    f"{build.app_id} {build.version} has native code for "
                    f"{', '.join(build.abis)} only; this device runs {', '.join(mine)}")
        files = [str(f) for f in build.files]
        verb = ["install", "-r"] if len(files) == 1 else ["install-multiple", "-r"]
        try:
            said = self._adb(device, *verb, *files, timeout=600)
        except BuildError as err:
            raise InstallFailed(f"{build.app_id} was not installed: {err}") from None
        if "Success" not in said:
            raise InstallFailed(f"{build.app_id} was not installed: {said.strip()[-200:]}")
