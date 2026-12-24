#!/usr/bin/env python3
"""The GitHub Release steps of the release workflow. Needs gh, signed in to this repo.

Usage:
  python3 scripts/github_release.py notes <tag> <folder>  write the release notes
  python3 scripts/github_release.py draft <tag> <folder>  save a draft release
  python3 scripts/github_release.py check <tag> <folder>  stop if the site must not be published
  python3 scripts/github_release.py publish <tag>         publish the draft
  python3 scripts/github_release.py announce <tag>        post the published release to Discord

"Re-run failed jobs" does not repeat the jobs that succeeded, even days later. So every step can be
repeated after a failure, and each one except announce looks up the published releases again. Drafts
are never counted as releases. check and publish also look up which release the live site has.
<folder> has the notes in notes.md, the tag that they compare with in previous.txt, and the files to
attach in assets.

announce replaces nothing, so it only looks up its own release, and can also be repeated after a
newer one. It posts to the webhook in the environment variable DISCORD_WEBHOOK_URL.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from discord_webhook import SPACE, Webhook
from packs import PackError
from release import prepare, previous_release


def write_notes(tag: str, folder: Path) -> None:
    released = published_tags()
    (folder / "notes.md").write_text(prepare(tag, released) + "\n", encoding="utf-8")
    previous = previous_release(tag, released) or ""
    (folder / "previous.txt").write_text(previous, encoding="utf-8")


def save_draft(tag: str, folder: Path) -> None:
    # This also protects a published release with this tag from being deleted below.
    previous_release(tag, published_tags())
    # gh would add a second draft, and a draft from a failed attempt can lack files.
    for release in list_releases():
        if release["isDraft"] and release["tagName"] == tag:
            gh("release", "delete", tag, "--yes")
    assets = sorted(str(path) for path in (folder / "assets").iterdir())
    notes = str(folder / "notes.md")
    options = ["--draft", "--verify-tag", "--title", tag, "--notes-file", notes]
    gh("release", "create", tag, *options, *assets)


def check_site(tag: str, folder: Path) -> None:
    """Stop if the site would replace a newer release, or if the notes are out of date.

    Once this site is live, no older version can be published, so the notes stay right.
    """
    previous = check_not_replaced(tag) or ""
    compared = (folder / "previous.txt").read_text(encoding="utf-8")
    if compared != previous:
        raise PackError(
            f"The release notes compare {tag} with {compared or 'no release'}, but the latest "
            f"release is now {previous or 'none'}. Re-run all jobs to write them again."
        )


def check_not_replaced(tag: str) -> str | None:
    """Return the release before this tag. Stop if publishing the tag would replace a newer one.

    The site goes live before its release is published, so the newer one can still be a draft.
    The tag itself may be published already, so that its last steps can be repeated.
    """
    previous = previous_release(tag, [name for name in published_tags() if name != tag])
    live = live_tag()
    if live and live != tag:
        previous_release(tag, [live])
    return previous


def publish_draft(tag: str) -> None:
    check_not_replaced(tag)
    # Without --verify-tag, GitHub would recreate a deleted tag from the newest commit on main.
    gh("release", "edit", tag, "--tag", tag, "--verify-tag", "--draft=false", "--latest")


def announce(tag: str) -> None:
    webhook = Webhook()
    release = json.loads(gh("release", "view", tag, "--json", "isDraft,url,body,assets"))
    if release["isDraft"]:
        raise PackError(f"The release {tag} is still a draft. Publish it before announcing it.")
    downloads = " - ".join(f"[{asset['name']}]({asset['url']})" for asset in release["assets"])
    webhook.post(
        f"# [428 Pack {tag}]({release['url']})\n"
        f"{release['body'].rstrip()}\n\n"
        f"{SPACE}\n"
        f"**Downloads:** {downloads}"
    )


def published_tags() -> list[str]:
    return [release["tagName"] for release in list_releases() if not release["isDraft"]]


def live_tag() -> str | None:
    """The tag that the live site was published from, or None before the first release."""
    deployments = "repos/{owner}/{repo}/deployments"  # gh fills in the owner and the repo.
    # GitHub lists the newest first. The first ones can have failed, or still be running.
    for deployment in json.loads(gh("api", f"{deployments}?environment=github-pages&per_page=100")):
        statuses = json.loads(gh("api", f"{deployments}/{deployment['id']}/statuses?per_page=100"))
        if any(status["state"] == "success" for status in statuses):
            return deployment["ref"]
    return None


def list_releases() -> list[dict]:
    return json.loads(gh("release", "list", "--limit", "1000", "--json", "tagName,isDraft"))


def gh(*arguments: str) -> str:
    result = subprocess.run(["gh", *arguments], capture_output=True, encoding="utf-8")
    if result.returncode != 0:
        command = " ".join(arguments[:2])
        raise PackError(f"gh {command} failed: {result.stderr.strip()}")
    return result.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a GitHub Release step of a release.")
    steps = parser.add_subparsers(dest="step", required=True)
    for name, run in (
        ("notes", write_notes),
        ("draft", save_draft),
        ("check", check_site),
        ("publish", publish_draft),
        ("announce", announce),
    ):
        step = steps.add_parser(name)
        step.set_defaults(run=run)
        step.add_argument("tag", help="the version tag, such as v1.0.0+26.4")
        if run not in (publish_draft, announce):
            step.add_argument("folder", type=Path, help="the folder for the notes and assets")
    arguments = vars(parser.parse_args())
    del arguments["step"]
    run = arguments.pop("run")
    try:
        run(**arguments)
    except PackError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
