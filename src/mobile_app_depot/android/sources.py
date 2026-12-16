"""Android stores, through apkeep: F-Droid and APKPure need no account; Google Play needs
apkeep's own sign-in, set up once by the person in an ini file (see docs/stores.md).

This package never passes an email or token on the command line and never reads the ini
file: it only tells apkeep where the file is.
"""

import os
import re
from pathlib import Path

from mobile_app_depot.build import Platform, check_app_id
from mobile_app_depot.errors import BuildError, SignInNeeded, StoreRefused
from mobile_app_depot.files import run

from .tools import apkeep

STORES = ("f-droid", "apk-pure", "google-play")
# Words apkeep prints when Google Play turns it away for a while (seen after ~190 downloads)
_LIMIT = re.compile(r"checkin|too many|rate limit|429", re.IGNORECASE)


def play_ini() -> Path:
    """apkeep's sign-in file for Google Play: APKEEP_INI, else its usual place."""
    named = os.environ.get("APKEEP_INI", "")
    return Path(named).expanduser() if named else Path.home() / ".config/apkeep/apkeep.ini"


class ApkeepSource:
    platform = Platform.ANDROID

    def __init__(self, name: str = "f-droid", tool: str | None = None) -> None:
        if name not in STORES:
            raise ValueError(f"unknown Android store {name!r}; one of {', '.join(STORES)}")
        self.name = name
        self._tool = tool

    def newest(self, app_id: str) -> str:
        return ""                        # apkeep tells a version only by downloading it

    def fetch(self, app_id: str, *, into: Path) -> Path:
        check_app_id(app_id)
        into.mkdir(parents=True, exist_ok=True)
        cmd = [self._tool or apkeep(), "-a", app_id, "-d", self.name]
        if self.name == "google-play":
            ini = play_ini()
            if not ini.is_file():
                raise SignInNeeded(
                    f"Google Play needs apkeep's sign-in file at {ini} (or APKEEP_INI). "
                    "Set it up yourself once, as in docs/stores.md; nothing here asks for "
                    "or keeps an email or token")
            cmd += ["-i", str(ini), "-o", "split_apk=true"]
        cmd.append(str(into))
        try:
            said = run(cmd, timeout=900, what=f"apkeep ({self.name})")
        except BuildError as err:
            raise self._refused(app_id, str(err)) from None
        got = self._result(into, app_id)
        if got is None:
            raise self._refused(app_id, said)
        return got

    def _refused(self, app_id: str, said: str) -> BuildError:
        if _LIMIT.search(said):
            return StoreRefused(f"{self.name} turned the download of {app_id} away for now "
                                "(a download limit); try again in some hours, not in a loop")
        return StoreRefused(f"{self.name} did not give {app_id}: it may be paid, not offered "
                            f"there, or not exist. apkeep said: {said.strip()[-200:]}")

    @staticmethod
    def _result(into: Path, app_id: str) -> Path | None:
        """apkeep writes `<id>.apk`, `<id>.xapk`, or a folder `<id>/` of split APKs."""
        for candidate in (into / app_id, into / f"{app_id}.apk", into / f"{app_id}.xapk"):
            if candidate.is_dir() and any(candidate.glob("*.apk")):
                return candidate
            if candidate.is_file() and candidate.stat().st_size > 0:
                return candidate
        return None
