"""Finds, downloads and runs the pinned tools that the build and the check use."""

import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from packs import ROOT, PackError

CACHE_DIR = ROOT / ".cache"
RELEASES = "https://github.com/packwiz"

INSTALL_TIMEOUT_SECONDS = 600


@dataclass(frozen=True)
class Tool:
    url: str
    sha256: str


# Keep these the same as in server/start.sh.
INSTALLER = Tool(
    f"{RELEASES}/packwiz-installer/releases/download/v0.5.14/packwiz-installer.jar",
    "c9f646908d340d84773948a9a7d98bc1dae250d35e1016dc6e2b8459760b5598",
)
BOOTSTRAP = Tool(
    f"{RELEASES}/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar",
    "a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c",
)
FABRIC_INSTALLER = Tool(
    "https://maven.fabricmc.net/net/fabricmc/fabric-installer/1.1.2/fabric-installer-1.1.2.jar",
    "61e035bf7bf70153e127440ce34de47c9036f0a2d0c65d1529454bd35ceefe4f",
)


def packwiz() -> str:
    """The packwiz command, from PACKWIZ or PATH."""
    command = shutil.which(os.environ.get("PACKWIZ") or "packwiz")
    if not command:
        raise PackError("packwiz not found. The README explains how to install it.")
    return command


def java() -> str:
    command = shutil.which("java")
    if not command:
        raise PackError("java not found. Install Java 8 or later.")
    return command


def download(tool: Tool) -> Path:
    """A downloaded tool, such as INSTALLER, with its SHA-256 verified on every use."""
    path = CACHE_DIR / tool.sha256[:12] / tool.url.rsplit("/", 1)[1]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # Tests that run at the same time share the cache, so a download gets its name once complete.
        partial = path.with_name(f"{path.name}.{os.getpid()}")
        # curl, because some Python builds have no HTTPS support.
        result = subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "-o", str(partial), tool.url],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            partial.unlink(missing_ok=True)
            raise PackError(f"Cannot download {tool.url}: {result.stderr.strip()}")
        partial.replace(path)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != tool.sha256:
        path.unlink()
        raise PackError(f"Wrong SHA-256 for {tool.url}: expected {tool.sha256}, got {actual}")
    return path


def run_installer(command: list[str], folder: Path, name: str) -> str | None:
    """Run a command that installs a pack into a folder. Returns the reason if it fails."""
    try:
        result = subprocess.run(
            command,
            cwd=folder,
            # Members see a window. Without this, so would whoever runs the check.
            env={**os.environ, "JAVA_TOOL_OPTIONS": "-Djava.awt.headless=true"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=INSTALL_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"{name} took longer than {INSTALL_TIMEOUT_SECONDS} seconds"
    if result.returncode != 0:
        return f"{name} failed with exit code {result.returncode}:\n{result.stdout}"
    return None
