from dataclasses import dataclass
from pathlib import Path

from packs import Pack


@dataclass(frozen=True)
class Site:
    """A built site, served over HTTP while the checks run."""

    packs: list[Pack]
    folder: Path
    url: str

    def pack_url(self, pack: Pack) -> str:
        return f"{self.url}/{pack.name}/pack.toml"
