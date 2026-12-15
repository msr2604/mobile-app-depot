# mobile-app-builds

Get a mobile app's build from a file or a store, read what it is, keep it, and install it
on a phone.

```bash
pip install mobile-app-builds

mobile-app-builds add app.apk                                   # keep a build you have
mobile-app-builds get de.markusfisch.android.binaryeye --from f-droid
mobile-app-builds list
mobile-app-builds install de.markusfisch.android.binaryeye --device emulator-5554
```

## ✅ What works

| | Android | iOS |
|---|---|---|
| Read a build | `.apk`, `.apks`, `.xapk`, `.apkm`, a folder of splits | not yet |
| Get from a store | F-Droid, APKPure, Google Play | not yet |
| Install | `adb`, splits too, checks the phone's CPU | not yet |

## 🧰 What it needs

- Android: the Android SDK (`aapt2`, `adb`) and [apkeep](https://github.com/EFForg/apkeep)
  for downloads.
- Stores that need a sign-in use your own sign-in, set up once by you. This package never
  asks for or keeps a password. See [docs/stores.md](docs/stores.md).

## 🐍 From Python

```python
from pathlib import Path
from mobile_app_builds import Platform, Shelf, get, install

shelf = Shelf(Path("builds"))
build = get(Platform.ANDROID, "de.markusfisch.android.binaryeye", "f-droid", shelf)
print(build.name, build.version, build.framework)   # Binary Eye 1.76.1 native
install(build, "emulator-5554")
```

A `Build` says what the files are: app id, name, version, build number, framework
(native, Flutter or React Native), CPU types, and a SHA-256 per file. The `Shelf` keeps
builds at `<root>/<platform>/<app id>/<build number>/`.

## 🧩 How it fits together

Each platform gives one `Kit` of three parts, behind small interfaces in `ports.py`:

- a **Reader**: what a build file is
- **Sources**: where builds come from (one per store)
- an **Installer**: puts a build on a device

`registry.py` is the only place that knows every platform. Adding iOS means adding
`ios/` with its own Kit; nothing else changes. [CONTRIBUTING.md](CONTRIBUTING.md) has
the rules between the parts.

Made for [mobile-journeys](https://github.com/msr2604/mobile-journeys). Apache-2.0.
Not affiliated with any app store. Download only apps you may use, and follow each
store's terms.
