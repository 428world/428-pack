"""Runs scripts/release.py as the release workflow does, in a temporary repo."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        shutil.copytree(
            SCRIPTS, self.repo / "scripts", ignore=shutil.ignore_patterns("__pycache__")
        )
        self.git("init", "--quiet")

    def git(self, *arguments):
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
        unsigned = ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
        subprocess.run(["git", *identity, *unsigned, *arguments], cwd=self.repo, check=True)

    def write_pack(self, name, version="1.0.0", minecraft="26.4", fabric="0.20.1"):
        folder = self.repo / "packs" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "pack.toml").write_text(
            f'name = "428 {name}"\nversion = "{version}"\n'
            f'[versions]\nfabric = "{fabric}"\nminecraft = "{minecraft}"\n'
        )

    def publish(self, tag):
        self.git("add", "packs")
        self.git("commit", "--quiet", "-m", tag)
        self.git("tag", tag)

    def release(self, *arguments):
        return subprocess.run(
            [sys.executable, "scripts/release.py", *arguments],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )

    def assert_stops(self, result, *messages):
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Traceback", result.stderr)
        for message in messages:
            self.assertIn(message, result.stderr)

    def assert_notes(self, result, *texts):
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in texts:
            self.assertIn(text, result.stdout)

    def test_first_release_has_notes_without_a_previous_release(self):
        self.write_pack("smp")
        result = self.release("v1.0.0+26.4")
        self.assert_notes(result, "Minecraft 26.4", "Fabric loader 0.20.1", "first release")
        self.assertNotIn("changed", result.stdout)

    def test_stops_and_names_every_pack_that_disagrees_with_the_tag(self):
        self.write_pack("client")
        self.write_pack("smp", version="0.9.0")
        self.write_pack("cmp", minecraft="26.3")
        result = self.release("v1.0.0+26.4")
        self.assert_stops(
            result,
            "packs/smp/pack.toml has version 0.9.0, but the tag says 1.0.0",
            "packs/cmp/pack.toml has Minecraft 26.3, but the tag says 26.4",
        )
        self.assertNotIn("client", result.stderr)

    def test_stops_on_a_tag_that_is_not_a_version_tag(self):
        self.write_pack("smp")
        for tag in ("v1.0.0", "1.0.0+26.4", "v1.0+26.4", "v1.0.0+", "v1.0.0+$(id)", "v1.0.0+26.4\n"):
            with self.subTest(tag=tag):
                self.assert_stops(self.release(tag), "v1.0.0+26.4")

    def test_flags_a_changed_minecraft_and_loader_version(self):
        self.write_pack("smp")
        self.publish("v1.0.0+26.4")
        self.write_pack("smp", version="2.0.0", minecraft="26.5", fabric="0.21.0")
        result = self.release("v2.0.0+26.5", "--released", "v1.0.0+26.4")
        self.assert_notes(
            result,
            "[!IMPORTANT]",
            "Minecraft changed from 26.4 to 26.5",
            "Fabric loader changed from 0.20.1 to 0.21.0",
        )

    def test_flags_only_the_loader_when_only_the_loader_changed(self):
        self.write_pack("smp")
        self.publish("v1.0.0+26.4")
        self.write_pack("smp", version="1.0.1", fabric="0.21.0")
        result = self.release("v1.0.1+26.4", "--released", "v1.0.0+26.4")
        self.assert_notes(result, "Fabric loader changed from 0.20.1 to 0.21.0")
        self.assertNotIn("Minecraft changed", result.stdout)

    def test_says_when_neither_version_changed(self):
        self.write_pack("smp")
        self.publish("v1.0.0+26.4")
        self.write_pack("smp", version="1.1.0")
        self.write_pack("cmp", version="1.1.0")
        result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
        self.assert_notes(result, "have not changed since v1.0.0+26.4")
        self.assertNotIn("[!IMPORTANT]", result.stdout)

    def test_compares_with_the_highest_release_and_ignores_unreleased_tags(self):
        for version, minecraft in (("1.9.0", "26.3"), ("1.10.0", "26.4"), ("1.11.0", "26.5")):
            self.write_pack("smp", version=version, minecraft=minecraft)
            self.publish(f"v{version}+{minecraft}")
        self.write_pack("smp", version="1.12.0", minecraft="26.5")
        # The tag v1.11.0+26.5 exists, but its release never finished.
        result = self.release(
            "v1.12.0+26.5", "--released", "v1.10.0+26.4", "v1.9.0+26.3", "something-else"
        )
        self.assert_notes(result, "Minecraft changed from 26.4 to 26.5", "v1.10.0+26.4")

    def test_stops_when_the_tag_is_not_newer_than_every_release(self):
        self.write_pack("smp")
        self.publish("v1.0.0+26.4")
        self.write_pack("smp", version="1.1.0")
        self.publish("v1.1.0+26.4")
        self.write_pack("smp")
        self.assert_stops(
            self.release("v1.0.0+26.4", "--released", "v1.1.0+26.4", "v1.0.0+26.4"),
            "v1.0.0+26.4 is not newer than v1.1.0+26.4",
        )
        self.write_pack("smp", version="1.1.0", minecraft="26.5")
        self.assert_stops(
            self.release("v1.1.0+26.5", "--released", "v1.1.0+26.4"),
            "v1.1.0+26.5 is not newer than v1.1.0+26.4",
        )

    def test_stops_when_a_previous_release_has_no_tag_in_the_repo(self):
        self.write_pack("smp", version="1.1.0")
        self.assert_stops(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"), "v1.0.0+26.4", "git fetch"
        )

    def test_stops_when_packs_have_different_loader_versions(self):
        self.write_pack("smp")
        self.write_pack("cmp", fabric="0.21.0")
        self.assert_stops(
            self.release("v1.0.0+26.4"),
            "fabric version differs between packs: cmp has 0.21.0, smp has 0.20.1",
        )


if __name__ == "__main__":
    unittest.main()
