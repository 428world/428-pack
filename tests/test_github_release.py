"""Runs scripts/github_release.py in the order that the release workflow does.

Only gh, Discord and the waits are replaced. The replacement of gh keeps releases in a file and
behaves like gh 2 does: several drafts can have one tag, published releases cannot, and view, edit
and delete find either kind. It keeps the deployments in a second file. GitHub lists the newest
deployment first, and the newest state of each first. A successful one becomes inactive when a newer
one succeeds. Without an environment in the query, GitHub lists the deployments of all environments.

A local HTTP server stands in for Discord. The script's waits are written to a file, not waited for.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

GH = '''#!{python}
import json, os, pathlib, sys, urllib.parse

state = pathlib.Path(os.environ["GH_STATE"])
releases = json.loads(state.read_text())
command, arguments = sys.argv[1:3], sys.argv[3:]

def fail(message):
    sys.exit(message)

if os.environ.get("GH_FAILS") == command[1]:
    fail("HTTP 503: Service Unavailable")
if sys.argv[1] == "api":
    deployments = json.loads(pathlib.Path(os.environ["GH_DEPLOYMENTS"]).read_text())
    path = sys.argv[2]
    if os.environ.get("GH_FAILS") == "api":
        fail("HTTP 503: Service Unavailable")
    if path.startswith("repos/{{owner}}/{{repo}}/deployments?"):
        wanted = urllib.parse.parse_qs(path.split("?")[1]).get("environment")
        listed = [
            {{"id": i, "ref": d["ref"]}} for i, d in enumerate(deployments)
            if not wanted or d["environment"] in wanted
        ]
        print(json.dumps(listed[::-1]))
    else:
        number = int(path.removeprefix("repos/{{owner}}/{{repo}}/deployments/").split("/")[0])
        assert path.split("?")[0].endswith("/statuses")
        print(json.dumps([{{"state": s}} for s in deployments[number]["states"]]))
    sys.exit()
flags = [a for a in arguments if a.startswith("-")]
if command == ["release", "list"]:
    assert "--json" in flags
    print(json.dumps([
        {{"tagName": r["tag"], "isDraft": r["draft"]}} for r in reversed(releases)
    ]))
    sys.exit()
tag = arguments[0]
found = [r for r in releases if r["tag"] == tag]
found.sort(key=lambda r: r["draft"])
if command == ["release", "create"]:
    if "--draft" not in flags:
        fail("the test expects a draft")
    notes = pathlib.Path(arguments[arguments.index("--notes-file") + 1]).read_text()
    assets = [pathlib.Path(a).name for a in arguments[1:] if a.endswith((".zip", ".mrpack"))]
    releases.append({{"tag": tag, "draft": True, "latest": False, "notes": notes, "assets": assets}})
elif not found:
    fail("release not found")
elif command == ["release", "view"]:
    pages = "https://github.com/428world/428-pack/releases"
    release, name = found[0], tag.replace("+", "%2B")
    fields = {{
        "tagName": tag,
        "isDraft": release["draft"],
        "url": f"{{pages}}/tag/{{'untagged-1a2b3c' if release['draft'] else name}}",
        "body": release["notes"],
        "assets": [
            {{"name": a, "url": f"{{pages}}/download/{{name}}/{{a}}"}} for a in release["assets"]
        ],
    }}
    wanted = arguments[arguments.index("--json") + 1].split(",")
    print(json.dumps({{field: fields[field] for field in wanted}}))
elif command == ["release", "delete"]:
    if "--yes" not in flags:
        fail("cannot prompt")
    releases.remove(found[0])
elif command == ["release", "edit"]:
    if "--draft=false" in flags:
        found[0]["draft"] = False
    if "--latest" in flags:
        for r in releases:
            r["latest"] = r is found[0]
else:
    fail(f"unknown command {{command}}")
state.write_text(json.dumps(releases))
'''

# Python runs a module with this name when it starts.
NO_WAITS = """
import os, time

def sleep(seconds):
    with open(os.environ["WAITS"], "a") as waits:
        print(seconds, file=waits)

time.sleep = sleep
"""


class Discord(ThreadingHTTPServer):
    """One webhook, which answers like Discord does.

    Each entry of post_failures and delete_failures replaces the answer to one request of that kind:
    a status, a status with headers, "disconnect", or None for the usual answer. A deletion can also
    be "deleted, then 500". With stores_failed_posts, a message is in the channel even if the answer
    to its request is replaced.
    """

    PATH = "/api/v10/webhooks/428/secret-token"

    def __init__(self):
        super().__init__(("127.0.0.1", 0), DiscordHandler)
        self.host = f"http://127.0.0.1:{self.server_port}"
        # Without a version, as Discord shows it. Those paths are v6, with other Retry-After units.
        self.url = f"{self.host}/api/webhooks/428/secret-token"
        self.messages = {}  # What the channel shows, by ID.
        self.posts = 0
        self.post_failures = []
        self.delete_failures = []
        self.stores_failed_posts = False

    def contents(self):
        return [message["content"] for message in self.messages.values()]


class DiscordHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body=None, headers=None):
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if body is not None:
            self.wfile.write(json.dumps(body).encode())

    def fails(self, failures):
        failure = failures.pop(0) if failures else None
        if failure is None:
            return False
        if failure != "disconnect":
            status, headers = failure if isinstance(failure, tuple) else (failure, {})
            self.answer(status, {"message": "The test asked for this"}, headers)
        return True

    def do_POST(self):
        discord, url = self.server, urlsplit(self.path)
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        discord.posts += 1
        number = str(1000 + discord.posts)
        if discord.stores_failed_posts and discord.post_failures[:1] not in ([], [None]):
            discord.messages[number] = message
        if self.fails(discord.post_failures):
            return
        if self.headers["User-Agent"].startswith("Python-urllib"):
            return self.answer(403)
        if url.path != discord.PATH:
            return self.answer(404, {"message": "Unknown Webhook", "code": 10015})
        if not 0 < len(message["content"].strip()) <= 2000:
            return self.answer(400, {"message": "Invalid Form Body", "code": 50035})
        discord.messages[number] = message
        if parse_qs(url.query).get("wait") != ["true"]:
            return self.answer(204)
        self.answer(200, {"id": number, **message})

    def do_DELETE(self):
        discord = self.server
        number = self.path.removeprefix(f"{discord.PATH}/messages/")
        if discord.delete_failures[:1] == ["deleted, then 500"]:
            discord.delete_failures[0] = 500
            del discord.messages[number]
        if self.fails(discord.delete_failures):
            return
        if discord.messages.pop(number, None) is None:
            return self.answer(404, {"message": "Unknown Message", "code": 10008})
        self.answer(204)


class GitHubReleaseTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.bin = self.folder / "bin"
        self.bin.mkdir()
        (self.bin / "gh").write_text(GH.format(python=sys.executable))
        (self.bin / "gh").chmod(0o755)
        self.state = self.folder / "releases.json"
        self.state.write_text("[]")
        self.deployments = self.folder / "deployments.json"
        self.deployments.write_text("[]")
        python = self.folder / "python"
        python.mkdir()
        (python / "sitecustomize.py").write_text(NO_WAITS)
        self.waits_file = self.folder / "waits.txt"
        self.waits_file.touch()

        self.discord = Discord()
        self.addCleanup(self.discord.server_close)
        threading.Thread(target=self.discord.serve_forever, daemon=True).start()
        self.addCleanup(self.discord.shutdown)
        self.webhook = self.discord.url

        self.repo = self.folder / "repo"
        shutil.copytree(
            SCRIPTS, self.repo / "scripts", ignore=shutil.ignore_patterns("__pycache__")
        )
        self.git("init", "--quiet")

    def git(self, *arguments):
        settings = ["user.name=Test", "user.email=test@example.invalid"]
        settings += ["commit.gpgsign=false", "tag.gpgsign=false"]
        options = [part for setting in settings for part in ("-c", setting)]
        subprocess.run(["git", *options, *arguments], cwd=self.repo, check=True)

    def tag(self, version, minecraft="26.4"):
        pack = self.repo / "packs" / "smp"
        pack.mkdir(parents=True, exist_ok=True)
        (pack / "pack.toml").write_text(
            f'version = "{version}"\n[versions]\nfabric = "0.20.1"\nminecraft = "{minecraft}"\n'
        )
        self.git("add", "packs")
        self.git("commit", "--quiet", "-m", version)
        self.git("tag", f"v{version}+{minecraft}")
        return f"v{version}+{minecraft}"

    def run_script(self, *arguments, fails=""):
        return subprocess.run(
            [sys.executable, "scripts/github_release.py", *arguments],
            cwd=self.repo,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                "GH_STATE": str(self.state),
                "GH_DEPLOYMENTS": str(self.deployments),
                "GH_FAILS": fails,
                "PYTHONPATH": str(self.folder / "python"),
                "WAITS": str(self.waits_file),
                "DISCORD_WEBHOOK_URL": self.webhook,
            },
        )

    def step(self, *arguments):
        result = self.run_script(*arguments)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def assert_stops(self, result, message):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def build(self, tag):
        """The build job, which leaves a folder with the notes and the files to attach."""
        self.git("checkout", "--quiet", tag)
        folder = Path(self.build_folder(tag))
        (folder / "assets").mkdir(parents=True, exist_ok=True)
        self.step("notes", tag, str(folder))
        for name in ("428-client-modrinth.mrpack", "428-client-prism.zip"):
            (folder / "assets" / name).touch()
        return str(folder)

    def build_folder(self, tag):
        """The folder that the build job left, which a later job downloads."""
        return str(self.folder / f"build-{tag}")

    def deploy(self, tag, state="success"):
        """The publish-site job, which checks the tag while its own deployment is in progress."""
        earlier = json.loads(self.deployments.read_text())
        running = {"environment": "github-pages", "ref": tag, "states": ["in_progress"]}
        self.deployments.write_text(json.dumps([*earlier, running]))
        self.step("check", tag, self.build_folder(tag))
        if state == "success":
            for deployment in earlier:
                same = deployment["environment"] == running["environment"]
                if same and deployment["states"][0] == "success":
                    deployment["states"].insert(0, "inactive")
        running["states"].insert(0, state)
        self.deployments.write_text(json.dumps([*earlier, running]))

    def release(self, tag):
        self.step("draft", tag, self.build(tag))
        self.deploy(tag)
        self.step("publish", tag)

    def publish_notes(self, notes, tag="v1.0.0+26.4", draft=False):
        """Put a release with these notes on GitHub, without the steps before it."""
        assets = ["428-client-modrinth.mrpack", "428-client-prism.zip"]
        release = {"tag": tag, "draft": draft, "latest": True, "notes": notes, "assets": assets}
        self.state.write_text(json.dumps([*self.releases(), release]))
        return tag

    def waits(self):
        return [float(line) for line in self.waits_file.read_text().split()]

    def releases(self):
        return json.loads(self.state.read_text())

    def published(self):
        return [release["tag"] for release in self.releases() if not release["draft"]]

    def latest(self):
        return [release["tag"] for release in self.releases() if release["latest"]]

    def test_a_release_is_a_draft_with_notes_and_files_until_the_last_step(self):
        tag = self.tag("1.0.0")
        self.step("draft", tag, self.build(tag))
        self.step("check", tag, self.build_folder(tag))
        (draft,) = self.releases()
        self.assertTrue(draft["draft"])
        self.assertIn("This is the first release", draft["notes"])
        self.assertCountEqual(
            draft["assets"], ["428-client-modrinth.mrpack", "428-client-prism.zip"]
        )
        self.step("publish", tag)
        self.assertEqual(self.published(), [tag])
        self.assertEqual(self.latest(), [tag])

    def test_no_job_of_an_older_release_runs_after_a_newer_one_is_published(self):
        older, newer = self.tag("1.1.0"), self.tag("1.2.0")
        folder = self.build(older)
        self.step("draft", older, folder)  # Then publishing the site fails.
        self.release(newer)
        message = f"{older} is not newer than {newer}"
        for arguments in (("draft", older, folder), ("check", older, folder), ("publish", older)):
            with self.subTest(arguments[0]):
                self.assert_stops(self.run_script(*arguments), message)
        self.assertEqual(self.published(), [newer])
        self.assertEqual(self.latest(), [newer])

    def test_an_older_release_does_not_replace_a_newer_site_without_a_published_release(self):
        older, newer, next_one = self.tag("1.1.0"), self.tag("1.2.0"), self.tag("1.3.0")
        self.step("draft", older, self.build(older))  # Then publishing the site fails.
        self.deploy(older, state="failure")
        self.step("draft", newer, self.build(newer))
        self.deploy(newer)  # Then publishing the release fails.
        for arguments in (("check", older, self.build_folder(older)), ("publish", older)):
            with self.subTest(arguments[0]):
                self.assert_stops(
                    self.run_script(*arguments), f"{older} is not newer than {newer}"
                )
        self.assertEqual(self.published(), [])
        self.step("publish", newer)
        self.release(next_one)
        self.assertEqual(self.latest(), [next_one])

    def test_a_failed_deployment_of_a_newer_site_does_not_stop_an_older_release(self):
        older, newer = self.tag("1.1.0"), self.tag("1.2.0")
        self.step("draft", newer, self.build(newer))
        self.deploy(newer, state="failure")
        self.release(older)
        self.assertEqual(self.published(), [older])

    def test_an_announcement_does_not_change_which_release_is_live(self):
        first, older, newer = self.tag("1.0.0"), self.tag("1.0.1"), self.tag("1.1.0")
        self.release(first)
        self.step("draft", newer, self.build(newer))
        self.deploy(newer)  # Then publishing the release fails.
        # Re-running the announcement of the first release makes the newest deployment.
        announcement = {"environment": "discord", "ref": first, "states": ["success"]}
        deployments = json.loads(self.deployments.read_text())
        self.deployments.write_text(json.dumps([*deployments, announcement]))
        self.step("draft", older, self.build(older))
        self.assert_stops(
            self.run_script("check", older, self.build_folder(older)),
            f"{older} is not newer than {newer}",
        )

    def test_stops_when_another_version_was_published_after_the_notes_were_written(self):
        first, between = self.tag("1.0.0"), self.tag("2.0.0", "26.5")
        last = self.tag("3.0.0")  # Goes back to the Minecraft version of the first release.
        self.release(first)
        self.step("draft", last, self.build(last))
        self.deploy(last, state="failure")
        self.release(between)
        # Re-run failed jobs: the draft's notes still say that nothing changed.
        stopped = self.run_script("check", last, self.build_folder(last))
        self.assert_stops(stopped, "Re-run all jobs")
        self.assertEqual(self.published(), [first, between])
        # Re-run all jobs.
        self.release(last)
        self.assertIn("Minecraft changed from 26.5 to 26.4", self.releases()[-1]["notes"])

    def test_stops_when_the_first_release_was_published_after_the_notes_were_written(self):
        first, second = self.tag("1.0.0"), self.tag("1.0.1")
        self.step("draft", second, self.build(second))
        self.release(first)
        stopped = self.run_script("check", second, self.build_folder(second))
        self.assert_stops(stopped, "Re-run all jobs")

    def test_stops_when_the_live_site_is_unknown(self):
        tag = self.tag("1.0.0")
        self.step("draft", tag, self.build(tag))
        self.assert_stops(self.run_script("check", tag, self.build_folder(tag), fails="api"), "503")

    def test_a_failure_at_any_step_can_be_re_run(self):
        tag = self.tag("1.0.0")
        folder = self.build(tag)
        self.assert_stops(self.run_script("draft", tag, folder, fails="create"), "503")
        self.step("draft", tag, folder)
        self.assert_stops(self.run_script("check", tag, folder, fails="list"), "503")
        self.step("check", tag, self.build_folder(tag))
        self.assert_stops(self.run_script("publish", tag, fails="edit"), "503")
        self.assertEqual(self.published(), [])
        # Re-run failed jobs: only the last one.
        self.step("publish", tag)
        self.assertEqual(self.published(), [tag])
        # It had published the release, but did not hear back from GitHub.
        self.step("publish", tag)
        self.assertEqual(self.latest(), [tag])

    def test_re_running_all_jobs_replaces_the_draft(self):
        tag = self.tag("1.0.0")
        self.step("draft", tag, self.build(tag))
        self.release(tag)
        (release,) = self.releases()
        self.assertFalse(release["draft"])
        self.assertIn("This is the first release", release["notes"])

    def test_a_draft_is_not_an_earlier_release(self):
        first, abandoned, third = self.tag("1.0.0"), self.tag("2.0.0", "26.5"), self.tag("1.0.1")
        self.release(first)
        self.step("draft", abandoned, self.build(abandoned))
        self.release(third)
        self.assertIn(f"have not changed since {first}", self.releases()[-1]["notes"])
        self.assertEqual(self.published(), [first, third])

    def test_never_replaces_a_published_release_with_a_draft(self):
        tag = self.tag("1.0.0")
        self.release(tag)
        before = self.releases()
        self.assert_stops(self.run_script("draft", tag, self.build_folder(tag)), "already released")
        self.assertEqual(self.releases(), before)

    def test_announces_a_release_with_its_title_notes_and_downloads(self):
        tag = self.publish_notes("Nothing changed.\n\n- [`mod-1.0`](https://example.invalid/mod)\n")
        self.publish_notes("Newer notes", tag="v1.1.0+26.4")
        self.step("announce", tag)
        (message,) = self.discord.messages.values()
        pages = "https://github.com/428world/428-pack/releases"
        self.assertEqual(
            message["content"],
            f"# [428 Pack v1.0.0+26.4]({pages}/tag/v1.0.0%2B26.4)\n"
            "Nothing changed.\n\n- [`mod-1.0`](https://example.invalid/mod)\n\u200b\n"
            "**Downloads:** "
            f"[428-client-modrinth.mrpack]({pages}/download/v1.0.0%2B26.4/428-client-modrinth.mrpack)"
            f" - [428-client-prism.zip]({pages}/download/v1.0.0%2B26.4/428-client-prism.zip)",
        )
        self.assertEqual(message["allowed_mentions"], {"parse": []})
        self.assertEqual(message["flags"], 1 << 2)  # SUPPRESS_EMBEDS

    def test_always_uses_the_same_version_of_the_discord_api(self):
        tag = self.publish_notes("Notes")
        for path in ("/api/webhooks", "/api/v6/webhooks", "/api/v10/webhooks"):
            with self.subTest(path):
                self.discord.messages.clear()
                self.webhook = f"{self.discord.host}{path}/428/secret-token"
                self.step("announce", tag)
                self.assertEqual(len(self.discord.messages), 1)

    def test_does_not_announce_a_draft_or_missing_release(self):
        tag = self.publish_notes("Notes", draft=True)
        self.assert_stops(self.run_script("announce", tag), f"{tag} is still a draft")
        self.assert_stops(self.run_script("announce", "v2.0.0+26.4"), "release not found")
        self.assertEqual(self.discord.posts, 0)

    def test_does_not_announce_without_a_usable_webhook_url(self):
        tag = self.publish_notes("Notes")
        for self.webhook in ("", " \n"):
            with self.subTest(self.webhook):
                self.assert_stops(
                    self.run_script("announce", tag), "DISCORD_WEBHOOK_URL is missing or empty"
                )
        for self.webhook in (
            "secret-token",
            "http://[secret-token",
            "https://discord.invalid/api/secret-token",
            "https://discord.invalid/api/webhooks/428/secret-token?thread_id=1",
            "https://discord.invalid/api/webhooks/428/secret-token é",
            "http://a..b/w/secret-token",
            "http://a..b/api/webhooks/428/secret-token",
            f"http://{'a' * 64}.invalid/api/webhooks/428/secret-token",
        ):
            with self.subTest(self.webhook):
                result = self.run_script("announce", tag)
                self.assert_stops(result, "DISCORD_WEBHOOK_URL is not the URL of a webhook")
                self.assertNotIn("secret-token", result.stdout + result.stderr)

    def test_divides_a_long_announcement_between_lines(self):
        lines = [f"- Mod {n} `old` → [`new`](https://example.invalid/{n})" for n in range(100)]
        self.step("announce", self.publish_notes("\n".join(lines)))
        contents = self.discord.contents()
        self.assertGreater(len(contents), 2)
        self.assertLessEqual(max(map(len, contents)), 2000)
        title, *notes, downloads = "\n".join(contents).split("\n")
        self.assertTrue(title.startswith("# [428 Pack v1.0.0+26.4]"))
        self.assertEqual([line for line in notes if line.strip("\u200b")], lines)
        self.assertTrue(downloads.startswith("**Downloads:** "))
        for message in self.discord.messages.values():
            self.assertEqual((message["allowed_mentions"], message["flags"]), ({"parse": []}, 4))

    def test_keeps_the_space_above_the_downloads_when_they_start_a_message(self):
        # The first message has room for the space, but not for the downloads.
        self.step("announce", self.publish_notes("x" * 1900))
        first, second = self.discord.contents()
        self.assertLess(len(first), 1995)
        self.assertNotIn("\u200b", first)
        self.assertTrue(second.startswith("\u200b\n**Downloads:** "), second)

    def test_divides_inside_a_line_only_when_the_line_is_too_long(self):
        exact, too_long = "a" * 2000, "b" * 1999 + "c" * 1999 + "d" * 500
        self.step("announce", self.publish_notes(f"{exact}\n\n{too_long}\nshort"))
        contents = self.discord.contents()
        self.assertEqual(contents[1], exact)
        self.assertEqual("".join(contents[2:4]), too_long[:4000])
        self.assertTrue(contents[4].startswith(too_long[4000:] + "\nshort\n"))
        self.assertEqual(len(contents), 5)

    def test_retries_a_temporary_failure_after_the_wait_that_discord_gives(self):
        tag = self.publish_notes("Notes")
        for failure, waits in (
            ((429, {"Retry-After": "2.5"}), [2.5]),
            ((429, {"Retry-After": "soon"}), [1]),
            (429, [1]),
        ):
            with self.subTest(failure):
                self.discord.messages.clear()
                self.waits_file.write_text("")
                self.discord.post_failures = [failure]
                self.step("announce", tag)
                self.assertEqual(len(self.discord.messages), 1)
                self.assertEqual(self.waits(), waits)

    def test_does_not_repeat_a_message_that_may_be_in_the_channel(self):
        tag = self.publish_notes("\n".join(["x" * 1500] * 3))
        self.discord.stores_failed_posts = True
        for failure, problem in (
            (504, "HTTP 504"),
            ((503, {"Retry-After": "7"}), "HTTP 503"),
            ("disconnect", "RemoteDisconnected"),
        ):
            with self.subTest(failure):
                self.discord.messages.clear()
                self.discord.post_failures = [None, failure]
                self.assert_announcement_fails(tag, problem, "may be in the channel", "by hand")
                # Only the message with the lost answer is left, once.
                self.assertEqual(len(self.discord.messages), 1)
                self.assertEqual(self.waits(), [])

    def test_stops_after_a_limited_number_of_retries(self):
        tag = self.publish_notes("Notes")
        for failure, message, posts in (
            (429, "HTTP 429", 5),
            ((429, {"Retry-After": "3600"}), "3600 seconds", 1),
            (404, "HTTP 404", 1),
            ((302, {"Location": self.webhook}), "HTTP 302", 1),
        ):
            with self.subTest(failure):
                self.discord.posts = 0
                self.discord.post_failures = [failure] * 50
                self.assert_announcement_fails(tag, message)
                self.assertEqual(self.discord.posts, posts)

    def test_retries_when_it_cannot_connect(self):
        with socket.socket() as closed:  # Nothing listens on its port, so connections are refused.
            closed.bind(("127.0.0.1", 0))
            port = closed.getsockname()[1]
        tag = self.publish_notes("Notes")
        for host, problem in (
            (f"127.0.0.1:{port}", "ConnectionRefusedError"),
            ("discord.invalid", "gaierror"),  # No DNS server has names that end in .invalid.
        ):
            with self.subTest(host):
                self.waits_file.write_text("")
                self.webhook = f"http://{host}/api/webhooks/428/secret-token"
                result = self.assert_announcement_fails(tag, problem)
                self.assertEqual(self.waits(), [1, 2, 4, 8])
                self.assertNotIn("may be in the channel", result.stderr)

    def test_retries_a_deletion_after_any_temporary_failure(self):
        tag = self.publish_notes("\n".join(["x" * 1500] * 3))
        for failures, waits, left in (
            (["disconnect", (503, {"Retry-After": "7"}), 429, 500], [1, 7, 4, 8], 0),
            ([500] * 5, [1, 2, 4, 8], 1),
        ):
            with self.subTest(failures):
                self.discord.messages.clear()
                self.waits_file.write_text("")
                self.discord.post_failures = [None, 400]
                self.discord.delete_failures = failures
                self.assert_announcement_fails(tag, "HTTP 400")
                self.assertEqual(self.waits(), waits)
                self.assertEqual(len(self.discord.messages), left)

    def test_a_failed_announcement_deletes_its_messages_so_that_it_can_be_re_run(self):
        self.discord.messages["1"] = {"content": "An earlier message"}
        tag = self.publish_notes("\n".join(["x" * 1500] * 3))
        self.discord.post_failures = [None, None, 400]
        # A deletion is retried too, also when Discord did it but the answer was lost.
        self.discord.delete_failures = [500, None, "deleted, then 500"]
        self.assert_announcement_fails(tag, "HTTP 400")
        self.assertEqual(self.discord.contents(), ["An earlier message"])
        self.discord.post_failures = []
        self.step("announce", tag)
        _, *contents = self.discord.contents()
        self.assertEqual(len(contents), 3)
        self.assertEqual("".join(contents).count("x"), 4500)

    def test_says_which_messages_it_could_not_delete(self):
        tag = self.publish_notes("\n".join(["x" * 1500] * 3))
        self.discord.post_failures = [None, None, 400]
        self.discord.delete_failures = [404]  # Not the answer for a missing message.
        result = self.assert_announcement_fails(tag, "HTTP 400", "by hand")
        (left,) = self.discord.messages
        self.assertIn(left, result.stderr)

    def assert_announcement_fails(self, tag, *messages):
        result = self.run_script("announce", tag)
        for message in messages:
            self.assert_stops(result, message)
        self.assertNotIn("secret-token", result.stdout + result.stderr)
        return result


if __name__ == "__main__":
    unittest.main()
