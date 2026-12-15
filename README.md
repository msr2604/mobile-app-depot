# mobile-app-depot

Get a mobile app's build from a file or a store, read what it is, keep it, and install it
on a phone.

```bash
pip install mobile-app-depot

mobile-app-depot add app.apk                                   # keep a build you have
mobile-app-depot get de.markusfisch.android.binaryeye --from f-droid
mobile-app-depot list
mobile-app-depot install de.markusfisch.android.binaryeye --device emulator-5554

mobile-app-depot get org.wikimedia.wikipedia --platform ios --from app-store
mobile-app-depot install org.wikimedia.wikipedia --platform ios --device <iPhone UDID>
```

## ✅ What works

| | Android | iOS |
|---|---|---|
| Read a build | `.apk`, `.apks`, `.xapk`, `.apkm`, a folder of splits | `.ipa`, a built `.app` folder |
| Get from a store | F-Droid, APKPure, Google Play | App Store (free apps) |
| Install | `adb`, splits too, checks the phone's CPU | `xcrun devicectl` (device), `xcrun simctl` (simulator) |

App Store builds are encrypted for the Apple ID that got them: they run only on a real
iPhone signed into that Apple ID, never on a simulator.

## 🧰 What it needs

- Android: the Android SDK (`aapt2`, `adb`) and [apkeep](https://github.com/EFForg/apkeep)
  for downloads.
- iOS: a Mac with Xcode (`xcrun devicectl`, `xcrun simctl`) and
  [ipatool](https://github.com/majd/ipatool) for downloads.
- Stores that need a sign-in use your own sign-in, set up once by you. This package never
  asks for or keeps a password. See [docs/stores.md](docs/stores.md).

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
(native, Flutter or React Native), CPU types, and a SHA-256 per file. The `Shelf` keeps
builds at `<root>/<platform>/<app id>/<build number>/`.

## 🧩 How it fits together

Each platform gives one `Kit` of three parts, behind small interfaces in `ports.py`:

- a **Reader**: what a build file is
- **Sources**: where builds come from (one per store)
- an **Installer**: puts a build on a device

`registry.py` is the only place that knows every platform. `android/` and `ios/` each
give one Kit; neither knows the other. [CONTRIBUTING.md](CONTRIBUTING.md) has
the rules between the parts.

Made for [mobile-journeys](https://github.com/msr2604/mobile-journeys). Apache-2.0.
Not affiliated with any app store. Download only apps you may use, and follow each
store's terms.
