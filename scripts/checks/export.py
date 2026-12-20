"""Exports the Client pack for each launcher, as a release does, and discards the files.

Each is also unpacked as its launcher does, and launched as far as its pre-launch command, which
must install the pack. Members of the Modrinth app paste that command from the README.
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
from export_client import CLIENT, export_modrinth, export_prism
from packs import ROOT, Pack, PackError, read_toml
from site_under_test import Site

# Written out here, not imported, because members' instances keep this URL forever.
SITE_URL = "https://428world.github.io/428-pack"
CLIENT_URL = f"{SITE_URL}/client/pack.toml"

# The pre-launch hook that members paste into the Modrinth app. The README must have the same one.
# It is a separate copy of the exporter's command on purpose, so that this check is independent.
MODRINTH_HOOK = (
    f'"$INST_JAVA" -jar packwiz-installer-bootstrap.jar --bootstrap-no-update {CLIENT_URL}'
)
MODRINTH_FILES = {
    "icon.png",
    "modrinth.index.json",
    "overrides/packwiz-installer-bootstrap.jar",
    "overrides/packwiz-installer.jar",
    "overrides/packwiz-licenses.txt",
}


def run(site: Site) -> list[str]:
    problems = readme_hook_problems((ROOT / "README.md").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        for export, check in ((export_modrinth, check_modrinth), (export_prism, check_prism)):
            try:
                exported = export(site.folder, folder)
                found = check(site, exported, folder / exported.stem)
                print(f"{exported.name}: {'failed' if found else 'ok'}", flush=True)
                problems += [f"{exported.name}: {problem}" for problem in found]
            except PackError as error:
                problems.append(str(error))
    return problems


def readme_hook_problems(readme: str) -> list[str]:
    """Compare the README's hook with the one that check_modrinth runs."""
    hooks = [line.strip() for line in readme.splitlines() if "packwiz-installer-bootstrap.jar" in line]
    if not hooks:
        return [f"README.md does not have the Modrinth app's hook: {MODRINTH_HOOK}"]
    return [
        f"README.md has a hook that differs from the tested one: {hook}, expected {MODRINTH_HOOK}"
        for hook in hooks
        if hook != MODRINTH_HOOK
    ]


def check_modrinth(site: Site, exported: Path, instance: Path) -> list[str]:
    """Unpack the .mrpack as the Modrinth app does, then run the hook."""
    with zipfile.ZipFile(exported) as archive:
        names = {name for name in archive.namelist() if not name.endswith("/")}
        index = json.loads(archive.read("modrinth.index.json"))
        archive.extractall(instance)
    versions = Pack(CLIENT, site.folder / CLIENT).metadata()["versions"]
    expected = {"minecraft": versions["minecraft"], "fabric-loader": versions["fabric"]}
    problems = []
    if index["dependencies"] != expected:
        problems.append(f"modrinth.index.json has {index['dependencies']}, expected {expected}")
    # packwiz-installer never removes a mod that it did not install, so the app must not add any.
    problems += [f"linked file: {file['path']}" for file in index["files"]]
    problems += [f"unexpected file: {name}" for name in sorted(names - MODRINTH_FILES)]
    problems += [f"missing file: {name}" for name in sorted(MODRINTH_FILES - names)]
    if problems:
        return problems

    # The app fills in the variables before it splits the command.
    hook = MODRINTH_HOOK.replace("$INST_JAVA", tools.java())
    command = shlex.split(hook.replace(CLIENT_URL, f"{site.url}/client/pack.toml"))
    return install_problems(command, instance / "overrides", "the hook")


def check_prism(site: Site, exported: Path, instance: Path) -> list[str]:
    """Unpack the instance as Prism Launcher does, then run its pre-launch command."""
    with zipfile.ZipFile(exported) as archive:
        archive.extractall(instance)
    game = instance / "minecraft"
    components = (instance / "mmc-pack.json").read_bytes()
    problems = check_versions(json.loads(components), Pack(CLIENT, site.folder / CLIENT))
    problems += prism_icon_problems(instance)

    command = shlex.split(pre_launch_command(instance / "instance.cfg"))
    if command.count(CLIENT_URL) != 1:
        return [*problems, f"the pre-launch command does not use {CLIENT_URL}: {command}"]
    variables = {"$INST_JAVA": tools.java(), CLIENT_URL: f"{site.url}/client/pack.toml"}
    problems += install_problems(
        [variables.get(argument, argument) for argument in command], game, "the pre-launch command"
    )
    if (instance / "mmc-pack.json").read_bytes() != components:
        problems.append("packwiz-installer changed the versions in mmc-pack.json")
    return problems


def prism_icon_problems(instance: Path) -> list[str]:
    """Find the icon as Prism Launcher does: an image at the root, named after the icon key."""
    icon = read_instance_config(instance / "instance.cfg").get("iconKey", "default")
    if icon == "default":
        return ["instance.cfg has no iconKey, so the logo would replace Prism's default icon"]
    return [] if (instance / f"{icon}.png").is_file() else [f"missing file: {icon}.png"]


def install_problems(command: list[str], game: Path, name: str) -> list[str]:
    """Run a pre-launch command in the game's folder, and compare the mods with the expected list."""
    shipped = [path for path in game.rglob("*") if path.is_file()]
    failure = tools.run_installer(command, game, name)
    if failure:
        return [failure]
    for path in shipped:
        path.unlink()
    expected = Counter(read_toml(EXPECTED_DIR / f"{CLIENT}.toml")["mods"])
    return mod_list_problems(expected, game)


def check_versions(components: dict, pack: Pack) -> list[str]:
    actual = {component["uid"]: component["version"] for component in components["components"]}
    versions = pack.metadata()["versions"]
    expected = {
        "net.minecraft": versions["minecraft"],
        "net.fabricmc.fabric-loader": versions["fabric"],
    }
    return [] if actual == expected else [f"mmc-pack.json has {actual}, expected {expected}"]


def pre_launch_command(config: Path) -> str:
    """Read the command as Prism Launcher does."""
    general = read_instance_config(config)
    if not general.getboolean("OverrideCommands"):
        return ""  # Prism ignores the command without this setting.
    value = general["PreLaunchCommand"].removeprefix('"').removesuffix('"')
    return re.sub(r"\\(.)", r"\1", value)


def read_instance_config(config: Path) -> configparser.SectionProxy:
    """Read the settings in an instance.cfg. The file is in Qt's INI format."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(config, encoding="utf-8")
    return parser["General"]
