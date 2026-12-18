"""Lists the mod changes between two versions of the packs, as Markdown for the release notes."""

import re
from dataclasses import dataclass
from urllib.parse import quote

from packs import PackError

MARKDOWN = re.compile(r"[\\`*_~\[\]<>&]")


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
                url=version_url(contents.get("update", {})),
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

    def escaped_name(self) -> str:
        return escaped(self.name)

    def linked_version(self) -> str:
        return f"[`{self.version}`]({self.url})" if self.url else f"`{self.version}`"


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
    """Make Markdown show a text as written."""
    return MARKDOWN.sub(r"\\\g<0>", text)


def version_url(update: dict) -> str | None:
    """The page of the build that a mod file installs, which has its changelog."""
    if source := update.get("modrinth"):
        return f"https://modrinth.com/mod/{source['mod-id']}/version/{source['version']}"
    if source := update.get("github"):
        tag = quote(source["tag"], safe="")
        return f"https://github.com/{source['slug']}/releases/tag/{tag}"
    return None


class Group:
    """Mod changes of one kind. A change that several packs share is one line."""

    def __init__(self) -> None:
        self.changes: dict[tuple[str, str], tuple[Mod, list[str]]] = {}

    def add(self, pack: PackContents, file: str, mod: Mod, versions: str = "") -> None:
        _, packs = self.changes.setdefault((file, versions), (mod, []))
        packs.append(pack.escaped_title())

    def lines(self) -> list[str]:
        return [
            f"- {mod.escaped_name()}{versions} ({', '.join(packs)})"
            for (_, versions), (mod, packs) in sorted(
                self.changes.items(), key=lambda change: change[1][0].name.casefold()
            )
        ]


def new_pack(pack: PackContents) -> str:
    """The section that announces a new pack with all its mods."""
    mods = sorted(pack.mods.values(), key=lambda mod: mod.name.casefold())
    lines = [f"- {mod.escaped_name()} {mod.linked_version()}" for mod in mods]
    return "\n\n".join([f"## New pack: {pack.escaped_title()}", *(["\n".join(lines)] if lines else [])])


def mod_changes(
    before: dict[str, PackContents], current: dict[str, PackContents], previous: str
) -> str:
    """The part of the release notes that lists new and removed packs and the mod changes."""
    new_packs = [new_pack(current[folder]) for folder in sorted(current.keys() - before.keys())]
    removed_packs = [
        f"Removed pack: {before[folder].escaped_title()}" for folder in sorted(before.keys() - current.keys())
    ]
    groups = {"Added": Group(), "Updated": Group(), "Removed": Group()}
    for folder in sorted(before.keys() & current.keys()):
        pack = current[folder]
        old_mods = before[folder].mods
        new_mods = pack.mods
        for file, mod in new_mods.items():
            old = old_mods.get(file)
            if old is None:
                groups["Added"].add(pack, file, mod, f" {mod.linked_version()}")
            elif mod.replaces(old):
                if mod.version == old.version:
                    versions = f" {mod.linked_version()}, JAR rebuilt"
                else:
                    versions = f" `{old.version}` → {mod.linked_version()}"
                groups["Updated"].add(pack, file, mod, versions)
        for file, mod in old_mods.items():
            if file not in new_mods:
                groups["Removed"].add(pack, file, mod)
    sections = removed_packs
    for title, group in groups.items():
        if lines := group.lines():
            sections += [f"**{title}**", "\n".join(lines)]
    if sections:
        sections.insert(0, f"## Mod changes since {previous}")
    elif not new_packs:
        return f"No mods have changed since {previous}."
    return "\n\n".join([*new_packs, *sections])
