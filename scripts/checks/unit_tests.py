"""Runs the unit tests in tests/, which cover the scripts and server/start.sh."""

import subprocess
import sys

from packs import ROOT
from site_under_test import Site


def run(site: Site) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "tests"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode != 0:
        return [f"the unit tests failed:\n{result.stdout}"]
    print("unit tests: ok", flush=True)
    return []
