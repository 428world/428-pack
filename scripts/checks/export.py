"""Exports the Client pack for each launcher, as a release does, and discards the files.

The Prism instance is also launched as far as its pre-launch command, which must install the pack.
"""

import configparser
import json
import os
import re
import shlex
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import tools
from checks.install import EXPECTED_DIR, TIMEOUT_SECONDS, compare
from export_client import CLIENT, export_mrpack, export_prism
from packs import Pack, PackError, read_toml
from site_under_test import Site

# Written out here, not imported, because members' instances keep this URL forever.
SITE_URL = "https://428world.github.io/428-pack"
CLIENT_URL = f"{SITE_URL}/client/pack.toml"


def run(site: Site) -> list[str]:
    problems = []
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        for export, check in ((export_mrpack, None), (export_prism, check_prism)):
            try:
                exported = export(site.folder, folder)
            except PackError as error:
                problems.append(str(error))
                continue
            found = check(site, exported, folder / "instance") if check else []
            print(f"{exported.name}: {'failed' if found else 'ok'}", flush=True)
            problems += [f"{exported.name}: {problem}" for problem in found]
    return problems


def check_prism(site: Site, exported: Path, instance: Path) -> list[str]:
    """Unpack the instance as Prism Launcher does, then run its pre-launch command."""
    with zipfile.ZipFile(exported) as archive:
        archive.extractall(instance)
    game = instance / "minecraft"
    shipped = [path for path in game.rglob("*") if path.is_file()]
    components = (instance / "mmc-pack.json").read_bytes()
    problems = check_versions(json.loads(components), Pack(CLIENT, site.folder / CLIENT))

    command = shlex.split(pre_launch_command(instance / "instance.cfg"))
    if command.count(CLIENT_URL) != 1:
        return [*problems, f"the pre-launch command does not use {CLIENT_URL}: {command}"]
    variables = {"$INST_JAVA": tools.java(), CLIENT_URL: f"{site.url}/client/pack.toml"}
    failure = launch([variables.get(argument, argument) for argument in command], game)
    if failure:
        return [*problems, failure]

    if (instance / "mmc-pack.json").read_bytes() != components:
        problems.append("packwiz-installer changed the versions in mmc-pack.json")
    for path in shipped:
        path.unlink()
    expected = Counter(read_toml(EXPECTED_DIR / f"{CLIENT}.toml")["mods"])
    return problems + compare(expected, game)


def check_versions(components: dict, pack: Pack) -> list[str]:
    actual = {component["uid"]: component["version"] for component in components["components"]}
    versions = pack.metadata()["versions"]
    expected = {
        "net.minecraft": versions["minecraft"],
        "net.fabricmc.fabric-loader": versions["fabric"],
    }
    return [] if actual == expected else [f"mmc-pack.json has {actual}, expected {expected}"]


def pre_launch_command(config: Path) -> str:
    """Read the command as Prism Launcher does. The file is in Qt's INI format."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(config, encoding="utf-8")
    general = parser["General"]
    if not general.getboolean("OverrideCommands"):
        return ""  # Prism ignores the command without this setting.
    value = general["PreLaunchCommand"].removeprefix('"').removesuffix('"')
    return re.sub(r"\\(.)", r"\1", value)


def launch(command: list[str], folder: Path) -> str | None:
    """Run a pre-launch command. Returns the reason if it fails."""
    try:
        result = subprocess.run(
            command,
            cwd=folder,
            # Members see a window. Without this, so would whoever runs the check.
            env={**os.environ, "JAVA_TOOL_OPTIONS": "-Djava.awt.headless=true"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"the pre-launch command took longer than {TIMEOUT_SECONDS} seconds"
    if result.returncode != 0:
        return f"the pre-launch command failed with exit code {result.returncode}:\n{result.stdout}"
    return None
