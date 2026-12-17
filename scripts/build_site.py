#!/usr/bin/env python3
"""Builds the site that launchers and servers download packs from.

Usage: python3 scripts/build_site.py <folder>

Each pack is served at <site>/<pack>/pack.toml. The build fails if a pack's index
is out of date.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import tools
from packs import Pack, PackError, discover, read_toml


def build_site(destination: Path) -> list[Pack]:
    """Build every pack into an empty or missing folder, and return the packs."""
    if destination.exists() and any(destination.iterdir()):
        raise PackError(f"{destination} is not empty")
    packs = discover()
    stale = [pack.name for pack in packs if not index_is_current(pack)]
    if stale:
        fixes = "".join(f"\n  (cd packs/{name} && packwiz refresh)" for name in stale)
        raise PackError(f"Index out of date: {', '.join(stale)}. Run:{fixes}")
    for pack in packs:
        copy_pack(pack, destination / pack.name)
    return packs


def index_is_current(pack: Pack) -> bool:
    """Refresh a copy of the pack and see whether that changes anything."""
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / pack.name
        shutil.copytree(pack.path, copy)
        result = subprocess.run(
            [tools.packwiz(), "refresh"], cwd=copy, capture_output=True, text=True
        )
        if result.returncode != 0:
            raise PackError(
                f"packwiz refresh failed for {pack.name}:\n{result.stdout}{result.stderr}"
            )
        return all(
            (copy / name).read_bytes() == (pack.path / name).read_bytes()
            for name in ("pack.toml", "index.toml")
        )


def copy_pack(pack: Pack, destination: Path) -> None:
    """Copy only what the index lists, so stray local files are never served."""
    index = read_toml(pack.path / "index.toml")
    for name in ["pack.toml", "index.toml", *(f["file"] for f in index.get("files", []))]:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pack.path / name, target)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the site that serves the packs.")
    parser.add_argument("folder", type=Path, help="an empty or missing folder")
    folder = parser.parse_args().folder
    try:
        packs = build_site(folder)
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Built {', '.join(pack.name for pack in packs)} in {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
