"""Exports the Client pack for each launcher, as a release does, and discards the files.

The Prism instance is also launched as far as its pre-launch command, which must install the pack.
"""

import configparser
import json
import re
import shlex
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import tools
from checks.install import EXPECTED_DIR, mod_list_problems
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
        try:
            print(f"{export_mrpack(site.folder, folder).name}: ok", flush=True)
        except PackError as error:
            problems.append(str(error))
        try:
            exported = export_prism(site.folder, folder)
            found = check_prism(site, exported, folder / "instance")
            print(f"{exported.name}: {'failed' if found else 'ok'}", flush=True)
            problems += [f"{exported.name}: {problem}" for problem in found]
        except PackError as error:
            problems.append(str(error))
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
    failure = tools.run_installer(
        [variables.get(argument, argument) for argument in command], game, "the pre-launch command"
    )
    if failure:
        return [*problems, failure]

    if (instance / "mmc-pack.json").read_bytes() != components:
        problems.append("packwiz-installer changed the versions in mmc-pack.json")
    for path in shipped:
        path.unlink()
    expected = Counter(read_toml(EXPECTED_DIR / f"{CLIENT}.toml")["mods"])
    return problems + mod_list_problems(expected, game)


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
