"""Posts text to a Discord channel through a webhook.

Whoever has the URL of a webhook can post to its channel, so no error contains it. This uses urllib,
not curl like tools.py, because other programs can see the arguments of curl.
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from http.client import HTTPException

from packs import PackError

API_VERSION = "v10"
# Discord can reject the default one of urllib.
USER_AGENT = "release-announcer/1.0"
SUPPRESS_EMBEDS = 1 << 2
MESSAGE_LIMIT = 2000  # Characters.
TIMEOUT_SECONDS = 10
# A line with only a zero-width space. Discord trims blank lines at the start of a message, and
# shows little space after a list.
SPACE = "\u200b"
ATTEMPTS = 5
LONGEST_WAIT_SECONDS = 60


class UnknownMessage(PackError):
    """The message does not exist."""


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """Makes a redirect an error. urllib would follow it with a GET, which posts nothing."""

    def redirect_request(self, *args):
        return None


class Webhook:
    """The webhook in the environment variable DISCORD_WEBHOOK_URL."""

    def __init__(self):
        url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
        if not url:
            raise PackError("DISCORD_WEBHOOK_URL is missing or empty. Set it to the webhook's URL.")
        # The errors of urllib can contain a URL that it does not understand.
        label = "[A-Za-z0-9-]{1,63}"  # A part of the host. Python cannot encode other lengths.
        parts = re.fullmatch(
            rf"(https?://{label}(?:\.{label})*(?::[0-9]+)?/api)"
            r"(?:/v[0-9]+)?(/webhooks/[0-9]+/[\w-]+)",
            url,
            re.ASCII,
        )
        if not parts:
            raise PackError("DISCORD_WEBHOOK_URL is not the URL of a webhook.")
        # Discord shows the URL without a version, which means v6. That one gives Retry-After in
        # milliseconds.
        self.url = f"{parts[1]}/{API_VERSION}{parts[2]}"
        self.opener = urllib.request.build_opener(NoRedirects)

    def post(self, text: str) -> None:
        """Post the text without mentions or link previews, as several messages if it is long.

        If a message fails, delete the ones before it, so that posting again leaves no duplicates.
        """
        sent_ids = []
        try:
            for content in divide(text):
                sent_ids.append(self._send(content))
        except PackError as error:
            left = [message_id for message_id in sent_ids if not self._delete(message_id)]
            if left:
                raise PackError(
                    f"{error} These messages could not be deleted, so delete them by hand before "
                    f"trying again. Their IDs: {', '.join(left)}"
                ) from error
            raise

    def _send(self, content: str) -> str:
        """Post one message and return its ID."""
        payload = {
            "content": content,
            "allowed_mentions": {"parse": []},
            "flags": SUPPRESS_EMBEDS,
        }
        # Without wait, Discord neither confirms the message nor returns its ID.
        answer = self._request("POST", "?wait=true", payload)
        try:
            return json.loads(answer)["id"]
        except (KeyError, TypeError, ValueError) as error:
            raise PackError(
                "Discord did not confirm a message, so check if it is in the channel."
            ) from error

    def _delete(self, message_id: str) -> bool:
        """Delete a message. Return whether it is gone."""
        try:
            self._request("DELETE", f"/messages/{message_id}")
        except UnknownMessage:
            pass  # An earlier attempt deleted it, but the answer was lost.
        except PackError:
            return False
        return True

    def _request(self, method: str, path: str, body: dict | None = None) -> bytes:
        request = urllib.request.Request(
            self.url + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method=method,
        )
        for attempt in range(1, ATTEMPTS + 1):
            wait = 2 ** (attempt - 1)
            try:
                with self.opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                    return response.read()
            except urllib.error.HTTPError as error:
                problem = f"Discord answered with HTTP {error.code}"
                if error.code != 429 and error.code < 500:
                    kind = UnknownMessage if is_unknown_message(error) else PackError
                    raise kind(f"{problem}.") from error
                wait = retry_after(error) or wait
            except (OSError, HTTPException) as error:
                # Only the kind of error, because the rest can contain the URL.
                reason = getattr(error, "reason", error)
                reason = reason if isinstance(reason, str) else type(reason).__name__
                problem = f"Discord could not be reached ({reason})"
            if wait > LONGEST_WAIT_SECONDS:
                raise PackError(f"{problem} and asked to wait {wait:g} seconds.")
            if attempt < ATTEMPTS:
                time.sleep(wait)
        raise PackError(f"{problem}, {ATTEMPTS} times.")


def is_unknown_message(error: urllib.error.HTTPError) -> bool:
    """Whether a message is missing. A missing webhook has the same HTTP status."""
    try:
        return json.loads(error.read())["code"] == 10008
    except (OSError, HTTPException, KeyError, TypeError, ValueError):
        return False


def retry_after(error: urllib.error.HTTPError) -> float | None:
    """The seconds that Discord asks to wait, if it does."""
    try:
        wait = float(error.headers["Retry-After"])
    except (TypeError, ValueError):
        return None
    return wait if wait > 0 else None


def divide(text: str) -> list[str]:
    """Divide the text into messages between lines, or inside a line that is too long for one.

    A line with only SPACE stays with the line below it.
    """
    contents = []
    content = ""
    for line in re.split(f"(?<!^{SPACE})\n", text, flags=re.MULTILINE):
        longer = f"{content}\n{line}" if content else line
        if len(longer) <= MESSAGE_LIMIT:
            content = longer
            continue
        contents.append(content)
        while len(line) > MESSAGE_LIMIT:
            contents.append(line[:MESSAGE_LIMIT])
            line = line[MESSAGE_LIMIT:]
        content = line
    # Discord rejects a message without visible text.
    return [content for content in [*contents, content] if content.strip()]
