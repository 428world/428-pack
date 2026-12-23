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
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import tools  # noqa: E402
from tests import fabric_stand_in  # noqa: E402

SETTINGS = ("PACK_URL", "JAVA_OPTIONS", "ALLOW_MINECRAFT", "SERVER_JAR", "SKIP_PACK_UPDATE")
OLD_SERVER_FILES = ("server.jar", "fabric-server-launch.jar")
# Real Java runs, but says that its version is the one in INSTALLED_JAVA, or 25.
JAVA = """#!/bin/sh
case " $* " in
*"/fabric-installer-"* | *"fabric-server-launch.jar "*)
    exec "{python}" -I "{stand_in}" "$@" ;;
*" -version "*)
    "{java}" "$@" 2>&1 |
        sed "s/ java.specification.version = .*/ java.specification.version = ${{INSTALLED_JAVA:-25}}/" >&2
    exit ;;
esac
exec "{java}" "$@"
"""
# Kills the script and everything it started before the command with the number KILL_AT.
KILL = """#!/bin/sh
echo step >>"$STEPS_FILE"
[ "$(wc -l <"$STEPS_FILE")" -ne "$KILL_AT" ] || kill -KILL 0
exec "{command}" "$@"
"""
CURL = """#!/bin/sh
case "$*" in
*" http://127.0.0.1:"*) exec "{curl}" "$@" ;;
esac
echo "curl: no network in tests" >&2
exit 6
"""
# How many starts one test runs at the same time. The check also runs several tests at once.
PARALLEL_STARTS = 4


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
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()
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
        return self.start_in(self.server, console, **settings)

    def start_in(self, server, console="stop\n", **settings):
        return subprocess.run(**self.script(server, **settings), input=console, timeout=120)

    def script(self, server, **settings):
        """The arguments with which subprocess runs the start script."""
        environment = {
            # Settings of whoever runs the tests must not reach the script.
            **{name: value for name, value in os.environ.items() if name not in SETTINGS},
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "PACK_URL": f"{self.url}/pack.toml",
            "DOWNLOADS_FILE": str(self.downloads),
            "OFFLINE_FILE": str(self.offline),
            **settings,
        }
        return {
            "args": ["sh", str(ROOT / "server" / "start.sh")],
            "cwd": server,
            "env": environment,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            # A process group of its own, so that a test can kill the script with all it started.
            "start_new_session": True,
        }

    def installed(self, server=None):
        return sorted(path.name for path in ((server or self.server) / "mods").glob("*.jar"))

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

    def assert_waited(self, result, *messages):
        """The script waited until the console sent "stop", without starting the server."""
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("server started", result.stdout)
        # In this order, CrashRestart cannot run the script again with the old settings.
        steps = "!!MCDR reload config, !!MCDR server stop and !!MCDR server start, in this order"
        for message in (*messages, steps, "Stopped waiting"):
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
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "mix", "backup")
        # Docker may retry the install many times before anyone sets SKIP_PACK_UPDATE.
        self.assert_not_started(self.start(), "mix")
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "mix")
        (self.site / "away").rename(self.site / "beta-2.jar")
        self.assert_started(self.start())
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))

    def back_up(self):
        """Back up the mods as the README says, and return what restores them."""
        backup = Path(tempfile.mkdtemp(dir=self.server.parent))
        shutil.copytree(self.server / "mods", backup / "mods")
        shutil.copy(self.server / "packwiz.json", backup)

        def restore():
            shutil.rmtree(self.server / "mods")
            shutil.copytree(backup / "mods", self.server / "mods")
            shutil.copy(backup / "packwiz.json", self.server)

        return restore

    def delete_servers(self):
        shutil.rmtree(self.server / ".packwiz" / "servers")

    def test_goes_back_after_a_minecraft_upgrade_as_the_readme_says(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        restore = self.back_up()
        self.release(minecraft="26.5", loader="0.21.0", alpha="2")
        self.assert_started(self.start(ALLOW_MINECRAFT="26.5"), "26.5", "0.21.0")
        restore()
        # The installed server is still there, and it would convert the restored world.
        result = self.start(SKIP_PACK_UPDATE="1")
        self.assert_waited(
            result,
            "made for Minecraft 26.4, Fabric loader 0.20.1",
            "installed server is Minecraft 26.5, Fabric loader 0.21.0",
            "delete .packwiz/servers",
        )
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.delete_servers()
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.server_downloads(), ["26.4 0.20.1"])
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.server_downloads(), [])
        # Without the setting, the upgrade is pending again.
        result = self.start()
        self.assert_started(result)
        self.assertIn("not approved", result.stdout)
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_goes_back_after_a_later_install_failed_as_the_readme_says(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        restore = self.back_up()
        self.release(minecraft="26.5", alpha="2")
        self.assert_started(self.start(ALLOW_MINECRAFT="26.5"), "26.5")
        self.release(minecraft="26.5", alpha="3", beta="3")
        (self.site / "beta-3.jar").unlink()
        self.assert_not_started(self.start(), "mix")
        self.delete_servers()
        restore()
        (self.server / ".packwiz" / "mods-before").unlink()
        # The backup is from an older start script.
        (self.server / "mods" / "pack-versions.txt").write_text("26.4 0.20.1\n")
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_detects_mixed_mods_when_the_mods_folder_is_a_symlink(self):
        (self.server / "storage").mkdir()
        (self.server / "mods").symlink_to("storage")
        self.half_install()
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "mix", "backup")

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
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "mix", "backup")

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
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"))

    def test_does_not_skip_the_install_before_any_install_has_succeeded(self):
        self.release(alpha="1")
        (self.site / "pack.toml").unlink()
        result = self.start()
        self.assert_not_started(result, "could not install the pack", "no installed pack")
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "no installed pack")

    def test_does_not_skip_the_install_when_the_installed_mods_are_gone(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        shutil.rmtree(self.server / "mods")
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "no installed pack")

    def test_does_not_skip_the_install_when_only_mods_from_outside_the_pack_remain(self):
        self.release(**{"it's alpha": "1"})
        self.assert_started(self.start())
        mods = self.server / "mods"
        (mods / "own.jar").write_text("not from the pack")
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        (mods / "it's alpha-1.jar").unlink()
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "no installed pack")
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
            self.assert_not_started(self.start(), "could not move them: mods/beta-1.jar")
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
        self.assert_not_started(self.start(), "could not move them")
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

    def assert_refused_without_changes(self, *messages, **settings):
        before = self.files()
        result = self.start(**settings)
        self.assert_waited(result, "nothing was changed", *messages)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.server_downloads(), [])
        return result

    def assert_upgrade_is_pending(self, result, installed, released):
        self.assertIn(f"Installed: {installed}\n", result.stdout)
        self.assertIn(f"Released pack: {released}\n", result.stdout)
        self.assertIn("Back up the world first", result.stdout)
        minecraft = released.split(",")[0].removeprefix("Minecraft ")
        self.assertIn(f'ALLOW_MINECRAFT: "{minecraft}"\n', result.stdout)

    def test_an_upgrade_without_its_exact_approval_starts_the_installed_release(self):
        self.release(minecraft="26.5", alpha="1")
        # The approval of an earlier upgrade stays set.
        self.assert_started(self.start(ALLOW_MINECRAFT="26.5"), "26.5")
        self.release(minecraft="26.10", loader="0.21.0", alpha="2")
        before = self.files()
        for approval in ("26.5", "26.1", ""):
            result = self.start(ALLOW_MINECRAFT=approval)
            self.assert_started(result, "26.5")
            self.assert_upgrade_is_pending(
                result,
                "Minecraft 26.5, Fabric loader 0.20.1",
                "Minecraft 26.10, Fabric loader 0.21.0",
            )
            self.assertEqual(self.files(), before)
            self.assertEqual(self.server_downloads(), [])
        # The pending state leaves nothing behind that stops the operator from changing mods.
        (self.server / "mods" / "own.jar").write_text("not from the pack")
        self.assert_started(self.start(), "26.5")

    def test_an_existing_server_needs_approval_for_a_newer_minecraft_version(self):
        self.release(minecraft="26.3", alpha="1")
        self.assert_started(self.start(), "26.3")
        # As the older start scripts left it.
        self.delete_servers()
        (self.server / "mods" / "pack-versions.txt").unlink()
        self.install_by_hand("26.3")
        self.release(alpha="2")
        result = self.assert_refused_without_changes("not approved", "pack-versions.txt")
        self.assert_upgrade_is_pending(
            result,
            "Minecraft 26.3, Fabric loader unknown",
            "Minecraft 26.4, Fabric loader 0.20.1",
        )
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.assert_started(self.start(ALLOW_MINECRAFT="26.4"))

    def test_refuses_an_older_minecraft_version_even_if_it_is_approved(self):
        self.release(minecraft="26.10", alpha="1")
        self.assert_started(self.start(), "26.10")
        self.release(minecraft="26.9", loader="0.21.0", alpha="2")
        self.assert_refused_without_changes(
            "Installed: Minecraft 26.10, Fabric loader 0.20.1",
            "Released pack: Minecraft 26.9, Fabric loader 0.21.0",
            "older",
            "set SKIP_PACK_UPDATE=1",
            ALLOW_MINECRAFT="26.9",
        )
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"), "26.10")

    def test_only_stop_ends_the_wait_for_an_operator(self):
        self.release(minecraft="26.5", alpha="1")
        self.assert_started(self.start(), "26.5")
        self.release(minecraft="26.4", alpha="2")
        self.assert_waited(self.start(console="list\n\nsay stop\nstop\n"), "older")
        # Without a console, nobody can end the wait, so the script fails instead.
        result = self.start(console="list\nsay stop\n")
        self.assert_not_started(result, "Waiting")
        self.assertNotIn("Stopped waiting", result.stdout)

    def test_a_corrected_release_during_the_wait_does_not_start_the_server(self):
        self.release(minecraft="26.5", alpha="1")
        self.assert_started(self.start(), "26.5")
        self.release(minecraft="26.4", alpha="2")
        with subprocess.Popen(**self.script(self.server), stdin=subprocess.PIPE) as script:
            self.addCleanup(script.kill)
            for line in script.stdout:
                if "Waiting" in line:
                    break
            self.release(minecraft="26.5", alpha="2")
            self.http.requested.clear()
            # Too short to notice a script that looks at the pack less often than this.
            with self.assertRaises(subprocess.TimeoutExpired):
                script.wait(3)
            script.stdin.write("stop\n")
            script.stdin.close()
            output = script.stdout.read()
        self.assertEqual(script.returncode, 0, output)
        self.assertNotIn("server started", output)
        self.assertEqual(self.http.requested, [])
        self.assert_started(self.start(), "26.5")

    def test_a_half_finished_install_waits_for_a_release_that_can_finish_it(self):
        self.half_install()
        for minecraft in ("26.3", "26.x"):
            self.release(minecraft=minecraft, alpha="3")
            self.assert_waited(
                self.start(), "mix", "needs a new release", "start with SKIP_PACK_UPDATE=1"
            )

    def test_the_advice_of_a_wait_fits_the_settings(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        restore = self.back_up()
        self.release(minecraft="26.5", alpha="2")
        self.assert_started(self.start(ALLOW_MINECRAFT="26.5"), "26.5")
        restore()
        # The mods are for 26.4 and the server is 26.5.
        for minecraft, advice in (("26.4", "needs a new release"), ("26.6", "ALLOW_MINECRAFT")):
            self.release(minecraft=minecraft, alpha="3")
            result = self.start()
            self.assert_waited(result, "made for Minecraft 26.4", advice)
            self.assertNotIn("remove SKIP_PACK_UPDATE", result.stdout)
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "remove SKIP_PACK_UPDATE")
        (self.server / "mods" / "pack-versions.txt").unlink()
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "remove SKIP_PACK_UPDATE")
        shutil.rmtree(self.server / "mods")
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "remove SKIP_PACK_UPDATE")

    def test_refuses_versions_that_it_cannot_read(self):
        self.release(minecraft="26.x", loader="../0.20.1", alpha="1")
        self.assert_refused_without_changes(
            "Installed: no server", "Released pack: Minecraft unknown, Fabric loader unknown"
        )
        (self.site / "pack.toml").write_text("not TOML")
        self.assert_refused_without_changes("Released pack: Minecraft unknown")

    def test_an_existing_server_with_an_unknown_minecraft_version_needs_approval(self):
        self.release(alpha="1")
        for name, contents in {
            "packwiz.json": "{}",
            "fabric-server-launch.jar": "",
            "server.jar": "not a JAR",
        }.items():
            (self.server / name).write_text(contents)
            result = self.assert_refused_without_changes("unknown", ALLOW_MINECRAFT="26.3")
            self.assert_upgrade_is_pending(
                result,
                "Minecraft unknown, Fabric loader unknown",
                "Minecraft 26.4, Fabric loader 0.20.1",
            )
        self.assert_started(self.start(ALLOW_MINECRAFT="26.4"))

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

    def test_an_approved_minecraft_upgrade_installs_the_server_and_the_mods_in_one_start(self):
        self.release(minecraft="26.9", alpha="1")
        self.assert_started(self.start(), "26.9")
        self.release(minecraft="26.10", loader="0.21.0", alpha="2")
        self.assert_started(self.start(ALLOW_MINECRAFT="26.10"), "26.10", "0.21.0")
        self.assertEqual(self.installed(), ["alpha-2.jar"])
        self.assertEqual(self.server_downloads(), ["26.10 0.21.0"])
        self.assertEqual(len(list(self.server.rglob("server.jar"))), 1)
        # The upgrade is done, so a later start needs no approval.
        self.assert_started(self.start(), "26.10", "0.21.0")

    def test_an_approved_upgrade_waits_until_java_is_new_enough(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(minecraft="26.5", alpha="2")
        for downloads in (["26.5 0.20.1"], []):
            result = self.start(ALLOW_MINECRAFT="26.5", NEEDED_JAVA="29")
            self.assert_started(result)
            self.assertIn(
                "Minecraft 26.5 needs Java 29 or newer, but Java 25 is installed", result.stdout
            )
            self.assertIn("Change the Docker image", result.stdout)
            self.assertEqual(self.installed(), ["alpha-1.jar"])
            self.assertEqual(self.server_downloads(), downloads)
        self.assert_started(self.start(ALLOW_MINECRAFT="26.5", INSTALLED_JAVA="29"), "26.5")
        self.assertEqual(self.installed(), ["alpha-2.jar"])
        self.assertEqual(self.server_downloads(), [])

    def test_a_new_server_installs_no_mods_until_java_is_new_enough(self):
        self.release(alpha="1")
        result = self.start(INSTALLED_JAVA="1.8")
        self.assert_waited(
            result, "needs Java 25 or newer, but Java 8 is installed", "Change the Docker image"
        )
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.assertEqual(self.installed(), [])
        self.assert_started(self.start())
        self.assertEqual(self.server_downloads(), [])

    def test_waits_with_an_installed_pack_while_java_is_too_old_for_it(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        for build in ("1", "2"):
            self.release(alpha=build)
            result = self.start(INSTALLED_JAVA="21")
            self.assert_waited(
                result,
                "needs Java 25 or newer, but Java 21 is installed",
                "Change the Docker image",
            )
            self.assertNotIn("Starting", result.stdout)
            self.assertEqual(result.stdout.count("Change the Docker image"), 1)
            self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_does_not_start_a_missing_server_again_while_java_is_too_old_for_it(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.delete_servers()
        self.release(alpha="2")
        for skip in ("", "1"):
            result = self.start(INSTALLED_JAVA="21", SKIP_PACK_UPDATE=skip)
            self.assert_waited(
                result,
                "needs Java 25 or newer, but Java 21 is installed",
                "Server not started: Java is too old for the installed release",
            )
            self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
            self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.assert_started(self.start())
        self.assertEqual(self.server_downloads(), [])
        self.assertEqual(self.installed(), ["alpha-2.jar"])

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

    def test_a_backup_restored_after_a_failed_first_start_still_needs_approval(self):
        """The backup is from an older start script, so it does not say which versions it needs."""
        new_server = self.server

        def fail_to_install_the_server():
            self.offline.touch()
            self.assert_not_started(self.start())
            self.offline.unlink()

        def fail_to_download_a_mod():
            (self.site / "beta-1.jar").rename(self.site / "away")
            self.assert_not_started(self.start())
            self.assertEqual(self.installed(), ["alpha-1.jar"])

        failures = (
            fail_to_install_the_server,
            fail_to_download_a_mod,
            functools.partial(self.kill_pack_install, "before"),
            self.kill_pack_install,
        )
        for case, fail in enumerate(failures):
            with self.subTest(fail=fail):
                self.server = new_server.parent / f"server-{case}"
                shutil.copytree(new_server, self.server)
                self.release(alpha="1", beta="1")
                self.assert_started(self.start())
                restore = self.back_up()
                shutil.rmtree(self.server)
                shutil.copytree(new_server, self.server)

                fail()
                (self.server / "mods").mkdir(exist_ok=True)
                restore()
                (self.server / "mods" / "pack-versions.txt").unlink()
                self.release(minecraft="26.5", alpha="2")
                self.assert_refused_without_changes(
                    "Installed: Minecraft unknown", "Minecraft 26.5 is not approved"
                )
                self.assert_started(self.start(ALLOW_MINECRAFT="26.5"), "26.5")
                self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_a_killed_first_install_finishes_with_a_newer_release_without_approval(self):
        self.release(alpha="1", beta="1")
        self.kill_pack_install()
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
        self.kill_pack_install()
        self.assertEqual(self.installed(), ["alpha-2.jar"])
        self.release(alpha="3")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-3.jar"])

    def kill_pack_install(self, when="after", **settings):
        """Kill a start just before or after packwiz-installer runs."""
        java = self.bin / "java"
        real_java = java.rename(self.bin / "real-java")
        run = f'"{real_java}" "$@"; ' if when == "after" else ""
        self.write_command(
            "java",
            f'#!/bin/sh\ncase "$*" in *packwiz-installer-bootstrap*) {run}kill -KILL 0 ;; esac\n'
            f'exec "{real_java}" "$@"\n',
        )
        self.assertLess(self.start(**settings).returncode, 0)
        real_java.rename(java)

    def test_never_deletes_a_mod_that_was_added_after_an_install_was_killed(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        own = self.server / "mods" / "own.jar"
        removed = self.server / ".packwiz" / "removed-mods"
        for build in ("2", "3"):
            self.release(alpha=build)
            self.kill_pack_install()
            own.write_text(f"own {build}")
            result = self.start()
            self.assert_started(result)
            # The script cannot tell whose mod it is, so it only moves it.
            self.assertIn("Moved mods/own.jar to .packwiz/removed-mods/", result.stdout)
            self.assertEqual(self.installed(), [f"alpha-{build}.jar"])
        self.assertEqual(
            sorted(path.read_text() for path in removed.iterdir()), ["own 2", "own 3"]
        )
        (removed / "own.jar").rename(own)
        self.release(alpha="4")
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-4.jar", "own.jar"])

    def test_never_deletes_a_mod_that_was_restored_after_an_install_was_killed(self):
        for delete_mods_before in (False, True):
            with self.subTest(delete_mods_before=delete_mods_before):
                self.release(alpha="1")
                self.assert_started(self.start())
                own = self.server / "mods" / "own.jar"
                own.write_text("old")
                restore = self.back_up()
                own.write_text("new")
                self.release(alpha="2")
                self.kill_pack_install()
                restore()
                if delete_mods_before:
                    (self.server / ".packwiz" / "mods-before").unlink()
                self.assert_started(self.start())
                if not delete_mods_before:
                    own = self.server / ".packwiz" / "removed-mods" / "own.jar"
                self.assertEqual(own.read_text(), "old")

    def test_keeps_a_mod_that_was_added_while_a_killed_upgrade_was_not_approved(self):
        own = self.server / "mods" / "own.jar"
        for release, skip in enumerate(("", "1"), start=4):
            with self.subTest(skip=skip):
                old, new = f"26.{release}", f"26.{release + 1}"
                self.release(minecraft=old, alpha="1")
                self.assert_started(self.start(), old)
                own.unlink(missing_ok=True)
                self.release(minecraft=new, alpha="2")
                self.kill_pack_install("before", ALLOW_MINECRAFT=new)
                self.assert_started(self.start(SKIP_PACK_UPDATE=skip), old)
                own.write_text("not from the pack")
                self.assert_started(self.start(ALLOW_MINECRAFT=new), new)
                self.assertEqual(self.installed(), ["alpha-2.jar", "own.jar"])

    def test_keeps_a_mod_that_was_added_after_a_killed_install_and_a_refused_start(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(loader="0.21.0", alpha="2")
        self.kill_pack_install("before")
        self.assert_not_started(self.start(PACK_URL=""), "set SKIP_PACK_UPDATE=1")
        (self.server / "mods" / "own.jar").write_text("not from the pack")
        self.assert_started(self.start(), loader="0.21.0")
        self.assertEqual(self.installed(), ["alpha-2.jar", "own.jar"])

    def test_does_not_install_the_mods_of_a_release_that_goes_live_during_the_start(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(loader="0.21.0", alpha="2")
        self.http.after_pack = lambda: self.release(minecraft="26.5", alpha="3")
        result = self.start()
        self.assert_not_started(result, "could not install the pack", "set SKIP_PACK_UPDATE=1")
        self.assertEqual(self.installed(), ["alpha-1.jar"])
        result = self.start()
        self.assert_started(result)
        self.assertIn("Released pack: Minecraft 26.5", result.stdout)
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_does_not_skip_the_install_without_a_record_of_the_versions(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        record = self.server / "mods" / "pack-versions.txt"
        record.write_text("26.4\n")
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "pack-versions.txt")
        record.unlink()
        result = self.start(SKIP_PACK_UPDATE="1")
        self.assert_waited(result, "pack-versions.txt")
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        # A server that somebody installed by hand does not replace the record.
        self.delete_servers()
        self.install_by_hand("26.4")
        self.assert_waited(self.start(SKIP_PACK_UPDATE="1"), "pack-versions.txt")

    def test_skipping_the_install_starts_restored_mods_with_the_loader_they_were_made_for(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        restore = self.back_up()
        self.release(loader="0.21.0", alpha="2")
        self.assert_started(self.start(), loader="0.21.0")
        restore()
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.server_downloads(), ["26.4 0.20.1"])
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_a_missing_server_does_not_hide_the_minecraft_version_of_the_mods(self):
        self.release(minecraft="26.5", alpha="1")
        self.assert_started(self.start(), "26.5")
        # A server from before the script installed servers, older than the world is now.
        self.install_by_hand("26.3")
        self.delete_servers()
        self.release(minecraft="26.4", alpha="2")
        self.assert_refused_without_changes(
            "Installed: Minecraft 26.5, Fabric loader 0.20.1", "older", ALLOW_MINECRAFT="26.4"
        )
        self.release(minecraft="26.6", alpha="2")
        result = self.start()
        self.assert_started(result, "26.5")
        self.assert_upgrade_is_pending(
            result,
            "Minecraft 26.5, Fabric loader 0.20.1",
            "Minecraft 26.6, Fabric loader 0.20.1",
        )
        self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.delete_servers()
        (self.server / "mods" / "pack-versions.txt").write_text("not versions\n")
        self.assert_refused_without_changes("Installed: Minecraft unknown", ALLOW_MINECRAFT="26.5")

    def test_does_not_run_a_fabric_installer_that_is_not_the_pinned_build(self):
        self.release(alpha="1")
        (installer,) = (self.server / ".packwiz").glob("fabric-installer-*.jar")
        installer.write_text("other build")
        self.assert_not_started(self.start(), f"could not download {installer.name}")
        self.assertEqual(self.server_downloads(), [])
        self.assertEqual(self.installed(), [])

    def test_an_upgrade_that_changed_mods_does_not_start_once_its_approval_is_removed(self):
        self.release(alpha="1", beta="1")
        self.assert_started(self.start())
        self.release(minecraft="26.5", alpha="2", beta="2")
        (self.site / "beta-2.jar").rename(self.site / "away")
        self.assert_not_started(self.start(ALLOW_MINECRAFT="26.5"))
        self.assertIn("alpha-2.jar", self.installed())
        (self.site / "away").rename(self.site / "beta-2.jar")
        result = self.start()
        self.assert_waited(result, "not approved", "mix")
        self.assert_upgrade_is_pending(
            result,
            "Minecraft 26.4, Fabric loader 0.20.1",
            "Minecraft 26.5, Fabric loader 0.20.1",
        )
        self.assert_started(self.start(ALLOW_MINECRAFT="26.5"), "26.5")
        self.assertEqual(self.installed(), ["alpha-2.jar", "beta-2.jar"])

    def interrupt_everywhere(self, *releases, **approval):
        """Kill the last release's install before each command that changes files.

        After each kill, SKIP_PACK_UPDATE and a start without approval must start a whole release or
        nothing, and a start with the approval must finish the install. A release is its Minecraft
        version, its loader version and its mods.
        """
        minecraft, loader, mods = releases[-1]
        self.release(minecraft, loader, **mods)
        kill = self.server.parent / "kill"
        kill.mkdir()
        for name in ("java", "mv", "rm", "mkdir"):
            command = self.bin / name if name == "java" else shutil.which(name)
            self.write_command(kill / name, KILL.format(command=command))

        def copy(step):
            return Path(shutil.copytree(self.server, self.server.parent / f"server-{step}"))

        def start_and_kill(server, step):
            return self.start_in(
                server,
                PATH=os.pathsep.join((str(kill), str(self.bin), os.environ["PATH"])),
                STEPS_FILE=str(server / "steps"),
                KILL_AT=str(step),
                **approval,
            )

        def check(step, server):
            result = start_and_kill(server, step)
            self.assertLess(result.returncode, 0, result.stdout)
            for settings in {"SKIP_PACK_UPDATE": "1"}, {}:
                if not settings and not approval:
                    continue
                unapproved = self.start_in(server, **settings)
                if "server started" in unapproved.stdout:
                    whole = [
                        f"Minecraft {minecraft}, loader {loader}\n" in unapproved.stdout
                        and self.installed(server) == jars(mods)
                        for minecraft, loader, mods in releases
                    ]
                    self.assertIn(True, whole, result.stdout + unapproved.stdout)
            self.assert_started(self.start_in(server, **approval), minecraft, loader)
            self.assertEqual(self.installed(server), jars(mods))
            self.assertEqual(len(list((server / ".packwiz").rglob("server.jar"))), 1)

        uninterrupted = copy(0)
        self.assert_started(start_and_kill(uninterrupted, 0), minecraft, loader)
        count = len((uninterrupted / "steps").read_text().splitlines())
        self.assertGreater(count, 5)
        servers = {step: copy(step) for step in range(1, count + 1)}
        with ThreadPoolExecutor(PARALLEL_STARTS) as pool:
            checks = {step: pool.submit(check, step, server) for step, server in servers.items()}
            for step, checked in checks.items():
                with self.subTest(killed_before_step=step):
                    checked.result()

    def test_an_interrupted_loader_change_never_starts_a_mix_and_finishes_later(self):
        old = ("26.4", "0.20.1", {"alpha": "1", "beta": "1"})
        self.release(*old[:2], **old[2])
        self.assert_started(self.start())
        self.interrupt_everywhere(old, ("26.4", "0.21.0", {"alpha": "2"}))

    def test_an_interrupted_minecraft_upgrade_never_starts_a_mix_and_finishes_later(self):
        old = ("26.4", "0.20.1", {"alpha": "1", "beta": "1"})
        self.release(*old[:2], **old[2])
        self.assert_started(self.start())
        self.interrupt_everywhere(old, ("26.5", "0.20.1", {"alpha": "2"}), ALLOW_MINECRAFT="26.5")

    def test_an_interrupted_first_install_finishes_later(self):
        self.interrupt_everywhere(("26.4", "0.20.1", {"alpha": "1"}))


def jars(mods):
    return sorted(f"{name}-{contents}.jar" for name, contents in mods.items())


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    unittest.main()
