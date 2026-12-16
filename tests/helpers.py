"""Stand-ins for tests: small zip files that look like APKs, and a fake aapt2."""

import stat
import zipfile
from pathlib import Path


def apk(path: Path, *names: str) -> Path:
    """A zip at `path` holding empty members `names` (an APK is a zip)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("AndroidManifest.xml", b"\0")
        for name in names:
            z.writestr(name, b"\0")
    return path


def fake_tool(folder: Path, name: str, script: str) -> str:
    """An executable shell script `name` in `folder` (tests only: the package never uses a
    shell itself)."""
    folder.mkdir(parents=True, exist_ok=True)
    tool = folder / name
    tool.write_text("#!/bin/sh\n" + script, encoding="utf-8")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    return str(tool)


def fake_aapt2(folder: Path, badging: dict[str, str]) -> str:
    """aapt2 that prints `badging[<file name>]` for `dump badging <file>`."""
    cases = "\n".join(f"  *{name}) cat <<'EOF'\n{text}\nEOF\n  ;;" for name, text in
                      badging.items())
    return fake_tool(folder, "aapt2", f'case "$3" in\n{cases}\n  *) exit 1;;\nesac\n')


BASE = """package: name='org.example.app' versionCode='42' versionName='1.2.3'
sdkVersion:'24'
application-label:'Example'
application-label-fr:'Exemple'
native-code: 'arm64-v8a' 'x86_64'"""

# what build-tools 37.0.0 prints, for an app that runs on 32 and 64 bit
BASE_37 = """package: name='org.example.app' versionCode='42' versionName='1.2.3' \
platformBuildVersionName='17' platformBuildVersionCode='37' compileSdkVersion='37'
install-location:'auto'
minSdkVersion:'24'
targetSdkVersion:'37'
application-label:'Example'
application: label='Example' icon='res/dT.xml'
densities: '120' '160' '65534'
native-code: 'x86_64'
alt-native-code: 'arm64-v8a' 'armeabi-v7a' 'x86'"""

SPLIT = "package: name='org.example.app' versionCode='42' versionName='1.2.3' " \
        "split='config.xxhdpi'"
