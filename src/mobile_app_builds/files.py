"""Small, careful helpers for files and tools. Uses only `errors`.

- hashes, and zip bundles unpacked without ever writing outside the folder given
- finding a tool, and running it with a fixed argument list (never a shell)
"""

import hashlib
import os
import shutil
import subprocess
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

from mobile_app_builds.errors import BuildError, NotABuild, ToolMissing

MAX_MEMBER = 2 * 1024**3        # 2 GB: no app file inside a bundle is bigger
MAX_MEMBERS = 500               # a bundle with more parts than this is not an app bundle


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_zip(path: Path) -> bool:
    return path.is_file() and zipfile.is_zipfile(path)


def zip_names(path: Path) -> list[str]:
    """The names inside a zip (an APK and an IPA are zips). Raises NotABuild."""
    try:
        with zipfile.ZipFile(path) as z:
            return z.namelist()
    except (zipfile.BadZipFile, OSError) as err:
        raise NotABuild(f"{path.name} is not a readable zip file: {err}") from None


def zip_read(path: Path, name: str, limit: int = 16 * 1024**2) -> bytes:
    """One small member of a zip, at most `limit` bytes. Raises NotABuild."""
    try:
        with zipfile.ZipFile(path) as z:
            info = z.getinfo(name)
            if info.file_size > limit:
                raise NotABuild(f"{path.name}: {name} is too big to read ({info.file_size} B)")
            return z.read(info)
    except (zipfile.BadZipFile, KeyError, OSError) as err:
        raise NotABuild(f"{path.name}: cannot read {name}: {err}") from None


def unpack(bundle: Path, into: Path, keep: Iterable[str]) -> list[Path]:
    """Write the members of `bundle` whose names end in one of `keep` (".apk") flat into
    `into`, and return them. A member's folders are dropped, so nothing lands outside
    `into`; a name that is a path trick, a link, a duplicate or too big is refused."""
    endings = tuple(keep)
    into.mkdir(parents=True, exist_ok=True)
    out: list[Path] = []
    try:
        with zipfile.ZipFile(bundle) as z:
            infos = [i for i in z.infolist() if not i.is_dir() and i.filename.endswith(endings)]
            if len(infos) > MAX_MEMBERS:
                raise NotABuild(f"{bundle.name} has {len(infos)} parts; not an app bundle")
            for info in infos:
                name = PurePosixPath(info.filename.replace("\\", "/")).name
                if name in ("", ".", "..") or name.startswith("."):
                    raise NotABuild(f"{bundle.name}: a part has a bad name: {info.filename!r}")
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise NotABuild(f"{bundle.name}: {info.filename} is a link")
                if info.file_size > MAX_MEMBER:
                    raise NotABuild(f"{bundle.name}: {info.filename} is too big")
                target = into / name
                if target.exists():
                    raise NotABuild(f"{bundle.name}: two parts are named {name}")
                with z.open(info) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                out.append(target)
    except (zipfile.BadZipFile, OSError) as err:
        raise NotABuild(f"{bundle.name} is not a readable bundle: {err}") from None
    return out


def find_tool(name: str, *also: Path, env: str = "") -> str:
    """The full path of the tool `name`: from the variable `env` if set, then the folders
    `also` (newest first, as given), then PATH. Raises ToolMissing."""
    if env and os.environ.get(env):
        given = Path(os.environ[env]).expanduser()
        if given.is_file() and os.access(given, os.X_OK):
            return str(given)
        raise ToolMissing(f"{env}={given} is not a program that can be run")
    for folder in also:
        candidate = folder / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    raise ToolMissing(f"{name} was not found" + (f"; set {env} to its path" if env else ""))


def run(cmd: Sequence[str], *, timeout: float = 120, what: str = "") -> str:
    """Run `cmd` (a fixed list; never a shell) and return its standard output. A failure
    raises BuildError with the tool's own last words, cut short."""
    try:
        done = subprocess.run(list(cmd), capture_output=True, timeout=timeout, check=False,
                              start_new_session=True)
    except subprocess.TimeoutExpired:
        raise BuildError(f"{what or Path(cmd[0]).name}: no answer in {timeout:g} s") from None
    except OSError as err:
        raise ToolMissing(f"{Path(cmd[0]).name} could not be run: {err}") from None
    out = done.stdout.decode(errors="replace")
    if done.returncode:
        err_text = (done.stderr.decode(errors="replace") or out).strip()[-400:]
        raise BuildError(f"{what or Path(cmd[0]).name} failed: {err_text}")
    return out
