"""Finds or downloads the pinned tools that the build and the check run."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from packs import ROOT, PackError

CACHE_DIR = ROOT / ".cache"
RELEASES = "https://github.com/packwiz"

INSTALLER = (
    f"{RELEASES}/packwiz-installer/releases/download/v0.5.14/packwiz-installer.jar",
    "c9f646908d340d84773948a9a7d98bc1dae250d35e1016dc6e2b8459760b5598",
)
BOOTSTRAP = (
    f"{RELEASES}/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar",
    "a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c",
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


def download(tool: tuple[str, str]) -> Path:
    """A downloaded tool, such as INSTALLER, with its SHA-256 verified on every use."""
    url, sha256 = tool
    path = CACHE_DIR / sha256[:12] / url.rsplit("/", 1)[1]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        # curl, because some Python builds have no HTTPS support.
        result = subprocess.run(
            ["curl", "-fsSL", "--retry", "3", "-o", str(path), url], capture_output=True, text=True
        )
        if result.returncode != 0:
            path.unlink(missing_ok=True)
            raise PackError(f"Cannot download {url}: {result.stderr.strip()}")
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != sha256:
        path.unlink()
        raise PackError(f"Wrong SHA-256 for {url}: expected {sha256}, got {actual}")
    return path
