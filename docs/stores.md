# Stores

| Store | `--from` | Sign-in | Limits |
|---|---|---|---|
| F-Droid | `f-droid` | none | none known |
| APKPure | `apk-pure` | none | may refuse many downloads in a row |
| Google Play | `google-play` | your own, once | about 190 downloads, then a wait of hours |
| App Store | `app-store` (`--platform ios`) | your own, once | about 300 downloads, then a wait of about 20 hours |

The App Store says its newest version before a download, so a version you already have
from it is not downloaded again. The Android stores do not, through apkeep: each `get`
there is one download.

## APKPure

APKPure is a mirror, not the app's maker. **This package does not check who signed its
builds.** The phone does not either, when the app is new to it. If that matters, use
F-Droid or Google Play, or compare the signer yourself with `apksigner verify
--print-certs`.

## Google Play

apkeep reads a sign-in file you make yourself. This package only passes its path to
apkeep; it never reads, prints or keeps what is in it.

1. Follow apkeep's own guide to get a token for a Google account. Use a spare account,
   not your main one.
2. Save it as `~/.config/apkeep/apkeep.ini`, or set `APKEEP_INI` to its path.

Only free apps can be downloaded.

## App Store

Downloads go through ipatool, signed in by you. This package only checks that ipatool is
signed in; it never asks for, prints or keeps an Apple ID, password or code.

1. Use a spare Apple ID, not your main one.
2. Sign ipatool in yourself, in a terminal (it asks for the password and code):

   ```bash
   ipatool auth login --email <a spare Apple ID>
   ```

3. Sign the test iPhone into the same Apple ID. App Store builds are encrypted for that
   Apple ID and run only there, never on a simulator.

Only free apps are downloaded. A free app the Apple ID never had gets its free licence
first (`ipatool purchase`), once. The public iTunes lookup turns an App Store link or
number into the app's bundle id and price; it needs no sign-in.

## When a store says no

You get `StoreRefused`. Wait and try later. Nothing here retries on its own.
