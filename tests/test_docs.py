"""The README is also the package's page on PyPI, which cannot follow a link by path."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWN = "https://github.com/msr2604/mobile-app-depot/blob/main/"


def test_the_readmes_links_work_on_pypi_too() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)\s]+)\)", readme)
    assert [link for link in links if not link.startswith("https://")] == []
    own = [link.removeprefix(OWN) for link in links if link.startswith(OWN)]
    assert own, "the README links nothing of its own"
    for path in own:
        assert (ROOT / path).is_file(), f"the README links {path}, which is not here"
