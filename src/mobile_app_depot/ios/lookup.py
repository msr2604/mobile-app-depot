"""The App Store's public lookup (`itunes.apple.com/lookup`): no sign-in, nothing about the
person is sent, only the app's id or bundle id and the store's country.

    store_ref("https://apps.apple.com/us/app/wikipedia/id324715238") -> ("id", "324715238")
    lookup("org.wikimedia.wikipedia") -> StoreApp(track_id=324715238, price=0.0, ...)
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from mobile_app_depot.build import check_app_id
from mobile_app_depot.errors import BuildError, StoreRefused

LOOKUP = "https://itunes.apple.com/lookup"
_URL_ID = re.compile(r"/id(\d{1,12})(?:[/?#]|$)")
_COUNTRY = re.compile(r"[a-z]{2}")

# (url, timeout) -> the answer's bytes. Tests give a stand-in; nothing else does.
Fetch = Callable[[str, float], bytes]


@dataclass(frozen=True)
class StoreApp:
    track_id: int
    bundle_id: str
    name: str
    version: str
    price: float
    currency: str

    @property
    def free(self) -> bool:
        return self.price == 0


def store_ref(ref: str) -> tuple[str, str]:
    """What `ref` names: ("id", "324715238") for an App Store link or a number,
    ("bundleId", "org.example.app") for a bundle id. Raises ValueError."""
    ref = ref.strip()
    if ref.isdigit() and len(ref) <= 12:
        return "id", ref
    if ref.startswith(("https://apps.apple.com/", "https://itunes.apple.com/")):
        found = _URL_ID.search(urllib.parse.urlsplit(ref).path)
        if found:
            return "id", found.group(1)
        raise ValueError(f"no /id<number> in the App Store link {ref!r}")
    return "bundleId", check_app_id(ref)


def ask_store(url: str, timeout: float) -> bytes:
    if not url.startswith(LOOKUP):
        raise ValueError(f"not the App Store lookup: {url}")
    request = urllib.request.Request(  # noqa: S310 (only the https LOOKUP above)
        url, headers={"User-Agent": "mobile-app-depot"})
    with urllib.request.urlopen(request, timeout=timeout) as answer:  # noqa: S310
        data: bytes = answer.read(1 << 20)
        return data


def lookup(ref: str, *, country: str = "us", fetch: Fetch = ask_store,
           timeout: float = 15) -> StoreApp:
    """The App Store's facts about `ref` (a bundle id, a numeric id or an App Store link).
    Raises StoreRefused if the store does not offer it, BuildError if it cannot be asked."""
    kind, value = store_ref(ref)
    if not _COUNTRY.fullmatch(country):
        raise ValueError(f"a store country is two letters, like us: {country!r}")
    url = f"{LOOKUP}?{urllib.parse.urlencode({kind: value, 'country': country})}"
    try:
        answer = json.loads(fetch(url, timeout))
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise BuildError(f"the App Store lookup did not answer: {err}") from None
    except ValueError:
        raise BuildError("the App Store lookup gave an answer that is not JSON") from None
    apps = [r for r in answer.get("results", []) if isinstance(r, dict)
            and r.get("bundleId")] if isinstance(answer, dict) else []
    if not apps:
        raise StoreRefused(f"the {country.upper()} App Store has no app {value}")
    app = apps[0]
    try:
        return StoreApp(
            track_id=int(app["trackId"]), bundle_id=check_app_id(str(app["bundleId"])),
            name=str(app.get("trackName", "")), version=str(app.get("version", "")),
            price=float(app.get("price") or 0), currency=str(app.get("currency", "")))
    except (KeyError, TypeError, ValueError) as err:
        raise BuildError(f"the App Store lookup answer is missing something: {err}") from None


def free_app(ref: str, *, country: str = "us", fetch: Fetch = ask_store) -> StoreApp:
    """`lookup`, refusing a paid app (only free apps are downloaded)."""
    app = lookup(ref, country=country, fetch=fetch)
    if not app.free:
        raise StoreRefused(f"{app.name or app.bundle_id} costs {app.price:g} {app.currency}; "
                           "only free apps are downloaded")
    return app
