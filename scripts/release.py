#!/usr/bin/env python3
"""Checks a version tag against the packs and prints the release notes.

Usage: python3 scripts/release.py <tag> [--released <tag> ...]

It only reads the repo, so it is safe to run at any time. It never publishes.
"""

import argparse
import re
import subprocess
import sys
import tomllib

from mod_changes import Mod, PackContents, first_mods, mod_changes
from packs import ROOT, Pack, PackError, differing_versions, discover, read_toml

TAG = re.compile(r"v(?P<version>[0-9]+\.[0-9]+\.[0-9]+)\+(?P<minecraft>[0-9A-Za-z.-]+)")
# The same as in server/start.sh.
MINECRAFT_NUMBERS = re.compile(r"[0-9]+(\.[0-9]+)+")


def check_tag(tag: str, packs: list[Pack]) -> None:
    match = TAG.fullmatch(tag)
    if not match:
        raise PackError(f"{tag!r} is not a version tag. It must look like v1.0.0+26.4.")
    problems = []
    for pack in packs:
        metadata = pack.metadata()
        for name, actual, expected in (
            ("version", metadata.get("version"), match["version"]),
            ("Minecraft", metadata.get("versions", {}).get("minecraft"), match["minecraft"]),
        ):
            if actual != expected:
                problems.append(
                    f"packs/{pack.name}/pack.toml has {name} {actual}, but the tag says {expected}"
                )
    if problems:
        raise PackError("\n".join(problems))


def previous_release(tag: str, released: list[str]) -> str | None:
    """The highest release, which must be older than the tag.

    The site serves one release, so publishing an older one would give everybody older mods.
    """
    releases = [name for name in released if TAG.fullmatch(name)]
    if not releases:
        return None
    previous = max(releases, key=version_number)
    if version_number(tag) <= version_number(previous):
        raise PackError(
            f"{tag} is not newer than {previous}, which is already released or live on the site."
        )
    return previous


def version_number(tag: str) -> tuple[int, ...]:
    return tuple(int(part) for part in TAG.fullmatch(tag)["version"].split("."))


def packs_at(tag: str) -> dict[str, PackContents]:
    """The contents of every pack at a tag, by the name of its folder."""
    try:
        # Look the tag up in git's own list, so that no text from the command line reaches git.
        tag_hash = tag_hashes().get(tag)
        if tag_hash is None:
            raise PackError(
                f"The previous release, {tag}, has no tag in this repo. Run git fetch --tags."
            )
        files = git("ls-tree", "-r", "-z", "--name-only", tag_hash, "packs/").split("\0")
        packs = {
            match[1]: PackContents(match[1], toml_at(tag_hash, file), {})
            for file in files
            if (match := re.fullmatch(r"packs/([^/]+)/pack\.toml", file))
        }
        for file in files:
            match = re.fullmatch(r"packs/([^/]+)/mods/([^/]+\.pw\.toml)", file)
            if match and match[1] in packs:
                contents = toml_at(tag_hash, file)
                # It only gives the link, which the notes never show for an old version.
                contents.pop("update", None)
                packs[match[1]].mods[match[2]] = Mod.from_toml(contents, f"{file} at {tag}")
        return packs
    except (subprocess.CalledProcessError, ValueError) as error:
        detail = getattr(error, "stderr", None) or error
        raise PackError(
            f"Cannot read the packs of the previous release, {tag}.\n{detail}"
        ) from error


def toml_at(tag_hash: str, file: str) -> dict:
    try:
        return tomllib.loads(git("show", f"{tag_hash}:{file}"))
    except ValueError as error:
        raise ValueError(f"{file}: {error}") from error


def tag_hashes() -> dict[str, str]:
    """The hash of the object that each version tag in the repo points to, by tag name."""
    lines = git("for-each-ref", "--format=%(objectname) %(refname:strip=2)", "refs/tags/v*")
    return {tag: tag_hash for tag_hash, tag in (line.split(" ", 1) for line in lines.splitlines())}


def git(*arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, encoding="utf-8", check=True
    ).stdout


def shared_versions(packs: dict[str, PackContents]) -> dict[str, str]:
    """The Minecraft and loader versions, which must be the same in every pack."""
    metadata = {name: pack.metadata for name, pack in packs.items()}
    problems = differing_versions(metadata) if packs else ["There are no packs"]
    if problems:
        raise PackError("\n".join(problems))
    versions = next(iter(metadata.values())).get("versions", {})
    return {"Minecraft": versions.get("minecraft"), "Fabric loader": versions.get("fabric")}


def packs_now() -> dict[str, PackContents]:
    """The current contents of every pack, by the name of its folder."""
    return {
        pack.name: PackContents(
            pack.name,
            pack.metadata(),
            {path.name: Mod.from_toml(read_toml(path), str(path)) for path in pack.mod_files()},
        )
        for pack in discover()
    }


def prepare(tag: str, released: list[str]) -> str:
    """Check a tag against the packs and the earlier releases, and return the release notes."""
    check_tag(tag, discover())
    previous = previous_release(tag, released)
    current = packs_now()
    versions = shared_versions(current)
    if previous is None:
        return "\n\n".join(
            [summary(versions), "This is the first release.", *first_mods(current)]
        )
    before = packs_at(previous)
    return "\n\n".join(
        [
            version_changes(shared_versions(before), versions, previous),
            mod_changes(before, current, previous),
        ]
    )


def summary(versions: dict[str, str]) -> str:
    return ", ".join(f"{name} {version}" for name, version in versions.items()) + "."


def version_changes(before: dict[str, str], current: dict[str, str], previous: str) -> str:
    """The part of the release notes that says whether Minecraft or the loader changed."""
    changes = [
        f"> - {name} changed from {before[name]} to {version}."
        for name, version in current.items()
        if before[name] != version
    ]
    if not changes:
        return f"{summary(current)} These versions have not changed since {previous}."
    return "\n".join(
        [
            summary(current),
            "",
            "> [!IMPORTANT]",
            f"> Since {previous}:",
            ">",
            *changes,
            ">",
            "> Prism Launcher members: accept the prompt to change versions at the next launch.",
            "> Modrinth app members: [change the versions in your instance]"
            "(https://github.com/428world/428-pack#modrinth-app) before the next launch.",
            *operator_steps(before, current),
        ]
    )


def operator_steps(before: dict[str, str], current: dict[str, str]) -> list[str]:
    """What the operators of SMP and CMP do after a version change. server/start.sh does the rest."""
    minecraft = current["Minecraft"]
    if before["Minecraft"] == minecraft:
        return [
            "> Server operators: SMP and CMP install this loader version by themselves at their next "
            "start, without approval."
        ]
    if not can_upgrade(before["Minecraft"], minecraft):
        return [
            "> Server operators: SMP and CMP **do not start with this release**, because they never "
            f"move from Minecraft {before['Minecraft']} to {minecraft}. `ALLOW_MINECRAFT` cannot "
            "approve it. To keep the installed release running, add this to `environment` in "
            "MCDReforged's `config.yml` on each of them before the next restart:",
            ">",
            "> ```yaml",
            '>   SKIP_PACK_UPDATE: "1"',
            "> ```",
        ]
    return [
        "> Server operators: SMP and CMP keep their installed release until you approve Minecraft "
        f"{minecraft} on each of them. The upgrade converts the world, and only a backup can undo "
        "that. Stop SMP or CMP and **back up its world, `mods` and `packwiz.json`** first. Then "
        "[approve the upgrade](https://github.com/428world/428-pack#approve-a-minecraft-upgrade): "
        "add this to `environment` in MCDReforged's `config.yml`, with the quotes, and start it.",
        ">",
        "> ```yaml",
        f'>   ALLOW_MINECRAFT: "{minecraft}"',
        "> ```",
    ]


def can_upgrade(installed: str, released: str) -> bool:
    """Whether server/start.sh can upgrade to this Minecraft version, if an operator approves it.

    It compares versions by their numbers, and refuses an older one and one that has another form.
    """
    if not MINECRAFT_NUMBERS.fullmatch(released):
        return False
    if not MINECRAFT_NUMBERS.fullmatch(installed):
        return True
    old, new = ([int(part) for part in version.split(".")] for version in (installed, released))
    return new > old


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check a version tag and print the release notes. Publishes nothing."
    )
    parser.add_argument("tag", help="the version tag, such as v1.0.0+26.4")
    parser.add_argument(
        "--released",
        nargs="*",
        default=[],
        metavar="TAG",
        help="the tags of all earlier releases. Leave it out for the first release",
    )
    arguments = parser.parse_args()
    try:
        print(prepare(arguments.tag, arguments.released))
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
