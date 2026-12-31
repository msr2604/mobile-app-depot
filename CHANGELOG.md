# Changelog

## Unreleased

- The README says why you would want this and shows what `list` prints. Its links work on
  PyPI too.

## 0.3.0 (2026-12-22)

- The newest build is picked by number: on Android by build number, as Android does; on iOS
  by version, then build number. 1.10 is newer than 1.9, and an iOS build number may begin
  again with each version.
- Two builds of one version with different files (your own app built again, or the same
  version from two stores) are both kept. The one added last is used. Folders kept by
  0.2.0 are still read. `Build.key` now holds the version, build number and a short hash.
- One damaged build, or one half copied, no longer stops `list` and `install` for the
  others. Several processes can keep builds at once.
- Reads what build-tools 37 prints (`minSdkVersion`), and `alt-native-code`: an app for 32
  and 64 bit was refused on phones it runs on.
- Damaged, encrypted or odd files are refused with a message, not a traceback. A bundle
  that would unpack to more than 8 GB is refused.
- A bundletool `.apks` that holds both splits and whole APKs is read by its splits.
- `add` and `get` say when a bundle has OBB data, which is not kept or installed.
- An App Store version that is kept already is not downloaded again.
- `get --from app-store` no longer needs `--platform ios`.
- New: `installed(platform, app_id, device)` and `platform_of(store)`. A `Source` now has
  `newest`, and `Installer.installed` returns the `Release` on the device, or None.
- Simulators are found through `simctl` when `devicectl` does not list them.
- Docs: who signed an APKPure build is not checked.

## 0.2.0 (2026-12-15)

- iOS: reads `.ipa` files and built `.app` folders (Info.plist, framework, FairPlay
  encryption), gets free apps from the App Store through ipatool (signed in by the person)
  and the public iTunes lookup, and installs with `xcrun devicectl` or `xcrun simctl`.
  An encrypted App Store build is refused on a simulator.

## 0.1.0 (2026-12-15)

- First version. Builds, the shelf, and the Reader, Source and Installer interfaces.
- Android: reads APKs and split bundles with `aapt2`, gets them from F-Droid, APKPure or
  Google Play through apkeep, and installs them with `adb`.
