"""What can go wrong, as a few kinds a caller can tell apart. Every message says what to do."""


class BuildError(Exception):
    """Anything this package refuses or cannot do."""


class NotABuild(BuildError):
    """The file is not an app build this package can read (or it is damaged)."""


class ToolMissing(BuildError):
    """A tool on this machine is needed and was not found (aapt2, adb, apkeep, ipatool...)."""


class SignInNeeded(BuildError):
    """The store needs its tool to be signed in. The person runs that sign-in themselves:
    this package never asks for, reads or keeps a password or token."""


class StoreRefused(BuildError):
    """The store said no: the app is paid, not offered here, or a download limit was hit.
    Never retried in a loop: a refused store is asked again later, by a person."""


class InstallFailed(BuildError):
    """The device did not take the build."""
