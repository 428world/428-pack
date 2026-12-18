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
    hash: str
    url: str | None

    @classmethod
    def from_toml(cls, contents: dict, path: str) -> "Mod":
        """Read a mod file that packwiz wrote. The path is only for the error message."""
        try:
            mod = cls(
                name=contents["name"],
                version=contents["filename"].removesuffix(".jar"),
                hash=contents["download"]["hash"],
                url=version_url(contents.get("update", {})),
            )
        except KeyError as error:
            raise PackError(f"Cannot read {path}: it has no {error}") from error
        except (AttributeError, TypeError) as error:
            raise PackError(f"Cannot read {path}: {error}") from error
        if not isinstance(mod.name, str) or not isinstance(mod.hash, str):
            raise PackError(f"Cannot read {path}: its name and hash must be text")
        return mod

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
        self.changes: dict[tuple[str, str], tuple[str, list[str]]] = {}

    def add(self, pack: PackContents, file: str, mod: Mod, versions: str = "") -> None:
        _, packs = self.changes.setdefault((file, versions), (mod.name, []))
        packs.append(pack.title)

    def lines(self) -> list[str]:
        lines = []
        for (_, versions), (name, packs) in sorted(
            self.changes.items(), key=lambda change: change[1][0].casefold()
        ):
            escaped = MARKDOWN.sub(r"\\\g<0>", name)
            lines.append(f"- {escaped}{versions} ({', '.join(packs)})")
        return lines


def mod_changes(
    before: dict[str, PackContents], current: dict[str, PackContents], previous: str
) -> str:
    """The part of the release notes that lists the mod changes since the previous release."""
    groups = {"Added": Group(), "Updated": Group(), "Removed": Group()}
    for folder in sorted(before.keys() | current.keys()):
        pack = current.get(folder) or before[folder]
        old_mods = before[folder].mods if folder in before else {}
        new_mods = current[folder].mods if folder in current else {}
        for file, mod in new_mods.items():
            old = old_mods.get(file)
            if old is None:
                groups["Added"].add(pack, file, mod, f" {mod.linked_version()}")
            elif mod.hash != old.hash:
                if mod.version == old.version:
                    versions = f" {mod.linked_version()}, JAR rebuilt"
                else:
                    versions = f" `{old.version}` → {mod.linked_version()}"
                groups["Updated"].add(pack, file, mod, versions)
        for file, mod in old_mods.items():
            if file not in new_mods:
                groups["Removed"].add(pack, file, mod)
    sections = []
    for title, group in groups.items():
        if lines := group.lines():
            sections += [f"**{title}**", "\n".join(lines)]
    if not sections:
        return f"No mods have changed since {previous}."
    return "\n\n".join([f"## Mod changes since {previous}", *sections])
