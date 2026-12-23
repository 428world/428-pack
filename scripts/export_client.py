#!/usr/bin/env python3
"""Exports the Client pack from a built site, as one file for each launcher.

Usage: python3 scripts/export_client.py <site> <folder>

It writes an .mrpack for the Modrinth app and an instance for Prism Launcher. Neither contains or
links to mods. Both contain packwiz-installer, which a command runs before each launch to install the
mods from CLIENT_URL. Prism's instance has that command. An .mrpack cannot have one, so it does not
contain the URL either: members paste the command, with the URL, from the README.

<site> is a folder made by scripts/build_site.py. It is not changed.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

import tools
from packs import ROOT, Pack, PackError

CLIENT = "client"
CLIENT_URL = f"https://428world.github.io/428-pack/{CLIENT}/pack.toml"
LOGO = ROOT / "assets" / "logo.png"
# Prism keeps all icons in one folder, so this name must not be one that another instance uses.
PRISM_ICON = "428-client"


def export_modrinth(site_folder: Path, destination: Path) -> Path:
    """Write the .mrpack for the Modrinth app into a folder, and return its path."""
    metadata = Pack(CLIENT, site_folder / CLIENT).metadata()
    versions = metadata["versions"]
    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": f"{metadata['version']}+{versions['minecraft']}",
        "name": metadata["name"],
        # No links to mods. packwiz-installer never removes a mod that it did not install, so a mod
        # from here would stay next to its newer build.
        "files": [],
        "dependencies": {"minecraft": versions["minecraft"], "fabric-loader": versions["fabric"]},
    }
    # No version in the name, because members import the file only once.
    target = destination / "428-client-modrinth.mrpack"
    # The Modrinth app only accepts an icon with this name.
    files = {"modrinth.index.json": to_json(index), "icon.png": LOGO.read_bytes()}
    write_archive(target, files, "overrides")
    return target


def export_prism(site_folder: Path, destination: Path) -> Path:
    """Write the Prism Launcher instance into a folder, and return its path."""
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
    files = {
        "instance.cfg": instance_config(),
        "mmc-pack.json": to_json(components),
        f"{PRISM_ICON}.png": LOGO.read_bytes(),
    }
    write_archive(target, files, "minecraft")
    return target


def to_json(value: dict) -> str:
    return json.dumps(value, indent=4) + "\n"


def write_archive(target: Path, files: dict[str, str | bytes], game_folder: str) -> None:
    """Write a ZIP with these files, and with packwiz-installer in the game's folder."""
    tool_files = [tools.download(tool) for tool in (tools.BOOTSTRAP, tools.INSTALLER)]
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        for path in tool_files:
            archive.write(path, f"{game_folder}/{path.name}")
        archive.write(ROOT / "licenses" / "packwiz.txt", f"{game_folder}/packwiz-licenses.txt")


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
iconKey={PRISM_ICON}
OverrideCommands=true
PreLaunchCommand="{escaped}"
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Export the Client pack for each launcher.")
    parser.add_argument("site", type=Path, help="a site built by build_site.py")
    parser.add_argument("folder", type=Path, help="where to write the files")
    arguments = parser.parse_args()
    try:
        for export in (export_modrinth, export_prism):
            print(export(arguments.site, arguments.folder))
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
