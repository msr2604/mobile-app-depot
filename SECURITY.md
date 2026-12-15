# Security

mobile-app-builds reads app files (APK, IPA), keeps copies in a folder you give it, and
runs a few tools on your machine with fixed argument lists, never through a shell: `aapt2`
and `adb` (Android), `apkeep` (Android stores), `ipatool` and `xcrun devicectl` (iOS).

It never asks for, reads, stores or prints a store password or token. A store that needs
a sign-in uses the tool's own login, which you run yourself.

## Reporting a problem

Please report a vulnerability privately through GitHub: the repository's **Security** tab,
then **Report a vulnerability**. Do not open a public issue for it.

Say what you ran, what happened, and what should have happened. Examples of what counts:

- a crafted APK, APKS, XAPK or IPA writing a file outside the folder it was given
- a crafted file making it run a command, or an app id reaching a command unchecked
- a password or token ending up in a message, a log or the output files

You will get an answer within a week. Fixes are released when ready. The reporter is
credited unless they prefer not to be.

## Supported versions

Only the latest release is supported.
