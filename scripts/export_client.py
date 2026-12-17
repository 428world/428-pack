#!/usr/bin/env python3
"""Exports the Client pack from a built site as an .mrpack, for the Modrinth app.

Usage: python3 scripts/export_client.py <site> <folder>

<site> is a folder made by scripts/build_site.py. It is not changed.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import tools
from packs import Pack, PackError, read_toml

CLIENT = "client"


def export_mrpack(site_folder: Path, destination: Path) -> Path:
    """Write 428-client-<version>+<minecraft>.mrpack into a folder, and return its path."""
    pack = Pack(CLIENT, site_folder / CLIENT)
    metadata = pack.metadata()
    version = f"{metadata['version']}+{metadata['versions']['minecraft']}"
    target = destination / f"428-client-{version}.mrpack"
    with tempfile.TemporaryDirectory() as temporary:
        # packwiz rewrites the index when it exports, so work on a copy.
        copy = Pack(CLIENT, Path(temporary) / CLIENT)
        shutil.copytree(pack.path, copy.path)
        exported = Path(temporary) / target.name
        result = subprocess.run(
            [tools.packwiz(), "modrinth", "export", "--output", str(exported)],
            cwd=copy.path,
            capture_output=True,
            text=True,
        )
        output = f"{result.stdout}{result.stderr}"
        if result.returncode != 0:
            raise PackError(f"packwiz could not export the Client pack:\n{output}")
        problems = compare(copy, exported)
        if problems:
            raise PackError(f"Incomplete .mrpack: {'; '.join(problems)}\n{output}")
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(exported, target)
    return target


def compare(pack: Pack, mrpack: Path) -> list[str]:
    """Compare an .mrpack with its pack, because packwiz succeeds even if it skips a mod."""
    expected = {
        f"mods/{read_toml(path)['filename']}" for path in pack.path.glob("mods/*.pw.toml")
    }
    try:
        with zipfile.ZipFile(mrpack) as archive:
            linked = {file["path"] for file in json.loads(archive.read("modrinth.index.json"))["files"]}
            bundled = {
                name
                for name in archive.namelist()
                if name != "modrinth.index.json" and not name.endswith("/")
            }
    except (OSError, zipfile.BadZipFile, KeyError, ValueError) as error:
        return [f"cannot read it: {error}"]
    # Mods must be links to their official downloads, never copies.
    return [f"bundled file: {name}" for name in sorted(bundled)] + [
        f"no link to {name}" for name in sorted(expected - linked)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Export the Client pack as an .mrpack.")
    parser.add_argument("site", type=Path, help="a site built by build_site.py")
    parser.add_argument("folder", type=Path, help="where to write the .mrpack")
    arguments = parser.parse_args()
    try:
        print(export_mrpack(arguments.site, arguments.folder))
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
