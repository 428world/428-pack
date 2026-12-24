"""Installs each pack with packwiz-installer and checks the mods and files that end up installed.

They must match expected/<pack>.toml, and a mod in several packs must be the same build in each.
"""

import hashlib
import json
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import tools
from packs import ROOT, Pack, read_toml
from site_under_test import Site

EXPECTED_DIR = ROOT / "expected"


def run(site: Site) -> list[str]:
    names = {pack.name for pack in site.packs}
    problems = [
        f"expected/{path.name} has no pack in packs/{path.stem}"
        for path in sorted(EXPECTED_DIR.glob("*.toml"))
        if path.stem not in names
    ]
    builds = {}
    for pack in site.packs:
        found, builds[pack.name] = check_pack(site, pack)
        print(f"{pack.name}: {'failed' if found else 'ok'}", flush=True)
        problems += [f"{pack.name}: {problem}" for problem in found]
    return problems + differing_builds(builds)


def check_pack(site: Site, pack: Pack) -> tuple[list[str], dict[str, str]]:
    """The problems found, and the installed build of each mod by mod ID."""
    expected_file = EXPECTED_DIR / f"{pack.name}.toml"
    if not expected_file.exists():
        return [f"expected/{pack.name}.toml is missing"], {}
    expected = read_toml(expected_file)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        failure = install(site.pack_url(pack), expected["side"], folder)
        if failure:
            return [failure], {}
        problems = content_problems(expected, folder)
        problems += mods_not_always_installed(site.folder / pack.name, expected["side"], folder)
        return problems, installed_builds(folder)


def install(pack_url: str, side: str, folder: Path) -> str | None:
    """Install a pack as a server or launcher would. Returns the reason if it fails."""
    command = [
        tools.java(), "-jar", str(tools.download(tools.BOOTSTRAP)),
        "--bootstrap-no-update",
        "--bootstrap-main-jar", str(tools.download(tools.INSTALLER)),
        "--no-gui", "--side", side, pack_url,
    ]
    return tools.run_installer(command, folder, "install")


def content_problems(expected: dict, folder: Path) -> list[str]:
    """Mods and files that are missing or extra, compared with an expected/<pack>.toml."""
    mods, files = Counter(expected["mods"]), expected.get("files", [])
    installed = Counter()
    problems = [f"missing file: {name}" for name in files if not (folder / name).is_file()]
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        name = path.relative_to(folder).as_posix()
        # packwiz.json is packwiz-installer's own record.
        if name == "packwiz.json" or name in files:
            continue
        mod = mod_id(path) if path.parent == folder / "mods" else None
        if mod is None:
            problems.append(f"installed a file that is not a mod or an expected file: {name}")
        else:
            installed[mod] += 1
    problems += [f"missing mod: {mod}" for mod in (mods - installed).elements()]
    problems += [f"extra mod: {mod}" for mod in (installed - mods).elements()]
    return problems


def mods_not_always_installed(served: Path, side: str, folder: Path) -> list[str]:
    """Mods that players can turn off, or that packwiz-installer skipped without an error."""
    problems = []
    for entry in read_toml(served / "index.toml").get("files", []):
        if not entry.get("metafile"):
            continue
        mod = read_toml(served / entry["file"])
        if mod.get("option", {}).get("optional"):
            problems.append(
                f"optional mod: {mod['name']} ({entry['file']}). Every mod must always be "
                "installed, so remove the [option] section from that file"
            )
        elif not (folder / entry["file"]).with_name(mod["filename"]).exists():
            problems.append(
                f"extra mod: {mod['name']} ({entry['file']}) is not installed on the {side} side, "
                f"because its side is {mod.get('side', 'not set')}"
            )
    return problems


def installed_builds(folder: Path) -> dict[str, str]:
    """Each installed mod's file name and hash, by mod ID."""
    return {
        mod: f"{path.name} (SHA-256 {hashlib.sha256(path.read_bytes()).hexdigest()[:12]})"
        for path in sorted((folder / "mods").glob("*"))
        if (mod := mod_id(path))
    }


def differing_builds(builds: dict[str, dict[str, str]]) -> list[str]:
    """Shared mods that are not the same build in every pack that has them."""
    problems = []
    for mod in sorted({mod for mods in builds.values() for mod in mods}):
        shared = {pack: mods[mod] for pack, mods in builds.items() if mod in mods}
        if len(set(shared.values())) > 1:
            listed = ", ".join(f"{pack} has {build}" for pack, build in shared.items())
            problems.append(f"shared mod differs between packs: {mod}: {listed}")
    return problems


def mod_id(path: Path) -> str | None:
    """The mod's ID from its fabric.mod.json, or None if Fabric would not load the file as a mod."""
    if path.suffix != ".jar" or path.name.startswith("."):  # Fabric ignores these names.
        return None
    try:
        with zipfile.ZipFile(path) as jar:
            # strict=False: some mods have raw line breaks inside strings, as Fabric allows.
            return json.loads(jar.read("fabric.mod.json"), strict=False)["id"]
    except (zipfile.BadZipFile, KeyError, ValueError):
        return None
