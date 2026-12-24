"""Runs server/start.sh with the real packwiz-installer, against a small pack served locally.

Only the Minecraft server is replaced, by a script that echoes its console until "stop".
Curl can reach only that pack, so the script must accept the tools that the check has pinned.
"""

import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import tools  # noqa: E402

SETTINGS = ("PACK_URL", "JAVA_OPTIONS", "SKIP_PACK_UPDATE")
JAVA = """#!/bin/sh
case " $* " in
*" fabric-server-launch.jar "*)
    echo "server started: $*"
    while read -r line; do
        echo "console: $line"
        [ "$line" = stop ] && exit 0
    done
    exit 3 ;;
esac
exec "{java}" "$@"
"""
CURL = """#!/bin/sh
case " $* " in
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
        # A test can answer by itself and return True, or change the site before the normal answer.
        if not self.server.answer(self):
            super().do_GET()


class ServerStartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Different pins would make every test here fail with an unrelated message.
        script = (ROOT / "server" / "start.sh").read_text()
        for tool in (tools.INSTALLER, tools.BOOTSTRAP):
            for pin in (tool.url.removeprefix("https://github.com/packwiz"), tool.sha256):
                if pin not in script:
                    raise AssertionError(
                        f"scripts/tools.py pins {pin}, but server/start.sh does not. "
                        "Change the packwiz-installer pins in both files."
                    )

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = Path(temporary.name)
        self.site, self.server, self.bin = (folder / name for name in ("site", "server", "bin"))
        for path in (self.site, self.server, self.bin):
            path.mkdir()
        self.write_command("java", JAVA.format(java=shutil.which("java")))
        self.write_command("curl", CURL.format(curl=shutil.which("curl")))
        self.install_fabric()
        for tool in (tools.INSTALLER, tools.BOOTSTRAP):
            jar = tools.download(tool)
            (self.server / ".packwiz").mkdir(exist_ok=True)
            shutil.copy(jar, self.server / ".packwiz" / jar.name)

        handler = functools.partial(RecordingHandler, directory=self.site)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.http.requested = []
        self.http.answer = lambda request: False
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    def write_command(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)

    def install_fabric(self, minecraft="26.4", loader="0.20.1"):
        """Write the parts of the server's JARs that hold the versions."""
        with zipfile.ZipFile(self.server / "server.jar", "w") as jar:
            jar.writestr("version.json", json.dumps({"id": minecraft}))
        # Java wraps long manifest lines, which can split the loader version.
        manifest = (
            "Class-Path: libraries/org/ow2/asm/asm/9.9/asm-9.9.jar libraries/net/fabricmc/"
            f"fabric-loader/{loader[:3]}\r\n {loader[3:]}/fabric-loader-{loader}.jar\r\n"
        )
        with zipfile.ZipFile(self.server / "fabric-server-launch.jar", "w") as jar:
            jar.writestr("META-INF/MANIFEST.MF", manifest)

    def release(self, minecraft="26.4", loader="0.20.1", **mods):
        """Serve a pack for these versions with these mods, given as name=contents."""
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

    def start(self, console="stop\n", close_console=True, timeout=120, **settings):
        self.http.requested.clear()
        environment = {
            # Settings of whoever runs the tests must not reach the script.
            **{name: value for name, value in os.environ.items() if name not in SETTINGS},
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "PACK_URL": f"{self.url}/pack.toml",
            **settings,
        }
        read_end, write_end = os.pipe()
        with open(read_end) as script_console, open(write_end, "w") as operator_console:
            operator_console.write(console)
            operator_console.flush()
            if close_console:
                operator_console.close()
            return subprocess.run(
                ["sh", str(ROOT / "server" / "start.sh")],
                cwd=self.server,
                env=environment,
                stdin=script_console,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=timeout,
            )

    def assert_waited(self, result, *messages):
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("server started", result.stdout)
        for message in ("Waiting", *messages):
            self.assertIn(message, result.stdout)

    def installed(self):
        return sorted(path.name for path in (self.server / "mods").glob("*"))

    def assert_started(self, result):
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("server started", result.stdout)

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

    def test_waits_for_the_versions_that_the_pack_needs_before_it_changes_mods(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        for minecraft, loader in (
            ("26.4.1", "0.20.1"),
            ("26.3", "0.20.1"),
            ("26.4", "0.20.2"),
            ("26.4", "0.19.9"),
        ):
            with self.subTest(minecraft=minecraft, loader=loader):
                self.release(minecraft, loader, alpha="2")
                self.assert_waited(
                    self.start(),
                    f"needs: Minecraft {minecraft} and Fabric loader {loader}\n",
                    "Installed:      Minecraft 26.4 and Fabric loader 0.20.1\n",
                    "older than the installed ones, do not install them.\n",
                    "wait 10 minutes",
                    "back up the world",
                    f"server -mcversion {minecraft} -loader {loader} -downloadMinecraft\n",
                    "SKIP_PACK_UPDATE=1",
                )
                self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.installed(), ["alpha-1.jar"])
        self.install_fabric(minecraft, loader)
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-2.jar"])

    def serve_old_pack_once(self, old_pack, new_pack):
        """Serve an old pack.toml once and then the new one, as GitHub Pages can for some minutes after a release."""
        answers = iter([old_pack])

        def choose_pack(request):
            if request.path == "/pack.toml":
                (self.site / "pack.toml").write_bytes(next(answers, new_pack))

        self.http.answer = choose_pack

    def test_installs_only_the_release_whose_versions_it_checked(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        installed_pack = (self.site / "pack.toml").read_bytes()
        self.release(alpha="2")
        missed_pack = (self.site / "pack.toml").read_bytes()
        self.release("26.4.1", alpha="3")
        new_pack = (self.site / "pack.toml").read_bytes()

        self.serve_old_pack_once(installed_pack, new_pack)
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-1.jar"])

        # The files of this release are gone, so it cannot be installed.
        self.serve_old_pack_once(missed_pack, new_pack)
        self.assert_not_started(self.start(), "could not install the pack", "SKIP_PACK_UPDATE=1")
        self.assertEqual(self.installed(), ["alpha-1.jar"])

        self.assert_waited(self.start(), "needs: Minecraft 26.4.1 ")
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_reads_the_pack_from_the_same_cache_as_the_other_files(self):
        self.release(alpha="1")
        old_pack = (self.site / "pack.toml").read_bytes()
        self.release(alpha="2")
        new_pack = (self.site / "pack.toml").read_bytes()

        # GitHub Pages caches compressed and uncompressed files separately.
        def choose_pack(request):
            compressed = request.headers["Accept-Encoding"] == "gzip"
            (self.site / "pack.toml").write_bytes(new_pack if compressed else old_pack)

        self.http.answer = choose_pack
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_retries_a_pack_download_that_stalls_part_way(self):
        self.release(alpha="1")
        # Give up on a stalled download after 1 second. Curl uses the last --max-time.
        curl = (self.bin / "curl").read_text()
        self.write_command("curl", curl.replace('"$@"', '"$@" --max-time 1'))
        pack = (self.site / "pack.toml").read_bytes()
        retried = threading.Event()

        def stall_once(request):
            if request.path != "/pack.toml" or retried.is_set():
                return False
            if self.http.requested.count("/pack.toml") > 1:
                retried.set()
                return False
            request.send_response(200)
            request.send_header("Content-Length", str(len(pack)))
            request.end_headers()
            request.wfile.write(pack[: len(pack) // 2])
            retried.wait(30)
            return True

        self.http.answer = stall_once
        self.assert_started(self.start())
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_waits_until_the_console_sends_stop_or_closes(self):
        self.release("26.4.1", alpha="1")
        with self.assertRaises(subprocess.TimeoutExpired) as waiting:
            self.start("list\n\nstop now\n", close_console=False, timeout=5)
        self.assertIn(b"Waiting", waiting.exception.output)
        self.assert_waited(self.start("list\nstop\n", close_console=False))
        self.assert_waited(self.start(console=""))

    def test_waits_when_the_installed_versions_cannot_be_read(self):
        self.release(alpha="1")
        for jar, message in (
            ("server.jar", "Minecraft (could not be read) and Fabric loader 0.20.1"),
            ("fabric-server-launch.jar", "Minecraft 26.4 and Fabric loader (could not be read)"),
        ):
            with self.subTest(jar=jar):
                self.install_fabric()
                (self.server / jar).write_text("not a JAR")
                self.assert_waited(self.start(), message, "-mcversion 26.4 -loader 0.20.1")
                (self.server / jar).unlink()
                result = self.start()
                self.assert_waited(result, message, "no installed pack")
                self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.assertEqual(self.installed(), [])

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

    def test_does_not_start_when_the_pack_names_no_versions(self):
        self.release()
        (self.site / "pack.toml").write_text('name = "Test"\n')
        self.assert_not_started(self.start(), "could not read the Minecraft and loader versions")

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
        # A wait for other versions must keep the record of the failed install.
        self.install_fabric("26.3")
        result = self.start()
        self.assert_waited(result, "mix", "backup")
        self.assertNotIn("set SKIP_PACK_UPDATE=1", result.stdout)
        self.install_fabric()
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
        result = self.start(JAVA_OPTIONS="-Xms1G -Xmx2G")
        self.assert_started(result)
        self.assertIn(
            "server started: -Xms1G -Xmx2G -jar fabric-server-launch.jar nogui", result.stdout
        )


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    unittest.main()
