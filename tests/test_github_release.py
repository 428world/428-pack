"""Runs scripts/github_release.py in the order that the release workflow does.

Only gh is replaced. The replacement keeps releases in a file and behaves like gh 2 does: several
drafts can have one tag, published releases cannot, and view, edit and delete find either kind.
It keeps the deployments of the site in a second file. GitHub lists the newest deployment first, and
the newest state of each first. A successful one becomes inactive when a newer one succeeds.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

GH = '''#!{python}
import json, os, pathlib, sys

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
    if path.startswith("repos/{{owner}}/{{repo}}/deployments?environment=github-pages"):
        listed = [{{"id": i, "ref": d["ref"]}} for i, d in enumerate(deployments)]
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
        for name in (f"428-client-{tag[1:]}.mrpack", "428-client-prism.zip"):
            (folder / "assets" / name).touch()
        return str(folder)

    def build_folder(self, tag):
        """The folder that the build job left, which a later job downloads."""
        return str(self.folder / f"build-{tag}")

    def deploy(self, tag, state="success"):
        """The publish-site job, which checks the tag while its own deployment is in progress."""
        earlier = json.loads(self.deployments.read_text())
        running = {"ref": tag, "states": ["in_progress"]}
        self.deployments.write_text(json.dumps([*earlier, running]))
        self.step("check", tag, self.build_folder(tag))
        if state == "success":
            for deployment in earlier:
                if deployment["states"][0] == "success":
                    deployment["states"].insert(0, "inactive")
        running["states"].insert(0, state)
        self.deployments.write_text(json.dumps([*earlier, running]))

    def release(self, tag):
        self.step("draft", tag, self.build(tag))
        self.deploy(tag)
        self.step("publish", tag)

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
            draft["assets"], ["428-client-1.0.0+26.4.mrpack", "428-client-prism.zip"]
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


if __name__ == "__main__":
    unittest.main()
