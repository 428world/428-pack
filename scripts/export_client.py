#!/usr/bin/env python3
"""Exports the Client pack from a built site, as one file for each launcher.

Usage: python3 scripts/export_client.py <site> <folder>

It writes an .mrpack for the Modrinth app and an instance for Prism Launcher.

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
from packs import ROOT, Pack, PackError, read_toml

CLIENT = "client"
CLIENT_URL = f"https://428world.github.io/428-pack/{CLIENT}/pack.toml"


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
        problems = mrpack_problems(copy, exported)
        if problems:
            raise PackError(f"Incomplete .mrpack: {'; '.join(problems)}\n{output}")
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(exported, target)
    return target


def mrpack_problems(pack: Pack, mrpack: Path) -> list[str]:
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


def export_prism(site_folder: Path, destination: Path) -> Path:
    """Write the Prism Launcher instance into a folder, and return its path.

    The instance contains no mods. Before each launch it installs them from CLIENT_URL.
    """
    versions = Pack(CLIENT, site_folder / CLIENT).metadata()["versions"]
    # Prism adds the libraries these need, such as LWJGL, at the first launch.
    components = {
        "formatVersion": 1,
        "components": [
            {"uid": "net.minecraft", "version": versions["minecraft"], "important": True},
            {"uid": "net.fabricmc.fabric-loader", "version": versions["fabric"]},
        ],
    }
    # No version in the name, because Prism names the instance after the file and then updates it.
    target = destination / "428-client-prism.zip"
    tool_files = [tools.download(tool) for tool in (tools.BOOTSTRAP, tools.INSTALLER)]
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("instance.cfg", instance_config())
        archive.writestr("mmc-pack.json", json.dumps(components, indent=4) + "\n")
        for path in tool_files:
            archive.write(path, f"minecraft/{path.name}")
        archive.write(ROOT / "licenses" / "packwiz.txt", "minecraft/packwiz-licenses.txt")
    return target


def instance_config() -> str:
    """Prism's instance.cfg, in Qt's INI format.

    The command runs in the minecraft folder. --bootstrap-no-update keeps it to the installer in
    the instance. Without it, the bootstrap runs the newest installer without checking its hash.
    """
    command = f'"$INST_JAVA" -jar packwiz-installer-bootstrap.jar --bootstrap-no-update {CLIENT_URL}'
    escaped = command.replace('"', r'\"')
    return f"""[General]
ConfigVersion=1.2
InstanceType=OneSix
OverrideCommands=true
PreLaunchCommand="{escaped}"
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Export the Client pack for each launcher.")
    parser.add_argument("site", type=Path, help="a site built by build_site.py")
    parser.add_argument("folder", type=Path, help="where to write the files")
    arguments = parser.parse_args()
    try:
        for export in (export_mrpack, export_prism):
            print(export(arguments.site, arguments.folder))
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
