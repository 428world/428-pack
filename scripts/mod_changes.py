"""Lists the mod changes between two versions of the packs, as Markdown for the release notes."""

import re
from dataclasses import dataclass, replace
from urllib.parse import quote, unquote

from packs import PackError

# The last two parts are for list markers: "- " or "+ " at the start, and "1. " or "1) ".
MARKDOWN = re.compile(r"[\\`*_~\[\]<>&#]|^[-+]|(?<=\d)[.)](?= )")


@dataclass(frozen=True)
class Mod:
    name: str
    version: str
    hash_format: str
    hash: str
    url: str | None

    @classmethod
    def from_toml(cls, contents: dict, path: str) -> "Mod":
        """Read a mod file that packwiz wrote. The path is only for the error message."""
        try:
            mod = cls(
                name=contents["name"],
                version=contents["filename"].removesuffix(".jar"),
                hash_format=contents["download"]["hash-format"],
                hash=contents["download"]["hash"],
                url=version_url(contents.get("update", {}), contents["download"].get("url", "")),
            )
        except KeyError as error:
            raise PackError(f"Cannot read {path}: it has no {error}") from error
        except (AttributeError, TypeError) as error:
            raise PackError(f"Cannot read {path}: {error}") from error
        if not all(isinstance(text, str) for text in (mod.name, mod.hash_format, mod.hash)):
            raise PackError(f"Cannot read {path}: its name, hash format and hash must be text")
        return mod

    def replaces(self, old: "Mod") -> bool:
        """Whether the JAR changed. Hashes in different formats cannot show that."""
        if self.hash_format != old.hash_format:
            return self.version != old.version
        return self.hash != old.hash

    def sort_key(self) -> str:
        return self.name.casefold()

    def escaped_name(self) -> str:
        return escaped(self.name)

    def linked_version(self) -> str:
        return f"[{code(self.version)}]({self.url})" if self.url else code(self.version)


@dataclass(frozen=True)
class PackContents:
    """What a pack holds at one point in time. The mods are by file name, such as sodium.pw.toml."""

    folder: str
    metadata: dict
    mods: dict[str, Mod]

    @property
    def title(self) -> str:
        return self.metadata.get("name", self.folder).removeprefix("428 ")

    def escaped_title(self) -> str:
        return escaped(self.title)


def escaped(text: str) -> str:
    """Make Markdown show a text as written, on one line."""
    return MARKDOWN.sub(r"\\\g<0>", " ".join(text.split()))


def code(text: str) -> str:
    """Make Markdown show a text as code, on one line. Backticks in it need a longer fence."""
    text = " ".join(text.split())
    if "`" not in text:
        return f"`{text}`"
    fence = "`" * (max(map(len, re.findall("`+", text))) + 1)
    return f"{fence} {text} {fence}"


def version_url(update: dict, download: str) -> str | None:
    """The page of the build that a mod file installs, which has its changelog.

    None if the update data names another build than the download URL does.
    """
    if source := update.get("modrinth"):
        project, version = source["mod-id"], source["version"]
        build = f"https://cdn.modrinth.com/data/{project}/versions/{version}"
        page = f"https://modrinth.com/mod/{quote(project, safe='')}/version/{quote(version, safe='')}"
    elif source := update.get("github"):
        slug, tag = source["slug"], source["tag"]
        build = f"https://github.com/{slug}/releases/download/{tag}"
        page = f"https://github.com/{quote(slug)}/releases/tag/{quote(tag, safe='')}"
    else:
        return None
    return page if unquote(download.rpartition("/")[0]) == build else None


@dataclass(frozen=True, eq=False)
class ModChange:
    """A mod added to, updated in or removed from a pack. Added has no old mod, removed no new one.

    Two changes are equal if readers would see the same change, so that packs can share its line.
    """

    file: str
    old: Mod | None
    new: Mod | None

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ModChange) and self._shown() == other._shown()

    def __hash__(self) -> int:
        return hash(self._shown())

    def _shown(self) -> tuple[str | None, ...]:
        if self.new is None:
            return (self.file, self.old.name, None, None, None)
        old_version = self.old and self.old.version
        return (self.file, self.new.name, old_version, self.new.version, self.new.url)

    @property
    def kind(self) -> str:
        if self.old is None:
            return "Added"
        return "Removed" if self.new is None else "Updated"

    def sort_key(self) -> str:
        return (self.new or self.old).sort_key()

    def line(self, packs: list[PackContents]) -> str:
        if self.new is None:
            change = self.old.escaped_name()
        elif self.old is None:
            change = f"{self.new.escaped_name()} {self.new.linked_version()}"
        elif self.old.version == self.new.version:
            change = f"{self.new.escaped_name()} {self.new.linked_version()}, JAR rebuilt"
        else:
            versions = f"{code(self.old.version)} → {self.new.linked_version()}"
            change = f"{self.new.escaped_name()} {versions}"
        return f"- {change} ({', '.join(pack.escaped_title() for pack in packs)})"


def compare(
    before: dict[str, PackContents], current: dict[str, PackContents]
) -> dict[ModChange, list[PackContents]]:
    """The mod changes in the packs that exist on both sides, each with the packs it applies to."""
    changes: dict[ModChange, list[PackContents]] = {}
    for folder in sorted(before.keys() & current.keys()):
        old_mods, new_mods = before[folder].mods, current[folder].mods
        for file in [*new_mods, *(file for file in old_mods if file not in new_mods)]:
            old, new = old_mods.get(file), new_mods.get(file)
            if old is None or new is None or new.replaces(old):
                changes.setdefault(ModChange(file, old, new), []).append(current[folder])
    return changes


def new_pack(pack: PackContents) -> str:
    """The section that announces a new pack with all its mods."""
    heading = f"## New pack: {pack.escaped_title()}"
    mods = sorted(pack.mods.values(), key=Mod.sort_key)
    lines = [f"- {mod.escaped_name()} {mod.linked_version()}" for mod in mods]
    return "\n\n".join([heading, "\n".join(lines)] if lines else [heading])


def grouped(changes: dict[ModChange, list[PackContents]]) -> list[str]:
    """The Added, Updated and Removed groups, without the empty ones."""
    groups = []
    for kind in ("Added", "Updated", "Removed"):
        shown = [change for change in changes if change.kind == kind]
        if shown:
            shown.sort(key=ModChange.sort_key)
            lines = [change.line(changes[change]) for change in shown]
            groups += [f"**{kind}**", "\n".join(lines)]
    return groups


def first_mods(current: dict[str, PackContents]) -> list[str]:
    """The part of the first release's notes that lists every mod as added."""
    empty = {folder: replace(pack, mods={}) for folder, pack in current.items()}
    return grouped(compare(empty, current))


def mod_changes(
    before: dict[str, PackContents], current: dict[str, PackContents], previous: str
) -> str:
    """The part of the release notes that lists new and removed packs and the mod changes."""
    new_packs = [new_pack(current[folder]) for folder in sorted(current.keys() - before.keys())]
    removed_packs = [
        f"Removed pack: {before[folder].escaped_title()}"
        for folder in sorted(before.keys() - current.keys())
    ]
    groups = grouped(compare(before, current))
    if removed_packs or groups:
        heading = f"## Mod changes since {previous}"
        return "\n\n".join([*new_packs, heading, *removed_packs, *groups])
    return "\n\n".join(new_packs) or f"No mods have changed since {previous}."
