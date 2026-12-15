# Changelog

## 0.2.0 (2026-12-15)

- iOS: reads `.ipa` files and built `.app` folders (Info.plist, framework, FairPlay
  encryption), gets free apps from the App Store through ipatool (signed in by the person)
  and the public iTunes lookup, and installs with `xcrun devicectl` or `xcrun simctl`.
  An encrypted App Store build is refused on a simulator.

## 0.1.0 (2026-12-15)

- First version. Builds, the shelf, and the Reader, Source and Installer interfaces.
- Android: reads APKs and split bundles with `aapt2`, gets them from F-Droid, APKPure or
  Google Play through apkeep, and installs them with `adb`.
