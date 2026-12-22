"""Runs server/start.sh with the real packwiz-installer, against a small pack served locally.

Only the Minecraft server is replaced, by a script that echoes its console until "stop".
Downloads by curl from anywhere else fail, so the script must accept the tools that the check has
pinned.
"""

import contextlib
import functools
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import tools  # noqa: E402

SETTINGS = ("PACK_URL", "JAVA_OPTIONS", "SERVER_JAR", "SKIP_PACK_UPDATE")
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
START = ["sh", str(ROOT / "server" / "start.sh")]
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
        # One at a time, so that no request is served before after() has finished.
        with self.server.lock:
            self.server.requested.append(self.path)
            before = self.server.before_request.pop(self.path, None)
            if before:
                before()
            super().do_GET()
            after = self.server.after_request.pop(self.path, None)
            if after:
                after()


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
        self.install_fabric("26.4", "0.20.1")
        for tool in (tools.INSTALLER, tools.BOOTSTRAP):
            jar = tools.download(tool)
            (self.server / ".packwiz").mkdir(exist_ok=True)
            shutil.copy(jar, self.server / ".packwiz" / jar.name)

        handler = functools.partial(RecordingHandler, directory=self.site)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.http.lock = threading.Lock()
        self.http.requested = []
        self.http.before_request = {}
        self.http.after_request = {}
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    def write_command(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)

    def install_fabric(self, minecraft, loader, launcher="fabric-server-launch.jar"):
        """Write the parts of fabric-installer's JARs that hold the versions."""
        with zipfile.ZipFile(self.server / "server.jar", "w") as jar:
            jar.writestr("version.json", json.dumps({"id": minecraft}))
        classpath = (
            "Class-Path: libraries/net/fabricmc/sponge-mixin/0.17.5/sponge-mixin-0.17.5.jar "
            f"libraries/net/fabricmc/fabric-loader/{loader}/fabric-loader-{loader}.jar"
        )
        # Java wraps manifest lines at 72 bytes, which can split the version.
        lines = [classpath[:72], *(classpath[i : i + 71] for i in range(72, len(classpath), 71))]
        with zipfile.ZipFile(self.server / launcher, "w") as jar:
            jar.writestr(
                "META-INF/MANIFEST.MF", "Manifest-Version: 1.0\r\n" + "\r\n ".join(lines) + "\r\n"
            )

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

    def environment(self, **settings):
        return {
            # Settings of whoever runs the tests must not reach the script.
            **{name: value for name, value in os.environ.items() if name not in SETTINGS},
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "PACK_URL": f"{self.url}/pack.toml",
            **settings,
        }

    def start(self, console="stop\n", **settings):
        self.http.requested.clear()
        return subprocess.run(
            START,
            cwd=self.server,
            env=self.environment(**settings),
            input=console,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
        )

    @contextlib.contextmanager
    def waiting(self):
        """Start the script, and yield it once it waits for other versions to be installed."""
        with subprocess.Popen(
            START,
            cwd=self.server,
            env=self.environment(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        ) as process:
            # Without this, a script that never waits or never ends would hang the tests.
            timer = threading.Timer(60, process.kill)
            timer.start()
            try:
                self.read_until(process, "Waiting")
                yield process
            finally:
                timer.cancel()
                process.kill()

    def read_until(self, process, text):
        output = ""
        for line in process.stdout:
            output += line
            if text in line:
                return output
        self.fail(f"the script ended without {text!r}:\n{output}")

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

    def test_accepts_a_pack_url_with_a_slash_in_its_query_or_fragment(self):
        self.release(alpha="1")
        for suffix in ("?path=a/b", "#a/b"):
            with self.subTest(suffix=suffix):
                # Files from the last start would not be downloaded again.
                shutil.rmtree(self.server / ".packwiz" / "release", ignore_errors=True)
                self.assert_started(self.start(PACK_URL=f"{self.url}/pack.toml{suffix}"))
                self.assertIn("/index.toml", self.http.requested)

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

    def test_waits_for_the_versions_of_the_pack_and_then_updates_and_starts(self):
        for minecraft, loader in (("26.4.1", "0.20.1"), ("26.4", "0.21.0")):
            with self.subTest(minecraft=minecraft, loader=loader):
                self.install_fabric("26.4", "0.20.1")
                self.release(alpha="1")
                self.assert_started(self.start())
                self.release(minecraft=minecraft, loader=loader, alpha="2")
                with self.waiting() as process:
                    self.assertEqual(self.installed(), ["alpha-1.jar"])
                    self.install_fabric(minecraft, loader)
                    self.read_until(process, "server started")
                    self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_waits_again_if_a_release_during_the_wait_needs_other_versions(self):
        self.release(minecraft="26.4.1", alpha="1")
        with self.waiting() as process:
            self.release(minecraft="26.4.2", alpha="2")
            self.install_fabric("26.4.1", "0.20.1")
            output = self.read_until(process, "Waiting")
            self.assertIn("needs Minecraft 26.4.2 and", output)
            self.assertEqual(self.installed(), [])

    def test_starts_when_a_release_during_the_wait_needs_the_versions_that_get_installed(self):
        self.release(minecraft="26.4.1", alpha="1")
        with self.waiting() as process:
            self.release(minecraft="26.4.2", alpha="2")
            self.install_fabric("26.4.2", "0.20.1")
            self.read_until(process, "server started")
            self.assertEqual(self.installed(), ["alpha-2.jar"])

    def test_keeps_waiting_when_other_console_input_mentions_stop(self):
        self.release(minecraft="26.4.1", alpha="1")
        with self.waiting() as process:
            process.stdin.write("say do not stop\n")
            process.stdin.flush()
            self.install_fabric("26.4.1", "0.20.1")
            output = self.read_until(process, "server started")
            self.assertNotIn("console:", output)

    def test_reads_console_lines_that_arrive_in_parts_while_it_waits(self):
        self.release(minecraft="26.4.1", alpha="1")
        with self.waiting() as process:
            for part in ("say do not ", f"stop\nstop{' ' * 100}x", "\nst"):
                process.stdin.write(part)
                process.stdin.flush()
                # Longer than one look at the console, so the next part arrives in another one.
                time.sleep(3.5)
                self.assertIsNone(process.poll())
            process.stdin.write("op\n")
            process.stdin.flush()
            self.assertIn("Stopped waiting", process.stdout.read())
            self.assertEqual(process.wait(), 0)

    def test_starts_when_a_release_during_the_wait_needs_the_installed_versions_again(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(minecraft="26.4.1", alpha="2")
        with self.waiting() as process:
            self.release(alpha="3")
            self.read_until(process, "server started")
            self.assertEqual(self.installed(), ["alpha-3.jar"])

    def test_waits_until_the_jars_are_replaced_when_the_release_is_undone_meanwhile(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(minecraft="26.4.1", alpha="2")

        def replace_jars():
            (self.server / "server.jar").unlink()
            timer = threading.Timer(4, self.install_fabric, ("26.4.1", "0.20.1"))
            timer.start()
            self.addCleanup(timer.join)

        with self.waiting() as process:
            self.release(alpha="3")
            self.http.after_request["/pack.toml"] = replace_jars
            output = self.read_until(process, "Waiting")
            self.assertIn("needs Minecraft 26.4 and", output)
            self.assertIn("Installed: Minecraft 26.4.1 and", output)
            self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_does_not_start_other_versions_that_get_installed_while_it_installs_the_mods(self):
        self.release(alpha="1")
        # Before the response: after it, the script could finish the install and its last check first.
        self.http.before_request["/alpha-1.jar"] = lambda: self.install_fabric("26.4.1", "0.20.1")
        with self.waiting() as process:
            self.install_fabric("26.4", "0.20.1")
            self.read_until(process, "server started")
            self.assertEqual(self.installed(), ["alpha-1.jar"])

    def add_to_index(self, path, contents):
        """List a file with these contents in the index of the release."""
        index = (self.site / "index.toml").read_text()
        changed = f'{index}[[files]]\nfile = "{path}"\nhash = "{sha256(contents)}"\n'
        (self.site / "index.toml").write_text(changed)
        pack = (self.site / "pack.toml").read_text()
        (self.site / "pack.toml").write_text(pack.replace(sha256(index), sha256(changed)))

    def test_does_not_let_the_index_replace_the_pack_toml_that_it_checked(self):
        for path in ("pack.toml", "mods/../pack.toml"):
            with self.subTest(path=path):
                self.release(minecraft="26.4.1", alpha="2")
                other = (self.site / "pack.toml").read_text()
                self.release(alpha="1")
                self.add_to_index(path, other)
                self.http.after_request["/pack.toml"] = functools.partial(
                    (self.site / "pack.toml").write_text, other
                )
                self.assert_not_started(self.start(), "would replace pack.toml")
                self.assertEqual(self.installed(), [])

    def test_does_not_write_release_files_outside_the_release_folder(self):
        outside = self.server / "world.txt"
        for path in ("../../world.txt", str(outside)):
            with self.subTest(path=path):
                outside.write_text("world")
                self.release(alpha="1")
                served = self.site / ("world.txt" if path.startswith("..") else path.lstrip("/"))
                served.parent.mkdir(parents=True, exist_ok=True)
                served.write_text("replaced")
                self.add_to_index(path, "replaced")
                self.assert_not_started(self.start(), "outside the release folder")
                self.assertEqual(outside.read_text(), "world")
                self.assertEqual(self.installed(), [])

    def test_does_not_install_a_release_that_replaces_the_one_it_checked(self):
        for path in ("/pack.toml", "/index.toml"):
            with self.subTest(replaced_after=path):
                self.release(alpha="1", beta="1")
                self.assert_started(self.start())
                self.release(alpha="2")
                self.http.after_request[path] = lambda: self.release(minecraft="26.4.1", alpha="3")
                self.assert_not_started(
                    self.start(), "could not download the release", "set SKIP_PACK_UPDATE=1"
                )
                self.assertEqual(self.installed(), ["alpha-1.jar", "beta-1.jar"])
                with self.waiting():
                    self.assertEqual(self.installed(), ["alpha-1.jar", "beta-1.jar"])

    def test_stops_from_the_console_while_it_waits(self):
        self.release(minecraft="26.4.1", alpha="1")
        with self.waiting() as process:
            process.stdin.write("list\nstop\n")
            process.stdin.flush()
            output = process.stdout.read()
            self.assertEqual(process.wait(), 0, output)
            self.assertNotIn("server started", output)

    def test_explains_other_versions_and_can_start_with_the_old_ones(self):
        self.release(alpha="1")
        self.assert_started(self.start())
        self.release(minecraft="26.4.1", loader="0.21.0", alpha="2")
        result = self.start()
        self.assertNotIn("server started", result.stdout)
        for message in (
            "needs Minecraft 26.4.1 and Fabric loader 0.21.0.",
            "Installed: Minecraft 26.4 and Fabric loader 0.20.1.",
            "-mcversion 26.4.1 -loader 0.21.0 ",
            "set SKIP_PACK_UPDATE=1",
        ):
            self.assertIn(message, result.stdout)
        self.assert_started(self.start(SKIP_PACK_UPDATE="1"))
        self.assertEqual(self.installed(), ["alpha-1.jar"])

    def test_does_not_start_when_the_installed_versions_are_unreadable(self):
        self.release(alpha="1")
        for name in ("server.jar", "fabric-server-launch.jar"):
            with self.subTest(name=name):
                self.install_fabric("26.4", "0.20.1")
                (self.server / name).unlink()
                self.assert_not_started(self.start(), f"Could not read the version in {name}")
                self.assertEqual(self.installed(), [])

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

    def test_java_options_and_server_jar_are_configurable(self):
        self.release(alpha="1")
        self.write_command(
            "java", JAVA.format(java=shutil.which("java")).replace("fabric-server-launch", "other")
        )
        (self.server / "fabric-server-launch.jar").unlink()
        self.install_fabric("26.4", "0.20.1", launcher="other.jar")
        result = self.start(JAVA_OPTIONS="-Xms1G -Xmx2G", SERVER_JAR="other.jar")
        self.assert_started(result)
        self.assertIn("server started: -Xms1G -Xmx2G -jar other.jar nogui", result.stdout)


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    unittest.main()
