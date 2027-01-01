"""No GPL code in what we install. open-tamil's metadata says MIT, yet several of its modules are marked
GPL v3 and loaded with it, so this reads the source files and does not trust the metadata alone."""
import re
from importlib.metadata import distributions

# Notices as they are written in file headers. Not bare "GPL": licence tools list that as data.
_GPL = re.compile(r"GNU (Lesser |Affero )?General Public Licen[sc]e|under (the )?(terms of (the )?)?(GNU )?[AL]?GPL", re.I)


def test_gpl_notices_are_recognised():
    """The three forms found in open-tamil 1.1."""
    for text in ("# Licensed under GPL Version 3", "# modify it under the terms of the GNU General Public License",
                 "It is distributed under terms of GNU GPLv3."):
        assert _GPL.search(text), text


def test_no_installed_package_contains_gpl_code():
    found = []
    for dist in distributions():
        meta = dist.metadata
        stated = [meta.get("License-Expression") or "", (meta.get("License") or "")[:200],
                  *(c for c in meta.get_all("Classifier") or [] if c.startswith("License"))]
        if any(re.search(r"GPL|General Public", s) for s in stated):
            found.append(f"{meta['Name']}: {stated}")
        for f in dist.files or []:
            if f.suffix == ".py" and ".." not in f.parts:
                path = f.locate()
                if path.is_file() and _GPL.search(path.read_text("utf-8", errors="ignore")):
                    found.append(f"{meta['Name']}: {f}")
    assert not found, "GPL code among the dependencies (see LICENSING.md):\n" + "\n".join(found)
