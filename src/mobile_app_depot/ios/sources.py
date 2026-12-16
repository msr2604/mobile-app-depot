"""The App Store, through ipatool. Free apps only.

ipatool must be signed in by the person themselves, once, in a terminal:

    ipatool auth login --email <a spare Apple ID>

This package never enters, asks for, prints, reads or keeps an Apple ID, password or code.
It only asks ipatool whether it is signed in (and throws the answer away), and it hides
anything that looks like an email in what it repeats from ipatool.

Apple turns downloads away after about 300 in a day ("license is required") for about
20 hours: that is a StoreRefused, never retried in a loop.
"""

import json
import re
from pathlib import Path

from mobile_app_depot.build import Platform, check_app_id
from mobile_app_depot.errors import BuildError, SignInNeeded, StoreRefused
from mobile_app_depot.files import run

from .lookup import Fetch, StoreApp, ask_store, free_app
from .tools import ipatool

SIGN_IN = "ipatool auth login --email <a spare Apple ID>"
_SIGNED_OUT = re.compile(r"not (logged|signed) in|login is required|"
                         r"failed to get account|password token", re.IGNORECASE)
_LICENSE = re.compile(r"licen[cs]e is required|license required", re.IGNORECASE)
_EMAIL = re.compile(r"\S+@\S+")


def _quiet(said: str) -> str:
    """ipatool's words, without anything that looks like an account, cut short."""
    return _EMAIL.sub("<account>", said).strip()[-300:]


class AppStoreSource:
    name = "app-store"
    platform = Platform.IOS

    def __init__(self, tool: str | None = None, *, country: str = "us",
                 fetch: Fetch = ask_store) -> None:
        self._tool = tool
        self._country = country
        self._fetch = fetch

    def newest(self, app_id: str) -> str:
        return self._offered(app_id).version

    def _offered(self, app_id: str) -> StoreApp:
        check_app_id(app_id)
        app = free_app(app_id, country=self._country, fetch=self._fetch)
        if app.bundle_id != app_id:
            raise StoreRefused(f"the App Store gave {app.bundle_id}, not {app_id}")
        return app

    def fetch(self, app_id: str, *, into: Path) -> Path:
        app = self._offered(app_id)
        tool = self._tool or ipatool()
        self._signed_in(tool)
        into.mkdir(parents=True, exist_ok=True)
        target = into / f"{app_id}.ipa"
        said = self._download(tool, app, target)
        if _LICENSE.search(said):
            # A free app the Apple ID has never had needs a licence first, once. If it still
            # says so after that, it is Apple's daily limit: stop, do not loop.
            self._ipatool(tool, "purchase", "--bundle-identifier", app_id)
            said = self._download(tool, app, target)
            if _LICENSE.search(said):
                raise StoreRefused(
                    "the App Store turned the download away (\"license is required\"): "
                    "most likely its daily limit of about 300 downloads. Try again in "
                    "about 20 hours, not in a loop")
        if not target.is_file() or target.stat().st_size == 0:
            raise StoreRefused(f"ipatool did not give {app_id}: {_quiet(said)}")
        return target

    def _signed_in(self, tool: str) -> None:
        try:
            said = run([tool, "auth", "info", "--format", "json", "--non-interactive"],
                       timeout=30, what="ipatool auth info")
        except BuildError:
            said = ""
        if '"success":true' not in said.replace(" ", ""):
            raise SignInNeeded(
                f"ipatool is not signed in. Sign in yourself, in a terminal: {SIGN_IN}. "
                "Use a spare Apple ID. Nothing here asks for or keeps it")

    def _download(self, tool: str, app: StoreApp, target: Path) -> str:
        """ipatool's words: the JSON on success, the error on failure (as text)."""
        return self._ipatool(tool, "download", "--app-id", str(app.track_id),
                             "--bundle-identifier", app.bundle_id, "--output", str(target),
                             ok_if=_LICENSE)

    def _ipatool(self, tool: str, *args: str, ok_if: re.Pattern[str] | None = None) -> str:
        try:
            said = run([tool, *args, "--format", "json", "--non-interactive"],
                       timeout=900, what=f"ipatool {args[0]}")
        except BuildError as err:
            text = str(err)
            if ok_if is not None and ok_if.search(text):
                return text
            if _SIGNED_OUT.search(text):
                raise SignInNeeded(f"ipatool's sign-in has ended. Sign in again yourself: "
                                   f"{SIGN_IN}") from None
            raise StoreRefused(f"ipatool {args[0]} failed: {_quiet(text)}") from None
        try:
            answer = json.loads(said.strip().splitlines()[-1]) if said.strip() else {}
        except ValueError:
            answer = {}
        if isinstance(answer, dict) and answer.get("success") is False:
            text = str(answer.get("error", said))
            if ok_if is not None and ok_if.search(text):
                return text
            raise StoreRefused(f"ipatool {args[0]} failed: {_quiet(text)}")
        return said
