"""The `mobile-app-builds` command. A thin layer over `registry` and `shelf`.

    mobile-app-builds read FILE                     what a build is (nothing is kept)
    mobile-app-builds add FILE                      keep a build you have
    mobile-app-builds get APP_ID --from STORE       download the newest free build, keep it
    mobile-app-builds list [APP_ID]                 the builds kept
    mobile-app-builds install APP_ID --device ID    put the newest kept build on a device

Exit codes: 0 done, 1 refused or failed (the message says why), 2 a wrong command line.
"""

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from mobile_app_builds import __version__, registry
from mobile_app_builds.build import Build, Platform
from mobile_app_builds.errors import BuildError
from mobile_app_builds.shelf import Shelf


def default_shelf() -> Path:
    named = os.environ.get("MOBILE_APP_BUILDS_HOME", "")
    return Path(named).expanduser() if named else Path.home() / ".mobile-app-builds"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mobile-app-builds", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--shelf", type=Path, default=None,
                        help="where builds are kept (default: MOBILE_APP_BUILDS_HOME, "
                             "else ~/.mobile-app-builds)")
    parser.add_argument("--json", action="store_true", help="print the answer as JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("read", help="what a build is").add_argument("file", type=Path)
    sub.add_parser("add", help="keep a build you have").add_argument("file", type=Path)
    get = sub.add_parser("get", help="download the newest free build from a store")
    get.add_argument("app_id")
    get.add_argument("--from", dest="store", required=True, help="f-droid, apk-pure, "
                     "google-play (Android); app-store (iOS, when supported)")
    _platform(get)
    listing = sub.add_parser("list", help="the builds kept")
    listing.add_argument("app_id", nargs="?", default="")
    _platform(listing)
    put = sub.add_parser("install", help="put the newest kept build on a device")
    put.add_argument("app_id")
    put.add_argument("--device", default="", help="device serial or UDID (default: the "
                     "only one)")
    _platform(put)
    return parser


def _platform(p: argparse.ArgumentParser) -> None:
    p.add_argument("--platform", choices=[x.value for x in Platform], default="android")


def _say(build: Build, as_json: bool) -> None:
    if as_json:
        print(json.dumps({**build.to_json(), "files": [str(f) for f in build.files]},
                         indent=2))
        return
    extra = f", {build.framework}" if build.framework != "native" else ""
    print(f"{build.app_id}  {build.name}  {build.version} ({build.key}){extra}  "
          f"{len(build.files)} file{'s' if len(build.files) != 1 else ''}  "
          f"from {build.source or 'file'}")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    shelf = Shelf(args.shelf or default_shelf())
    try:
        if args.command == "read":
            with tempfile.TemporaryDirectory(prefix="app-builds-") as work:
                _say(registry.reader_for(args.file).read(args.file, into=Path(work)),
                     args.json)
        elif args.command == "add":
            _say(registry.add(args.file, shelf), args.json)
        elif args.command == "get":
            _say(registry.get(Platform(args.platform), args.app_id, args.store, shelf),
                 args.json)
        elif args.command == "list":
            _list(shelf, Platform(args.platform), args.app_id, args.json)
        elif args.command == "install":
            platform = Platform(args.platform)
            build = shelf.latest(platform, args.app_id)
            if build is None:
                raise BuildError(f"no build of {args.app_id} is kept; `add` or `get` one")
            registry.install(build, args.device)
            print(f"installed {build.app_id} {build.version} on {args.device or 'the device'}")
    except (BuildError, ValueError) as err:
        print(f"mobile-app-builds: {err}", file=sys.stderr)
        return 1
    return 0


def _list(shelf: Shelf, platform: Platform, app_id: str, as_json: bool) -> None:
    top = shelf.root / platform.value
    ids = [app_id] if app_id else sorted(d.name for d in top.iterdir() if d.is_dir()) \
        if top.is_dir() else []
    builds = [b for one in ids for b in shelf.all(platform, one)]
    if as_json:
        print(json.dumps([{**b.to_json(), "files": [str(f) for f in b.files]}
                          for b in builds], indent=2))
        return
    for build in builds:
        _say(build, False)
    if not builds:
        print(f"no {platform.value} builds kept in {shelf.root}")


if __name__ == "__main__":
    sys.exit(main())
