"""Runs server/start.sh with the real packwiz-installer, against a small pack served locally.

Only the Fabric installer and the Minecraft server are replaced, by tests/fabric_stand_in.py.
curl only reaches the local pack, so the script must accept the tools that the check has pinned.
"""

import functools
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import tools  # noqa: E402
from tests import fabric_stand_in  # noqa: E402

SETTINGS = ("PACK_URL", "JAVA_OPTIONS", "SERVER_JAR", "SKIP_PACK_UPDATE")
OLD_SERVER_FILES = ("server.jar", "fabric-server-launch.jar")
JAVA = """#!/bin/sh
case " $* " in
*"/fabric-installer-"* | *"fabric-server-launch.jar "*)
    exec "{python}" -I "{stand_in}" "$@" ;;
esac
exec "{java}" "$@"
"""
# Kills the script and everything it started before the command whose number is in kill-at.
KILL = """#!/bin/sh
echo step >>"{bin}/steps"
[ "$(wc -l <"{bin}/steps")" -ne "$(cat "{bin}/kill-at")" ] || kill -KILL 0
exec "{command}" "$@"
"""
CURL = """#!/bin/sh
case "$*" in
*" http://127.0.0.1:"*) exec "{curl}" "$@" ;;
esac
echo "curl: no network in tests" >&2
exit 6
"""


class RecordingHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requested.append(self.path)
        super().do_GET()
        if self.path == "/pack.toml" and self.server.after_pack:
            self.wfile.flush()
            after_pack, self.server.after_pack = self.server.after_pack, None
            after_pack()


class ServerStartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Different pins would make every test here fail with an unrelated message.
        script = (ROOT / "server" / "start.sh").read_text()
        for tool in (tools.INSTALLER, tools.BOOTSTRAP, tools.FABRIC_INSTALLER):
            for pin in (tool.url.removeprefix("https://github.com/packwiz"), tool.sha256):
                if pin not in script:
                    raise AssertionError(
                        f"scripts/tools.py pins {pin}, but server/start.sh does not. "
                        "Change the pins in both files."
                    )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        self.site, self.server, self.bin = (folder / name for name in ("site", "server", "bin"))
        for path in (self.site, self.server, self.bin):
            path.mkdir()
        self.downloads, self.offline = folder / "downloads", folder / "offline"
        self.write_command(
            "java",
            JAVA.format(
                java=shutil.which("java"), python=sys.executable, stand_in=fabric_stand_in.__file__
            ),
        )
        self.write_command("curl", CURL.format(curl=shutil.which("curl")))
        for tool in (tools.INSTALLER, tools.BOOTSTRAP, tools.FABRIC_INSTALLER):
            jar = tools.download(tool)
            (self.server / ".packwiz").mkdir(exist_ok=True)
            shutil.copy(jar, self.server / ".packwiz" / jar.name)

        handler = functools.partial(RecordingHandler, directory=self.site)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.http.requested = []
        self.http.after_pack = None
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    def write_command(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)

    def release(self, minecraft="26.4", loader="0.20.1", **mods):
        """Serve a pack with these versions and mods, given as name=contents."""
        shutil.rmtree(self.site)
        (self.site / "mods").mkdir(parents=True)
        index = 'hash-format = "sha256"\n'
        for name, contents in mods.items():
            filename = f"{name}-{contents}.jar"
            (self.site / filename).write_text(contents)
            metafile = (
                f'name = "{name}"\nfilename = "{filename}"\nside = "both"\n[download]\n'
                f'url = "{self.url}/{filename}"\nhash-format = "sha256"\nhash = "{sha256(contents)}"\n'
            )
            (self.site / "mods" / f"{name}.pw.toml").write_text(metafile)
            index += (
                f'[[files]]\nfile = "mods/{name}.pw.toml"\nhash = "{sha256(metafile)}"\n'
                "metafile = true\n"
            )
        (self.site / "index.toml").write_text(index)
        (self.site / "pack.toml").write_text(
            'name = "Test"\nversion = "1.0.0"\npack-format = "packwiz:1.1.0"\n'
            f'[index]\nfile = "index.toml"\nhash-format = "sha256"\nhash = "{sha256(index)}"\n'
            f'[versions]\nfabric = "{loader}"\nminecraft = "{minecraft}"\n'
        )

    def start(self, console="stop\n", **settings):
        self.http.requested.clear()
        self.downloads.write_text("")
        environment = {
            # Settings of whoever runs the tests must not reach the script.
            **{name: value for name, value in os.environ.items() if name not in SETTINGS},
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "PACK_URL": f"{self.url}/pack.toml",
            "DOWNLOADS_FILE": str(self.downloads),
            "OFFLINE_FILE": str(self.offline),
            **settings,
        }
        return subprocess.run(
            ["sh", str(ROOT / "server" / "start.sh")],
            cwd=self.server,
            env=environment,
            input=console,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
            # A process group of its own, so that a test can kill the script with all it started.
            start_new_session=True,
        )

    def installed(self):
        return sorted(path.name for path in (self.server / "mods").glob("*.jar"))

    def assert_started(self, result, minecraft="26.4", loader="0.20.1"):
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"server started: Minecraft {minecraft}, loader {loader}\n", result.stdout)

    def server_downloads(self):
        """The versions that the last start downloaded."""
        return self.downloads.read_text().splitlines()

    def test_a_new_server_installs_the_versions_of_the_pack_once(self):
        self.release(minecraft="26.5", loader="0.21.0", alpha="1")
        self.assert_started(self.start(), "26.5", "0.21.0")
        self.assertEqual(self.server_downloads(), ["26.5 0.21.0"])
        self.assert_started(self.start(), "26.5", "0.21.0")
        self.assertEqual(self.server_downloads(), [])

    def test_installs_the_pack_and_starts_the_server_with_its_console(self):
        self.release(alpha="1", beta="1")
        result = self.start(console="list\nstop\n")
        self.assert_started(result)
        self.assertEqual(self.installed(), ["alpha-1.jar", "beta-1.jar"])
        self.assertIn("console: list\nconsole: stop\n", result.stdout)

    def test_a_restart_updates_removes_and_replaces_mods_but_keeps_other_files(self):
        self.release(alpha="1", beta="1", gamma="1", delta="1")
        self.assert_started(self.start())
        (self.server / "mods" / "gamma-1.jar").unlink()
        (self.server / "mods" / "own.jar").write_text("not from the pack")
        self.release(alpha="2", gamma="1", delta="1")
        self.assert_started(self.start())
        self.assertEqual(
            self.installed(), ["alpha-2.jar", "delta-1.jar", "gamma-1.jar", "own.jar"]
        )
        self.assertNotIn("/delta-1.jar", self.http.requested)

    def test_a_restart_without_a_new_release_downloads_no_mods(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.assertIn("/alpha-1.jar", self.http.requested)
        self.assert_started(self.start())
        self.assertEqual(self.http.requested, ["/pack.toml"])

    def assert_not_started(self, result, *messages):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("server started", result.stdout)
        for message in messages:
            self.assertIn(message, result.stdout)

    def test_does_not_start_when_the_pack_is_unreachable_unless_told_to_skip_it(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        (self.site / "pack.toml").unlink()
        self.assert_not_started(
            self.start(), "404", "could not install the pack", "SKIP_PACK_UPDATE=1"
        )
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.http.requested, [])
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_does_not_start_after_a_failed_mod_download_and_completes_it_next_time(self):
        self.release(alpha="1", beta="1")
        self.assert_started(self.start())
        self.release(alpha="2", beta="2")
        (self.site / "beta-2.jar").rename(self.site / "away")
        self.assert_not_started(self.start(), "beta", "could not install the pack")
        (self.site / "away").rename(self.site / "beta-2.jar")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-2.jar", "beta-2.jar"])

    def half_install(self):
        """Fail an update after it has replaced one of two mods."""
        self.release(alpha="1", beta="1")
        self.assert_started(self.start())
        backup = self.server / "backup"
        shutil.copytree(self.server / "mods", backup / "mods")
        shutil.copy(self.server / "packwiz.json", backup)
        self.release(alpha="2", beta="2")
        (self.site / "beta-2.jar").rename(self.site / "away")
        result = self.start()
        self.assertIn("alpha-2.jar", self.installed())
        self.assert_not_started(result, "mix", "backup")
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)

    def test_does_not_skip_the_install_while_the_mods_mix_two_releases(self):
        self.half_install()
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "mix", "backup")
        # Docker may retry the install many times before anyone sets SKIP_PACK_UPDATE.
        self.assert_not_started(self.start(), "mix")
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "mix")
        (self.site / "away").rename(self.site / "beta-2.jar")
        self.assert_started(self.start())
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))

    def test_detects_mixed_mods_when_the_mods_folder_is_a_symlink(self):
        (self.server / "storage").mkdir()
        (self.server / "mods").symlink_to("storage")
        self.half_install()
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "mix", "backup")

    def test_detects_a_removed_mod_that_was_a_symlink(self):
        self.release(alpha="1", beta="1")
        self.assert_started(self.start())
        mod = self.server / "mods" / "alpha-1.jar"
        mod.rename(self.server / "alpha-1.jar")
        mod.symlink_to("../alpha-1.jar")
        # The update removes alpha, then fails to download the new beta.
        self.release(beta="2")
        (self.site / "beta-2.jar").rename(self.site / "away")
        self.assert_not_started(self.start())
        self.assertNotIn("alpha-1.jar", self.installed())
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "mix", "backup")

    def test_skips_the_install_once_the_mods_are_restored_from_a_backup(self):
        self.half_install()
        shutil.rmtree(self.server / "mods")
        shutil.copytree(self.server / "backup" / "mods", self.server / "mods")
        shutil.copy(self.server / "backup" / "packwiz.json", self.server)
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        # Later changes by the operator are not an unfinished install.
        (self.server / "mods" / "own.jar").write_text("not from the pack")
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        (self.site / "away").rename(self.site / "beta-2.jar")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-2.jar", "beta-2.jar", "own.jar"])

    def test_does_not_skip_the_install_after_an_incomplete_first_install(self):
        self.release(alpha="1", beta="1")
        (self.site / "beta-1.jar").unlink()
        self.assert_not_started(self.start())
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"))

    def test_does_not_skip_the_install_before_any_install_has_succeeded(self):
        self.release(alpha="1")
        (self.site / "pack.toml").unlink()
        result = self.start()
        self.assert_not_started(result, "could not install the pack", "no installed pack")
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "no installed pack")

    def test_does_not_skip_the_install_when_the_installed_mods_are_gone(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        shutil.rmtree(self.server / "mods")
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "no installed pack")

    def test_does_not_skip_the_install_when_only_mods_from_outside_the_pack_remain(self):
        self.release(**{"it's alpha": "1"})
        self.assert_started(self.start())
        mods = self.server / "mods"
        (mods / "own.jar").write_text("not from the pack")
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        (mods / "it's alpha-1.jar").unlink()
        self.assert_not_started(self.start(SKIP_PACK_UPDATE="1"), "no installed pack")
        self.assertEqual(self.installed(), ["own.jar"])

    def test_does_not_start_while_a_mod_that_left_the_pack_cannot_be_deleted(self):
        self.release(alpha="1", beta="1")
        self.assert_started(self.start())
        mods = self.server / "mods"
        (mods / "own.jar").write_text("not from the pack")
        self.release(alpha="1")
        mods.chmod(0o555)
        self.addCleanup(mods.chmod, 0o755)
        # packwiz-installer reports success and forgets the mod, so a later start must remember it.
        for _ in range(2):
            self.assert_not_started(self.start(), "could not delete them: mods/beta-1.jar")
        # Nothing was changed, so these are still the mods of the previous release.
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        mods.chmod(0o755)
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-1.jar", "own.jar"])
        # Once it is gone, a mod that the operator adds under the same name is theirs.
        (mods / "beta-1.jar").write_text("not from the pack")
        self.assert_started(self.start())
        self.assertIn("beta-1.jar", self.installed())

    def test_keeps_a_mod_that_replaces_one_that_could_not_be_deleted(self):
        self.release(alpha="1", beta="1")
        self.assert_started(self.start())
        self.release(alpha="1")
        mods = self.server / "mods"
        mods.chmod(0o555)
        self.addCleanup(mods.chmod, 0o755)
        self.assert_not_started(self.start(), "could not delete")
        mods.chmod(0o755)
        (mods / "beta-1.jar").write_text("not from the pack")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-1.jar", "beta-1.jar"])

    def test_does_not_start_with_an_unreadable_record_of_the_installed_mods(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        (self.server / "packwiz.json").write_text("{")
        self.assert_not_started(self.start(), "packwiz.json")

    def test_does_not_start_without_a_pack_url(self):
        self.assert_not_started(self.start(PACK_URL=""), "PACK_URL")

    def test_does_not_run_a_tool_that_is_not_the_pinned_build(self):
        self.release(alpha="1")
        jar = self.server / ".packwiz" / "packwiz-installer.jar"
        jar.write_text("other build")
        self.assert_not_started(self.start(), "could not download packwiz-installer.jar")
        self.write_command(
            "curl", '#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\necho altered >"$2"\n'
        )
        self.assert_not_started(self.start(), "packwiz-installer.jar", "wrong SHA-256")
        self.assertEqual(self.http.requested, [])

    def test_java_options_are_configurable(self):
        self.release(alpha="1")
        result = self.start(JAVA_OPTIONS="-Xms1G -Xmx2G -Dfabric.gameJarPath=other.jar")
        self.assert_started(result)
        self.assertIn("java options: -Xms1G -Xmx2G ", result.stdout)
        self.assertIn("server arguments: nogui\n", result.stdout)

    def test_does_not_start_while_server_jar_is_set(self):
        self.release(alpha="1")
        for skip in ("", "1"):
            result = self.start(SERVER_JAR="other.jar", SKIP_PACK_UPDATE=skip)
            self.assert_not_started(result, "Remove SERVER_JAR")
            self.assertEqual(self.http.requested, [])
        self.assert_started(self.start(SERVER_JAR=""))

    def install_by_hand(self, minecraft):
        """Make this an existing server, with the files of a Fabric installer that somebody ran."""
        fabric_stand_in.write_server(self.server, minecraft, "0.19.0")

    def test_an_existing_server_on_the_same_minecraft_version_moves_over(self):
        self.install_by_hand("26.4")
        old_files = {name: (self.server / name).read_bytes() for name in OLD_SERVER_FILES}
        self.release(alpha="1")
        self.assert_started(self.start())
        for name, contents in old_files.items():
            self.assertEqual((self.server / name).read_bytes(), contents)
        # From now on they have no effect, whatever version they are.
        self.install_by_hand("26.3")
        self.assert_started(self.start())
        self.assertEqual(self.server_downloads(), [])
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        for name in OLD_SERVER_FILES:
            (self.server / name).unlink()
        self.assert_started(self.start())

    def files(self):
        """Every file that a refused start must not change. The script's own tools may change."""
        return {
            path.relative_to(self.server): path.read_bytes()
            for path in self.server.rglob("*")
            if path.is_file() and path.parent != self.server / ".packwiz"
        }

    def assert_refused_without_changes(self, *messages):
        before = self.files()
        result = self.start()
        self.assert_not_started(result, "nothing was changed", *messages)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.server_downloads(), [])
        return result

    def test_refuses_another_minecraft_version_on_an_existing_server(self):
        self.install_by_hand("26.3")
        self.release(alpha="1")
        result = self.assert_refused_without_changes(
            "Installed: Minecraft 26.3, Fabric loader unknown",
            "Released pack: Minecraft 26.4, Fabric loader 0.20.1",
        )
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)

    def test_refuses_another_minecraft_version_on_an_installed_server(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        for minecraft in ("26.5", "26.3"):
            self.release(minecraft=minecraft, loader="0.21.0", alpha="2")
            self.assert_refused_without_changes(
                "Installed: Minecraft 26.4, Fabric loader 0.20.1",
                f"Released pack: Minecraft {minecraft}, Fabric loader 0.21.0",
                "set SKIP_PACK_UPDATE=1",
            )
            self.assert_started(self.start(SKIP_PACK_UPDATE="1"))

    def test_refuses_versions_that_it_cannot_read(self):
        self.release(minecraft="26.x", loader="../0.20.1", alpha="1")
        self.assert_refused_without_changes(
            "Installed: no server", "Released pack: Minecraft unknown, Fabric loader unknown"
        )
        (self.site / "pack.toml").write_text("not TOML")
        self.assert_refused_without_changes("Released pack: Minecraft unknown")
        self.release(alpha="1")
        (self.server / "server.jar").write_text("not a JAR")
        self.assert_refused_without_changes("Installed: Minecraft unknown")

    def test_refuses_an_existing_server_without_a_minecraft_jar(self):
        self.release(alpha="1")
        (self.server / "packwiz.json").write_text("{}")
        self.assert_refused_without_changes("Installed: Minecraft unknown")
        (self.server / "packwiz.json").unlink()
        (self.server / "fabric-server-launch.jar").write_text("")
        self.assert_refused_without_changes("Installed: Minecraft unknown")

    def test_a_loader_change_installs_the_loader_and_the_mods_in_one_start(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        for loader, build in (("0.21.0", "2"), ("0.19.3", "3")):
            self.release(loader=loader, alpha=build)
            self.assert_started(self.start(), loader=loader)
            self.assertEqual(self.installed(), [f"alpha-{build}.jar"])
            self.assertEqual(self.server_downloads(), [f"26.4 {loader}"])
            # The old server is deleted.
            self.assertEqual(len(list(self.server.rglob("server.jar"))), 1)

    def test_a_failed_server_download_changes_no_mods_and_is_tried_again(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(loader="0.21.0", alpha="2")
        self.offline.touch()
        result = self.start()
        self.assert_not_started(result, "could not install the server", "set SKIP_PACK_UPDATE=1")
        self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.offline.unlink()
        self.assert_started(self.start(), loader="0.21.0")
        self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_a_failed_mod_download_keeps_the_installed_server(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(loader="0.21.0", alpha="1", beta="1")
        (self.site / "beta-1.jar").rename(self.site / "away")
        self.assert_not_started(self.start(), "set SKIP_PACK_UPDATE=1")
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        (self.site / "away").rename(self.site / "beta-1.jar")
        self.assert_started(self.start(), loader="0.21.0")
        self.assertEqual(self.server_downloads(), [])

    def test_a_new_server_stays_new_until_its_first_install_succeeds(self):
        self.release(alpha="1", beta="1")
        (self.site / "beta-1.jar").unlink()
        self.assert_not_started(self.start())
        self.release(minecraft="26.5", alpha="2")
        self.assert_started(self.start(), "26.5")
        self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_a_later_release_replaces_the_mods_of_an_install_that_did_not_finish(self):
        self.half_install()
        (self.server / "mods" / "own.jar").write_text("not from the pack")
        self.release(alpha="3", beta="3")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-3.jar", "beta-3.jar", "own.jar"])

    def test_a_later_release_replaces_the_mods_of_an_install_that_was_killed(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(alpha="2", beta="2")
        (self.site / "beta-2.jar").unlink()
        java = self.bin / "java"
        real_java = java.rename(self.bin / "real-java")
        self.write_command("java", f'#!/bin/sh\n"{real_java}" "$@"\nkill -KILL 0\n')
        self.assertLess(self.start().returncode, 0)
        self.assertEqual(self.installed(), ["alpha-2.jar"])
        real_java.rename(java)
        self.release(alpha="3")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-3.jar"])

    def test_does_not_install_the_mods_of_a_release_that_goes_live_during_the_start(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(loader="0.21.0", alpha="2")
        self.http.after_pack = lambda: self.release(minecraft="26.5", alpha="3")
        result = self.start()
        self.assert_not_started(result, "could not install the pack", "set SKIP_PACK_UPDATE=1")
        self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.assert_refused_without_changes("Released pack: Minecraft 26.5")

    def test_does_not_skip_the_install_without_a_server_from_the_script(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        shutil.rmtree(self.server / ".packwiz" / "servers")
        self.install_by_hand("26.4")
        result = self.start(SKIP_PACK_UPDATE="1")
        self.assert_not_started(result, "has not installed a server")
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)

    def test_does_not_run_a_fabric_installer_that_is_not_the_pinned_build(self):
        self.release(alpha="1")
        (installer,) = (self.server / ".packwiz").glob("fabric-installer-*.jar")
        installer.write_text("other build")
        self.assert_not_started(self.start(), f"could not download {installer.name}")
        self.assertEqual(self.server_downloads(), [])
        self.assertEqual(self.installed(), [])

    def interrupt_everywhere(self, releases):
        """Kill the last release's update before each command that changes files.

        After each kill, SKIP_PACK_UPDATE must start a whole release or nothing, and a normal start
        must finish the update. Returns how many kills were tried.
        """
        loader, mods = releases[-1]
        self.release(loader=loader, **mods)
        original = self.server.parent / "original"
        self.server.rename(original)
        java = self.bin / "real-java"
        shutil.copy(self.bin / "java", java)
        for step in range(1, 100):
            shutil.rmtree(self.server, ignore_errors=True)
            shutil.copytree(original, self.server)
            (self.bin / "kill-at").write_text(str(step))
            (self.bin / "steps").unlink(missing_ok=True)
            for name in ("java", "mv", "rm", "mkdir"):
                command = java if name == "java" else shutil.which(name)
                self.write_command(name, KILL.format(bin=self.bin, command=command))
            result = self.start()
            for name in ("mv", "rm", "mkdir"):
                (self.bin / name).unlink()
            shutil.copy(java, self.bin / "java")
            if result.returncode >= 0:
                self.assert_started(result, loader=loader)
                return step - 1
            with self.subTest(killed_before_step=step, output=result.stdout):
                skipped = self.start(SKIP_PACK_UPDATE="1")
                if "server started" in skipped.stdout:
                    whole = [
                        f"loader {loader}\n" in skipped.stdout and self.installed() == jars(mods)
                        for loader, mods in releases
                    ]
                    self.assertIn(True, whole, skipped.stdout)
                self.assert_started(self.start(), loader=loader)
                self.assertEqual(self.installed(), jars(mods))
                self.assertEqual(len(list((self.server / ".packwiz").rglob("server.jar"))), 1)
        self.fail("the script never got to the end")

    def test_an_interrupted_loader_change_never_starts_a_mix_and_finishes_later(self):
        old, new = ("0.20.1", {"alpha": "1", "beta": "1"}), ("0.21.0", {"alpha": "2"})
        self.release(loader=old[0], **old[1])
        self.assert_started(self.start())
        self.assertGreater(self.interrupt_everywhere([old, new]), 5)

    def test_an_interrupted_first_install_finishes_later(self):
        self.assertGreater(self.interrupt_everywhere([("0.20.1", {"alpha": "1"})]), 5)


def jars(mods):
    return sorted(f"{name}-{contents}.jar" for name, contents in mods.items())


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    unittest.main()
