"""Finds the packs in this repo. A folder in packs/ with a pack.toml is a pack."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKS_DIR = ROOT / "packs"


class PackError(Exception):
    """A problem in the repo or its tools that stops the command."""


@dataclass(frozen=True)
class Pack:
    name: str
    path: Path

    def metadata(self) -> dict:
        """The contents of pack.toml: name, version, versions.minecraft, ..."""
        return read_toml(self.path / "pack.toml")

    def mod_files(self) -> list[Path]:
        return sorted(self.path.glob("mods/*.pw.toml"))


def read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PackError(f"Cannot read {path}: {error}") from error


def discover() -> list[Pack]:
    packs = [Pack(p.parent.name, p.parent) for p in sorted(PACKS_DIR.glob("*/pack.toml"))]
    if not packs:
        raise PackError(f"No packs found in {PACKS_DIR}")
    return packs


def differing_versions(packs: dict[str, dict]) -> list[str]:
    """Pack, Minecraft and loader versions that differ, given each pack's metadata by name."""
    declared = {
        name: {"pack": metadata.get("version"), **metadata.get("versions", {})}
        for name, metadata in packs.items()
    }
    problems = []
    for kind in sorted({kind for versions in declared.values() for kind in versions}):
        values = {name: versions.get(kind) for name, versions in declared.items()}
        if len(set(values.values())) > 1:
            listed = ", ".join(f"{name} has {value or 'none'}" for name, value in values.items())
            problems.append(f"{kind} version differs between packs: {listed}")
    return problems
