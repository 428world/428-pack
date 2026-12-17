#!/usr/bin/env python3
"""Builds the site, then runs every check in scripts/checks/, which includes the unit tests.

Usage: python3 scripts/check.py [--site <folder>]

With --site, the site is built in that folder and kept, so that a release can
publish the same files that the packs were installed from.

A check is a module with a function `run(site: Site) -> list[str]` that returns
the problems it found. Modules are discovered, so adding a file adds a check.
"""

import argparse
import functools
import importlib
import pkgutil
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import checks
from build_site import build_site
from packs import PackError
from site_under_test import Site


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the site and check every pack.")
    parser.add_argument("--site", type=Path, help="build in this empty or missing folder and keep it")
    kept_folder = parser.parse_args().site
    problems = []
    try:
        with tempfile.TemporaryDirectory() as temporary:
            folder = kept_folder or Path(temporary) / "site"
            packs = build_site(folder)
            handler = functools.partial(QuietHandler, directory=folder)
            with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                site = Site(packs, folder, f"http://127.0.0.1:{server.server_port}")
                for module in sorted(m.name for m in pkgutil.iter_modules(checks.__path__)):
                    print(f"== {module}", flush=True)
                    problems += importlib.import_module(f"checks.{module}").run(site)
                server.shutdown()
    except PackError as error:
        problems.append(str(error))
    for problem in problems:
        print(f"FAIL: {problem}", file=sys.stderr)
    if not problems:
        print("All checks passed")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
