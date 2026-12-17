"""Installs each pack with packwiz-installer and compares the mods with expected/<pack>.toml."""

import json
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import tools
from packs import ROOT, Pack, read_toml
from site_under_test import Site

EXPECTED_DIR = ROOT / "expected"
TIMEOUT_SECONDS = 600


def run(site: Site) -> list[str]:
    names = {pack.name for pack in site.packs}
    problems = [
        f"expected/{path.name} has no pack in packs/{path.stem}"
        for path in sorted(EXPECTED_DIR.glob("*.toml"))
        if path.stem not in names
    ]
    for pack in site.packs:
        found = check_pack(site, pack)
        print(f"{pack.name}: {'failed' if found else 'ok'}", flush=True)
        problems += [f"{pack.name}: {problem}" for problem in found]
    return problems


def check_pack(site: Site, pack: Pack) -> list[str]:
    expected_file = EXPECTED_DIR / f"{pack.name}.toml"
    if not expected_file.exists():
        return [f"expected/{pack.name}.toml is missing"]
    expected = read_toml(expected_file)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        failure = install(site.pack_url(pack), expected["side"], folder)
        if failure:
            return [failure]
        return compare(Counter(expected["mods"]), folder) + skipped(
            site.folder / pack.name, expected["side"], folder
        )


def install(pack_url: str, side: str, folder: Path) -> str | None:
    """Install a pack as a server or launcher would. Returns the reason if it fails."""
    command = [
        tools.java(), "-jar", str(tools.download(tools.BOOTSTRAP)),
        "--bootstrap-no-update",
        "--bootstrap-main-jar", str(tools.download(tools.INSTALLER)),
        "--no-gui", "--side", side, pack_url,
    ]
    try:
        result = subprocess.run(
            command,
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"install took longer than {TIMEOUT_SECONDS} seconds"
    if result.returncode != 0:
        return f"install failed with exit code {result.returncode}:\n{result.stdout}"
    return None


def compare(expected: Counter, folder: Path) -> list[str]:
    installed = Counter()
    problems = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        name = path.relative_to(folder).as_posix()
        if name == "packwiz.json":  # packwiz-installer's own record
            continue
        mod = mod_id(path) if path.parent == folder / "mods" else None
        if mod is None:
            problems.append(f"installed a file that is not a mod: {name}")
        else:
            installed[mod] += 1
    problems += [f"missing mod: {mod}" for mod in (expected - installed).elements()]
    problems += [f"extra mod: {mod}" for mod in (installed - expected).elements()]
    return problems


def skipped(served: Path, side: str, folder: Path) -> list[str]:
    """Mods in the pack that packwiz-installer left out, which it does without an error."""
    problems = []
    for entry in read_toml(served / "index.toml").get("files", []):
        if not entry.get("metafile"):
            continue
        mod = read_toml(served / entry["file"])
        if not (folder / entry["file"]).with_name(mod["filename"]).exists():
            problems.append(
                f"extra mod: {mod['name']} ({entry['file']}) is not installed on the {side} side, "
                f"because its side is {mod.get('side', 'not set')}"
            )
    return problems


def mod_id(path: Path) -> str | None:
    """The mod's ID from its fabric.mod.json, or None if the file is not a Fabric mod."""
    try:
        with zipfile.ZipFile(path) as jar:
            # strict=False: some mods have raw line breaks inside strings, as Fabric allows.
            return json.loads(jar.read("fabric.mod.json"), strict=False)["id"]
    except (zipfile.BadZipFile, KeyError, ValueError):
        return None
