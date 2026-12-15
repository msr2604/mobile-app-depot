# Stores

| Store | `--from` | Sign-in | Limits |
|---|---|---|---|
| F-Droid | `f-droid` | none | none known |
| APKPure | `apk-pure` | none | may refuse many downloads in a row |
| Google Play | `google-play` | your own, once | about 190 downloads, then a wait of hours |

## Google Play

apkeep reads a sign-in file you make yourself. This package only passes its path to
apkeep; it never reads, prints or keeps what is in it.

1. Follow apkeep's own guide to get a token for a Google account. Use a spare account,
   not your main one.
2. Save it as `~/.config/apkeep/apkeep.ini`, or set `APKEEP_INI` to its path.

Only free apps can be downloaded.

## When a store says no

You get `StoreRefused`. Wait and try later. Nothing here retries on its own.
