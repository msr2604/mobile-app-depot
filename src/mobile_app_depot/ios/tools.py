"""Where the iOS tools are: Xcode's `xcrun` (devicectl, simctl), macOS's `ditto`, and
ipatool. Each can be named outright with a variable (XCRUN, DITTO, IPATOOL)."""

from pathlib import Path

from mobile_app_depot.files import find_tool


def xcrun() -> str:
    return find_tool("xcrun", Path("/usr/bin"), env="XCRUN")


def ditto() -> str:
    return find_tool("ditto", Path("/usr/bin"), env="DITTO")


def ipatool() -> str:
    return find_tool("ipatool", Path("/opt/homebrew/bin"), Path("/usr/local/bin"),
                     env="IPATOOL")
