"""Runs the unit tests in tests/, which cover the scripts and server/start.sh."""

import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

from packs import ROOT
from site_under_test import Site

TESTS = ROOT / "tests"


def run(site: Site) -> list[str]:
    loader = unittest.TestLoader()
    names = list(test_names(loader.discover(str(TESTS))))
    if loader.errors:
        return [f"the unit tests could not be loaded:\n{error}" for error in loader.errors]
    # Each test gets its own process, because most of their time is spent on waiting.
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        problems = [problem for problem in pool.map(run_test, names) if problem]
    if not problems:
        print(f"{len(names)} unit tests: ok", flush=True)
    return problems


def test_names(suite: unittest.TestSuite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from test_names(test)
        else:
            yield test.id()


def run_test(name: str) -> str | None:
    result = subprocess.run(
        [sys.executable, "-m", "unittest", name],
        cwd=TESTS,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return f"the unit test {name} failed:\n{result.stdout}" if result.returncode else None
