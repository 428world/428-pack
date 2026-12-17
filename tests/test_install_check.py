"""Runs the parts of scripts/checks/install.py that need no download."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from checks import install  # noqa: E402


class ModsNotAlwaysInstalledTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.served, self.installed = (Path(temporary.name) / name for name in ("site", "server"))
        for folder in (self.served, self.installed):
            (folder / "mods").mkdir(parents=True)

    def problems(self, option, installed):
        """The problems with one mod, served with this option and installed or not."""
        (self.served / "index.toml").write_text(
            '[[files]]\nfile = "mods/alpha.pw.toml"\nmetafile = true\n'
        )
        (self.served / "mods" / "alpha.pw.toml").write_text(
            f'name = "Alpha"\nfilename = "alpha.jar"\nside = "client"\n{option}'
        )
        if installed:
            (self.installed / "mods" / "alpha.jar").touch()
        return install.mods_not_always_installed(self.served, "server", self.installed)

    def test_an_optional_mod_is_a_problem_even_when_it_is_installed(self):
        for default in ("true", "false"):
            for installed in (False, True):
                with self.subTest(default=default, installed=installed):
                    (problem,) = self.problems(
                        f"[option]\noptional = true\ndefault = {default}\n", installed
                    )
                    self.assertIn("optional mod: Alpha (mods/alpha.pw.toml)", problem)

    def test_a_mod_that_everyone_gets_is_not_a_problem(self):
        self.assertEqual(self.problems("", installed=True), [])
        self.assertEqual(self.problems("[option]\noptional = false\n", installed=True), [])

    def test_a_mod_for_the_other_side_is_a_problem(self):
        (problem,) = self.problems("", installed=False)
        self.assertIn("its side is client", problem)


if __name__ == "__main__":
    unittest.main()
