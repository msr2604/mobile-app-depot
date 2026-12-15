"""How an app was built (native, Flutter, React Native), from the names of the files inside
it. Uses nothing else here; each platform's reader passes the names in.

Only clear marks count: the engine's own library or the JavaScript bundle. Anything else
is "native". A wrong guess costs little (it picks how screens are read from source).
"""

from collections.abc import Iterable

NATIVE = "native"
FLUTTER = "flutter"
REACT_NATIVE = "react-native"

# (framework, marks in Android file names, marks in iOS file names)
_MARKS: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (FLUTTER, ("/libflutter.so", "flutter_assets/"), ("Frameworks/Flutter.framework/",)),
    (REACT_NATIVE, ("assets/index.android.bundle", "/libreactnativejni.so",
                    "/libreactnative.so"),
     ("/main.jsbundle", "Frameworks/React.framework/", "Frameworks/hermes.framework/")),
)


def guess(names: Iterable[str], *, ios: bool) -> str:
    """The framework whose marks appear in `names`, else native."""
    listed = list(names)
    for framework, android, apple in _MARKS:
        marks = apple if ios else android
        if any(mark in name for name in listed for mark in marks):
            return framework
    return NATIVE
