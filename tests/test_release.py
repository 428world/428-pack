"""Runs scripts/release.py as the release workflow does, in a temporary repo."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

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

    def write_mod(self, pack, file, name, version, digest="1", update="", hash_format="sha512"):
        """Write a mod file as packwiz does. The digest stands for the contents of the JAR."""
        path = self.repo / "packs" / pack / "mods" / f"{file}.pw.toml"
        path.parent.mkdir(exist_ok=True)
        path.write_text(
            f'name = "{name}"\nfilename = "{version}.jar"\nside = "both"\n'
            f'[download]\nhash-format = "{hash_format}"\nhash = "{digest}"\n{update}',
            encoding="utf-8",
        )

    def modrinth(self, project, version, downloaded=None):
        """The download URL and update data of a mod file. They name the same build by default."""
        build = downloaded or version
        return (
            f'url = "https://cdn.modrinth.com/data/{project}/versions/{build}/mod.jar"\n'
            f'[update.modrinth]\nmod-id = "{project}"\nversion = "{version}"\n'
        )

    def github(self, slug, tag, downloaded=None):
        build = quote(downloaded or tag, safe="")
        return (
            f'url = "https://github.com/{slug}/releases/download/{build}/mod.jar"\n'
            f'[update.github]\nslug = "{slug}"\ntag = "{tag}"\nbranch = "main"\n'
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
            "\n> Modrinth app members: [change the versions in your instance]"
            "(https://github.com/428world/428-pack#modrinth-app) before the next launch.\n",
        )

    def test_tells_operators_how_to_approve_a_new_minecraft_version(self):
        self.write_pack("smp", minecraft="26.9")
        self.publish("v1.0.0+26.9")
        self.write_pack("smp", version="2.0.0", minecraft="26.10")
        result = self.release("v2.0.0+26.10", "--released", "v1.0.0+26.9")
        self.assert_notes(
            result,
            "**back up its world, `mods` and `packwiz.json`**",
            # Without the quotes, YAML would read 26.10 as 26.1.
            '\n> ```yaml\n>   ALLOW_MINECRAFT: "26.10"\n> ```\n',
        )
        self.assertNotIn("without approval", result.stdout)

    def test_tells_operators_that_servers_refuse_a_minecraft_version_they_cannot_install(self):
        self.write_pack("smp", minecraft="26.10")
        self.publish("v1.0.0+26.10")
        # The start script cannot read the second version.
        for minecraft in ("26.9", "26.11-rc1"):
            with self.subTest(minecraft=minecraft):
                self.write_pack("smp", version="2.0.0", minecraft=minecraft)
                result = self.release(f"v2.0.0+{minecraft}", "--released", "v1.0.0+26.10")
                self.assert_notes(
                    result,
                    f"Minecraft changed from 26.10 to {minecraft}",
                    "SMP and CMP **do not start with this release**",
                    "`ALLOW_MINECRAFT` cannot approve it",
                    "before the next restart",
                    '\n> ```yaml\n>   SKIP_PACK_UPDATE: "1"\n> ```\n',
                )
                self.assertNotIn('ALLOW_MINECRAFT: "', result.stdout)

    def test_flags_only_the_loader_when_only_the_loader_changed(self):
        self.write_pack("smp")
        self.publish("v1.0.0+26.4")
        self.write_pack("smp", version="1.0.1", fabric="0.21.0")
        result = self.release("v1.0.1+26.4", "--released", "v1.0.0+26.4")
        self.assert_notes(
            result,
            "Fabric loader changed from 0.20.1 to 0.21.0",
            "\n> Server operators: SMP and CMP install this loader version by themselves at their "
            "next start, without approval.\n",
        )
        self.assertNotIn("Minecraft changed", result.stdout)
        self.assertNotIn("ALLOW_MINECRAFT", result.stdout)

    def test_says_when_neither_version_changed(self):
        self.write_pack("smp")
        self.publish("v1.0.0+26.4")
        self.write_pack("smp", version="1.1.0")
        self.write_pack("cmp", version="1.1.0")
        result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
        self.assert_notes(result, "have not changed since v1.0.0+26.4")
        self.assertNotIn("[!IMPORTANT]", result.stdout)
        self.assertNotIn("Server operators", result.stdout)
        self.assertNotIn("ALLOW_MINECRAFT", result.stdout)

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

    def test_lists_an_updated_mod_once_with_the_packs_it_applies_to(self):
        for pack in ("Client", "SMP"):
            self.write_pack(pack)
            self.write_mod(pack, "sodium", "Sodium", "sodium-0.9.3+mc26.4", digest="1")
        self.publish("v1.0.0+26.4")
        for pack in ("Client", "SMP"):
            self.write_pack(pack, version="1.0.1")
            update = self.modrinth("AANobbMI", "Q5eO2uNw")
            self.write_mod(pack, "sodium", "Sodium", "sodium-0.9.4+mc26.4", "2", update)
        result = self.release("v1.0.1+26.4", "--released", "v1.0.0+26.4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            """\
Minecraft 26.4, Fabric loader 0.20.1. These versions have not changed since v1.0.0+26.4.

## Mod changes since v1.0.0+26.4

**Updated**

- Sodium `sodium-0.9.3+mc26.4` → [`sodium-0.9.4+mc26.4`](https://modrinth.com/mod/AANobbMI/version/Q5eO2uNw) (Client, SMP)
""",
        )

    def assert_mod_changes(self, notes, expected):
        """Check the whole list of mod changes, which ends the notes."""
        self.assertEqual(notes.returncode, 0, notes.stderr)
        _, heading, changes = notes.stdout.partition("## Mod changes since v1.0.0+26.4\n\n")
        self.assertTrue(heading, notes.stdout)
        self.assertEqual(changes, expected)

    def test_groups_added_updated_and_removed_mods_and_sorts_them_by_name(self):
        self.write_pack("CMP")
        self.write_pack("SMP")
        for pack in ("CMP", "SMP"):
            self.write_mod(pack, "zoomify", "Zoomify", "zoomify-2.0")
        self.write_mod("CMP", "b", "beta", "beta-1")
        self.write_mod("CMP", "a", "Gamma", "gamma-1")
        self.write_mod("CMP", "kept", "Kept", "kept-1")
        self.write_mod("CMP", "lithium", "Lithium", "lithium-1")
        self.publish("v1.0.0+26.4")
        shutil.rmtree(self.repo / "packs" / "CMP" / "mods")
        shutil.rmtree(self.repo / "packs" / "SMP" / "mods")
        self.write_pack("CMP", version="1.1.0")
        self.write_pack("SMP", version="1.1.0")
        self.write_mod("CMP", "kept", "Kept", "kept-1")
        self.write_mod("CMP", "b", "beta", "beta-2", "2")
        self.write_mod("CMP", "a", "Gamma", "gamma-2", "2")
        for pack in ("CMP", "SMP"):
            self.write_mod(pack, "alpha", "Alpha", "alpha-2")
            # Updated in one pack and added to the other.
            self.write_mod(pack, "lithium", "Lithium", "lithium-2", "2")
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            """\
**Added**

- Alpha `alpha-2` (CMP, SMP)
- Lithium `lithium-2` (SMP)

**Updated**

- beta `beta-1` → `beta-2` (CMP)
- Gamma `gamma-1` → `gamma-2` (CMP)
- Lithium `lithium-1` → `lithium-2` (CMP)

**Removed**

- Zoomify (CMP, SMP)
""",
        )

    def test_splits_updates_by_old_version_but_lists_a_removed_mod_once(self):
        for number, pack in enumerate(("CMP", "SMP"), start=1):
            self.write_pack(pack)
            self.write_mod(pack, "lithium", "Lithium", f"lithium-{number}", str(number))
            self.write_mod(pack, "zoomify", "Zoomify", f"zoomify-{number}", str(number))
        self.publish("v1.0.0+26.4")
        for pack in ("CMP", "SMP"):
            self.write_pack(pack, version="1.1.0")
            self.write_mod(pack, "lithium", "Lithium", "lithium-3", "3")
            (self.repo / "packs" / pack / "mods/zoomify.pw.toml").unlink()
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            """\
**Updated**

- Lithium `lithium-1` → `lithium-3` (CMP)
- Lithium `lithium-2` → `lithium-3` (SMP)

**Removed**

- Zoomify (CMP, SMP)
""",
        )

    def test_links_to_the_github_release_even_if_its_tag_contains_a_plus(self):
        self.write_pack("SMP")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.1.0")
        update = self.github("428world/428-carpet", "v1.1.1+26.4")
        self.write_mod("SMP", "428-carpet", "428-carpet", "carpet428-1.1.1+26.4", update=update)
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            """\
**Added**

- 428-carpet [`carpet428-1.1.1+26.4`](https://github.com/428world/428-carpet/releases/tag/v1.1.1%2B26.4) (SMP)
""",
        )

    def test_does_not_link_to_another_build_than_the_one_the_pack_downloads(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "a", "A", "a-2", update=self.modrinth("AANobbMI", "old", "new"))
        self.write_mod("SMP", "b", "B", "b-2", update=self.github("428world/b", "v1", "v2"))
        self.write_mod("SMP", "c", "C", "c-2", update=self.github("428world/c", "v1", "v1/beta"))
        self.assert_notes(
            self.release("v1.0.0+26.4"), "- A `a-2` (SMP)\n- B `b-2` (SMP)\n- C `c-2` (SMP)\n"
        )

    def test_uses_the_display_name_of_each_pack(self):
        for pack, name in (("CMP", "Lithium"), ("Client", "Lithium"), ("SMP", "Lithium Server")):
            self.write_pack(pack)
            self.write_mod(pack, "lithium", name, "lithium-1")
            self.write_mod(pack, "krypton", name.replace("Lithium", "Krypton"), "krypton-1")
        self.publish("v1.0.0+26.4")
        for pack, name in (("CMP", "Lithium"), ("Client", "Lithium"), ("SMP", "Lithium Server")):
            self.write_pack(pack, version="1.1.0")
            self.write_mod(pack, "lithium", name, "lithium-2", "2")
            (self.repo / "packs" / pack / "mods" / "krypton.pw.toml").unlink()
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            """\
**Updated**

- Lithium `lithium-1` → `lithium-2` (CMP, Client)
- Lithium Server `lithium-1` → `lithium-2` (SMP)

**Removed**

- Krypton (CMP, Client)
- Krypton Server (SMP)
""",
        )

    def test_metadata_cannot_change_the_structure_of_the_notes(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "a", r"# A\n\n## Fake", r"a`1\n\n# b")
        self.write_mod("SMP", "b", "- B", "b-1", update=self.modrinth("x) y", "v(1"))
        self.write_mod("SMP", "c", "1. C", "c-1")
        result = self.release("v1.0.0+26.4")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.partition("**Added**\n\n")[2],
            r"""- \# A \#\# Fake `` a`1 # b `` (SMP)
- \- B [`b-1`](https://modrinth.com/mod/x%29%20y/version/v%281) (SMP)
- 1\. C `c-1` (SMP)
""",
        )

    def test_says_that_a_jar_was_rebuilt_if_its_filename_stayed_the_same(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4", "1", self.modrinth("TQTTVgYE", "old"))
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.0.1")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4", "2", self.modrinth("TQTTVgYE", "new"))
        self.assert_mod_changes(
            self.release("v1.0.1+26.4", "--released", "v1.0.0+26.4"),
            """\
**Updated**

- Carpet [`carpet-26.4`](https://modrinth.com/mod/TQTTVgYE/version/new), JAR rebuilt (SMP)
""",
        )

    def test_lists_a_mod_with_a_new_hash_format_only_if_its_filename_changed(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4", "1", hash_format="sha1")
        self.write_mod("SMP", "lithium", "Lithium", "lithium-1", "1", hash_format="sha1")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.0.1")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4", "2", hash_format="sha512")
        self.write_mod("SMP", "lithium", "Lithium", "lithium-2", "2", hash_format="sha512")
        self.assert_mod_changes(
            self.release("v1.0.1+26.4", "--released", "v1.0.0+26.4"),
            "**Updated**\n\n- Lithium `lithium-1` → `lithium-2` (SMP)\n",
        )

    def test_says_when_no_mods_changed_even_if_a_mod_file_was_edited(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.0.1")
        update = self.modrinth("TQTTVgYE", "new")
        self.write_mod("SMP", "carpet", "Fabric Carpet", "fabric-carpet-26.4", update=update)
        result = self.release("v1.0.1+26.4", "--released", "v1.0.0+26.4")
        self.assert_notes(result, "\n\nNo mods have changed since v1.0.0+26.4.\n")
        self.assertNotIn("Mod changes", result.stdout)
        self.assertNotIn("Carpet", result.stdout)

    def test_stops_when_a_current_mod_file_cannot_be_read(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4")
        file = self.repo / "packs/SMP/mods/carpet.pw.toml"
        for contents in (b"<<<<<<< HEAD", b"\xff", b'name = "Carpet"', b'name = "Carpet"\nfilename = 1'):
            with self.subTest(contents=contents):
                file.write_bytes(contents)
                self.assert_stops(self.release("v1.0.0+26.4"), "Cannot read", "carpet.pw.toml")

    def test_stops_when_a_mod_file_has_no_hash_format(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4")
        file = self.repo / "packs/SMP/mods/carpet.pw.toml"
        file.write_text(file.read_text().replace('hash-format = "sha512"\n', ""))
        self.assert_stops(
            self.release("v1.0.0+26.4"), "Cannot read", "carpet.pw.toml", "hash-format"
        )

    def test_ignores_incomplete_update_data_in_the_previous_release(self):
        incomplete = '[update.modrinth]\nmod-id = "AANobbMI"\n'
        self.write_pack("SMP")
        for file, name in (("a", "Kept"), ("b", "Changed"), ("c", "Gone")):
            self.write_mod("SMP", file, name, f"{file}-1", update=incomplete)
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.1.0")
        self.write_mod("SMP", "a", "Kept", "a-1")
        self.write_mod("SMP", "b", "Changed", "b-2", "2")
        (self.repo / "packs/SMP/mods/c.pw.toml").unlink()
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            """\
**Updated**

- Changed `b-1` → `b-2` (SMP)

**Removed**

- Gone (SMP)
""",
        )

    def test_stops_when_a_mod_file_of_the_previous_release_cannot_be_read(self):
        file = self.repo / "packs/SMP/mods/carpet.pw.toml"
        for number, contents in enumerate((b"<<<<<<< HEAD", b"\xff", b'name = "Carpet"')):
            with self.subTest(contents=contents):
                self.write_pack("SMP", version=f"1.{number}.0")
                self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4")
                file.write_bytes(contents)
                self.publish(f"v1.{number}.0+26.4")
                self.write_pack("SMP", version="2.0.0")
                self.write_mod("SMP", "carpet", "Carpet", "carpet-26.4")
                self.assert_stops(
                    self.release("v2.0.0+26.4", "--released", f"v1.{number}.0+26.4"),
                    "Cannot read",
                    f"v1.{number}.0+26.4",
                    "packs/SMP/mods/carpet.pw.toml",
                )

    def test_first_release_lists_all_its_mods_as_added(self):
        for pack in ("Client", "SMP"):
            self.write_pack(pack)
            self.write_mod(pack, "lithium", "Lithium", "lithium-1")
        self.write_mod("SMP", "carpet", "carpet", "carpet-26.4", update=self.modrinth("TQ", "v1"))
        result = self.release("v1.0.0+26.4")
        self.assertEqual(
            result.stdout,
            """\
Minecraft 26.4, Fabric loader 0.20.1.

This is the first release.

**Added**

- carpet [`carpet-26.4`](https://modrinth.com/mod/TQ/version/v1) (SMP)
- Lithium `lithium-1` (Client, SMP)
""",
            result.stderr,
        )

    def test_first_release_without_mods_has_no_list(self):
        self.write_pack("SMP")
        result = self.release("v1.0.0+26.4")
        self.assertEqual(
            result.stdout,
            "Minecraft 26.4, Fabric loader 0.20.1.\n\nThis is the first release.\n",
            result.stderr,
        )

    def test_warns_about_a_minecraft_change_before_the_mod_changes(self):
        self.write_pack("SMP")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="2.0.0", minecraft="26.5")
        self.write_mod("SMP", "carpet", "Carpet", "carpet-26.5")
        result = self.release("v2.0.0+26.5", "--released", "v1.0.0+26.4")
        self.assert_mod_changes(result, "**Added**\n\n- Carpet `carpet-26.5` (SMP)\n")
        self.assertLess(
            result.stdout.index("[!IMPORTANT]"), result.stdout.index("## Mod changes"), result.stdout
        )

    def test_shows_a_mod_name_as_written_even_if_it_looks_like_markdown(self):
        self.write_pack("SMP")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.1.0")
        self.write_mod("SMP", "etf", "[ETF] *Entity* <b>", "etf-1")
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            "**Added**\n\n- \\[ETF\\] \\*Entity\\* \\<b\\> `etf-1` (SMP)\n",
        )

    def test_shows_a_pack_name_as_written_even_if_it_looks_like_markdown(self):
        for pack in ("_SMP_", "[Old]"):
            self.write_pack(pack)
        self.publish("v1.0.0+26.4")
        shutil.rmtree(self.repo / "packs" / "[Old]")
        for pack in ("_SMP_", "<New>"):
            self.write_pack(pack, version="1.1.0")
        self.write_mod("_SMP_", "carpet", "Carpet", "carpet-26.4")
        result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
        self.assert_notes(result, "## New pack: \\<New\\>\n")
        self.assert_mod_changes(
            result,
            "Removed pack: \\[Old\\]\n\n**Added**\n\n- Carpet `carpet-26.4` (\\_SMP\\_)\n",
        )

    def test_announces_a_new_pack_with_all_its_mods_before_the_mod_changes(self):
        self.write_pack("SMP")
        self.write_mod("SMP", "lithium", "Lithium", "lithium-1")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.1.0")
        self.write_mod("SMP", "krypton", "Krypton", "krypton-0.3.3")
        self.write_pack("Creative", version="1.1.0")
        self.write_mod("Creative", "lithium", "Lithium", "lithium-1")
        self.write_mod("Creative", "krypton", "Krypton", "krypton-0.3.3")
        update = self.modrinth("N6n5dqoA", "hrU6J3Vc")
        self.write_mod("Creative", "z", "axiom", "Axiom-6.2.1", update=update)
        result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
        self.assertEqual(
            result.stdout,
            """\
Minecraft 26.4, Fabric loader 0.20.1. These versions have not changed since v1.0.0+26.4.

## New pack: Creative

- axiom [`Axiom-6.2.1`](https://modrinth.com/mod/N6n5dqoA/version/hrU6J3Vc)
- Krypton `krypton-0.3.3`
- Lithium `lithium-1`

## Mod changes since v1.0.0+26.4

**Added**

- Krypton `krypton-0.3.3` (SMP)
""",
            result.stderr,
        )

    def test_says_in_one_line_that_a_pack_was_removed(self):
        for pack in ("SMP", "Skyblock"):
            self.write_pack(pack)
            self.write_mod(pack, "carpet", "Carpet", "carpet-26.4")
            self.write_mod(pack, "zoomify", "Zoomify", "zoomify-2.0")
        self.publish("v1.0.0+26.4")
        shutil.rmtree(self.repo / "packs" / "Skyblock")
        self.write_pack("SMP", version="1.1.0")
        (self.repo / "packs/SMP/mods/zoomify.pw.toml").unlink()
        self.assert_mod_changes(
            self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4"),
            "Removed pack: Skyblock\n\n**Removed**\n\n- Zoomify (SMP)\n",
        )

    def test_does_not_say_that_no_mods_changed_if_a_pack_was_added_or_removed(self):
        self.write_pack("SMP")
        self.write_pack("Skyblock")
        self.write_mod("Skyblock", "carpet", "Carpet", "carpet-26.4")
        self.publish("v1.0.0+26.4")
        self.write_pack("SMP", version="1.1.0")
        unchanged = "These versions have not changed since v1.0.0+26.4.\n\n"
        new = "## New pack: Creative\n\n- Axiom `axiom-6.2.1`\n"
        removed = "## Mod changes since v1.0.0+26.4\n\nRemoved pack: Skyblock\n"

        shutil.rmtree(self.repo / "packs" / "Skyblock")
        with self.subTest("removed"):
            result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
            self.assertEqual(result.stdout.partition(unchanged)[2], removed, result.stderr)

        self.write_pack("Creative", version="1.1.0")
        self.write_mod("Creative", "axiom", "Axiom", "axiom-6.2.1")
        with self.subTest("added and removed"):
            result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
            self.assertEqual(
                result.stdout.partition(unchanged)[2], f"{new}\n{removed}", result.stderr
            )

        self.write_pack("Skyblock", version="1.1.0")
        self.write_mod("Skyblock", "carpet", "Carpet", "carpet-26.4")
        with self.subTest("added"):
            result = self.release("v1.1.0+26.4", "--released", "v1.0.0+26.4")
            self.assertEqual(result.stdout.partition(unchanged)[2], new, result.stderr)


if __name__ == "__main__":
    unittest.main()
