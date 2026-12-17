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

from packs import ROOT, Pack, PackError, discover

TAG = re.compile(r"v(?P<version>[0-9]+\.[0-9]+\.[0-9]+)\+(?P<minecraft>[0-9A-Za-z.-]+)")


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

    The site serves one release, so publishing an older one would downgrade everybody.
    """
    releases = [name for name in released if TAG.fullmatch(name)]
    if not releases:
        return None
    previous = max(releases, key=version_number)
    if version_number(tag) <= version_number(previous):
        raise PackError(f"{tag} is not newer than {previous}, which is already released.")
    return previous


def version_number(tag: str) -> tuple[int, ...]:
    return tuple(int(part) for part in TAG.fullmatch(tag)["version"].split("."))


def packs_at(tag: str) -> list[dict]:
    """The contents of every pack.toml at a tag."""
    ref = f"refs/tags/{tag}"
    try:
        files = git("ls-tree", "-r", "--name-only", ref, "packs/").splitlines()
        return [
            tomllib.loads(git("show", f"{ref}:{file}"))
            for file in files
            if re.fullmatch(r"packs/[^/]+/pack\.toml", file)
        ]
    except (subprocess.CalledProcessError, tomllib.TOMLDecodeError) as error:
        detail = getattr(error, "stderr", None) or error
        raise PackError(
            f"Cannot read the packs of the previous release, {tag}. "
            f"If the tag is missing, run git fetch --tags.\n{detail}"
        ) from error


def git(*arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, encoding="utf-8", check=True
    ).stdout


def shared_versions(packs: list[dict]) -> dict[str, str]:
    """The Minecraft and loader versions, which are the same in every pack."""
    shared = {}
    for key, name in (("minecraft", "Minecraft"), ("fabric", "Fabric loader")):
        found = {str(pack.get("versions", {}).get(key)) for pack in packs}
        if len(found) != 1:
            raise PackError(f"The packs have different {name} versions: {', '.join(sorted(found))}")
        shared[name] = found.pop()
    return shared


def release_notes(current: dict[str, str], previous: str | None) -> str:
    summary = ", ".join(f"{name} {version}" for name, version in current.items())
    if previous is None:
        return f"{summary}.\n\nThis is the first release."
    before = shared_versions(packs_at(previous))
    changes = [
        f"> - {name} changed from {before[name]} to {version}."
        for name, version in current.items()
        if before[name] != version
    ]
    if not changes:
        return f"{summary}. These versions have not changed since {previous}."
    return "\n".join(
        [
            f"{summary}.",
            "",
            "> [!IMPORTANT]",
            f"> Since {previous}:",
            ">",
            *changes,
            ">",
            "> Prism Launcher members: accept the prompt to change versions at the next launch.",
            "> Server operators: install the Fabric server with these versions before the restart.",
        ]
    )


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
        packs = discover()
        check_tag(arguments.tag, packs)
        previous = previous_release(arguments.tag, arguments.released)
        notes = release_notes(shared_versions([pack.metadata() for pack in packs]), previous)
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
