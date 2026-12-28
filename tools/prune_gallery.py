"""Limit the current release tree to three versioned screenshot galleries.

Do not rewrite historical commits or tags. The current gallery must exist and
be the newest; never remove a non-version directory or a symbolic link.
"""
import json
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "preview" / "screenshots"
VERSION = json.loads((ROOT / "custom_components/deye_ems/manifest.json").read_text())["version"]
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")


def outdated_galleries(root, current):
    if not _VERSION.fullmatch(current):
        raise ValueError("Invalid current release")
    candidates = []
    for path in root.iterdir():
        if not _VERSION.fullmatch(path.name):
            continue
        if path.is_symlink() or not path.is_dir():
            raise ValueError(f"Unexpected versioned gallery: {path.name}")
        candidates.append(path)
    ranked = sorted(candidates, key=lambda p: tuple(int(v) for v in p.name.split(".")), reverse=True)
    if not ranked or ranked[0].name != current:
        raise ValueError("The current gallery must exist and be newest")
    return ranked[3:]


def prune(root, current):
    for path in outdated_galleries(root, current):
        # Candidates are verified direct version-named children of this root.
        if path.parent != root or path.is_symlink():
            raise ValueError("Unexpected gallery path")
        shutil.rmtree(path)
        print("Removed historical gallery from current tree:", path.name)


if __name__ == "__main__":
    prune(GALLERY, VERSION)
