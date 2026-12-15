"""Where the Android tools are: the SDK's newest build-tools (aapt2), platform-tools (adb),
and apkeep. Each can be named outright with a variable (AAPT2, ADB, APKEEP)."""

import os
from pathlib import Path

from mobile_app_builds.files import find_tool


def sdk_folders() -> list[Path]:
    """Android SDK folders, from ANDROID_HOME / ANDROID_SDK_ROOT, then the usual places."""
    named = [os.environ.get("ANDROID_HOME", ""), os.environ.get("ANDROID_SDK_ROOT", "")]
    usual = [Path.home() / "Library/Android/sdk", Path.home() / "Android/Sdk"]
    return [p for p in [*(Path(n).expanduser() for n in named if n), *usual] if p.is_dir()]


def _version(folder: Path) -> tuple[int, ...]:
    return tuple(int(x) for x in folder.name.split(".") if x.isdigit())


def aapt2() -> str:
    tools = [d for sdk in sdk_folders() if (sdk / "build-tools").is_dir()
             for d in (sdk / "build-tools").iterdir() if d.is_dir()]
    return find_tool("aapt2", *sorted(tools, key=_version, reverse=True), env="AAPT2")


def adb() -> str:
    return find_tool("adb", *(sdk / "platform-tools" for sdk in sdk_folders()), env="ADB")


def apkeep() -> str:
    return find_tool("apkeep", env="APKEEP")
