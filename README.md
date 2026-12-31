# mobile-app-depot

[![ci](https://github.com/msr2604/mobile-app-depot/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-app-depot/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/mobile-app-depot.svg)](https://pypi.org/project/mobile-app-depot/)

Get a mobile app's build from a file or a store, read what it is, keep it, and install it
on a phone.

**Why?** Testing a real app starts with getting the right build onto a phone, and every file
type, store and platform has its own tool for that. Here it is one command, or one Python
call, for Android and iOS.

```bash
pip install mobile-app-depot

mobile-app-depot add app.apk                                   # keep a build you have
mobile-app-depot get de.markusfisch.android.binaryeye --from f-droid
mobile-app-depot list
mobile-app-depot install de.markusfisch.android.binaryeye --device emulator-5554

mobile-app-depot get org.wikimedia.wikipedia --from app-store
mobile-app-depot install org.wikimedia.wikipedia --platform ios --device <iPhone UDID>
```

`list` says what you have, oldest build first. Here, two builds of a made-up app:

```text
$ mobile-app-depot list
org.example.notes  Notes  1.9 (19), flutter  1 file  from file
org.example.notes  Notes  1.10 (20), flutter  1 file  from file
```

## ✅ What works

| | Android | iOS |
|---|---|---|
| Read a build | `.apk`, `.apks`, `.xapk`, `.apkm`, a folder of splits | `.ipa`, a built `.app` folder |
| Get from a store | F-Droid, APKPure, Google Play | App Store (free apps) |
| Install | `adb`, splits too, checks the phone's CPU | `xcrun devicectl` (device), `xcrun simctl` (simulator) |

App Store builds are encrypted for the Apple ID that got them: they run only on a real
iPhone signed into that Apple ID, never on a simulator.

Two limits to know:

- An XAPK's OBB data (extra files that some games need) is not kept or installed. `add`
  and `get` say so when there is some.
- Who signed an APKPure build is not checked. See [docs/stores.md](https://github.com/msr2604/mobile-app-depot/blob/main/docs/stores.md).

## 🧰 What it needs

- Android: the Android SDK (`aapt2`, `adb`) and [apkeep](https://github.com/EFForg/apkeep)
  for downloads.
- iOS: a Mac with Xcode (`xcrun devicectl`, `xcrun simctl`) and
  [ipatool](https://github.com/majd/ipatool) for downloads.
- Stores that need a sign-in use your own sign-in, set up once by you. This package never
  asks for or keeps a password. See [docs/stores.md](https://github.com/msr2604/mobile-app-depot/blob/main/docs/stores.md).

## 🐍 From Python

```python
from pathlib import Path
from mobile_app_depot import Platform, Shelf, get, install

shelf = Shelf(Path("builds"))
build = get(Platform.ANDROID, "de.markusfisch.android.binaryeye", "f-droid", shelf)
print(build.name, build.version, build.framework)   # Binary Eye 1.76.1 native
install(build, "emulator-5554")
```

A `Build` says what the files are: app id, name, version, build number, framework
(native, Flutter or React Native), CPU types, and a SHA-256 per file.
`installed(Platform.ANDROID, app_id, device)` says which release a device has now.

## 🗄️ The shelf

Builds are kept at `<root>/<platform>/<app id>/<version>-<build number>-<hash>/`. The
short hash comes from the files, so an app you built again without a new version number
is kept next to the old one.

`install` takes the newest: on Android the highest build number, as Android itself does;
on iOS the highest version, then build number. Of two equal ones, the one added last. Only numbers count, so 1.10 is newer than 1.9. Nothing is deleted for
you: remove a build's folder to free its space.

## 🧩 How it fits together

Each platform gives one `Kit` of three parts, behind small interfaces in `ports.py`:

- a **Reader**: what a build file is
- **Sources**: where builds come from (one per store)
- an **Installer**: puts a build on a device

`registry.py` is the only place that knows every platform. `android/` and `ios/` each
give one Kit; neither knows the other. [CONTRIBUTING.md](https://github.com/msr2604/mobile-app-depot/blob/main/CONTRIBUTING.md) has
the rules between the parts.

Made for [mobile-journeys](https://github.com/msr2604/mobile-journeys), and works without it
([how the packages fit together](https://github.com/msr2604/mobile-journeys/blob/main/docs/ARCHITECTURE.md#-the-packages)). Apache-2.0.
Not affiliated with any app store. Download only apps you may use, and follow each
store's terms.
