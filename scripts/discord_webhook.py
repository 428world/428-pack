"""Posts text to a Discord channel through a webhook.

Whoever has the URL of a webhook can post to its channel, so no error contains it.
"""

import json
import os
import re
import urllib.request

from packs import PackError

# Discord can reject the default one of urllib.
USER_AGENT = "release-announcer/1.0"
SUPPRESS_EMBEDS = 1 << 2
MESSAGE_LIMIT = 2000  # Characters.
TIMEOUT = 10  # Seconds.


class Webhook:
    """The webhook in the environment variable DISCORD_WEBHOOK_URL."""

    def __init__(self):
        url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
        if not url:
            raise PackError("DISCORD_WEBHOOK_URL is missing or empty. Set it to the webhook's URL.")
        # The errors of urllib can contain a URL that it does not understand.
        if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:[0-9]+)?/[A-Za-z0-9/._-]+", url):
            raise PackError("DISCORD_WEBHOOK_URL is not the URL of a webhook.")
        self.url = url

    def post(self, text: str) -> None:
        """Post the text without mentions or link previews, as several messages if it is long."""
        for content in divide(text):
            self._send(content)

    def _send(self, content: str) -> str:
        """Post one message and return its ID."""
        message = {
            "content": content,
            "allowed_mentions": {"parse": []},
            "flags": SUPPRESS_EMBEDS,
        }
        # Without wait, Discord neither confirms the message nor returns its ID.
        return json.loads(self._request("POST", "?wait=true", message))["id"]

    def _request(self, method: str, path: str, body: dict | None = None) -> bytes:
        request = urllib.request.Request(
            self.url + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()


def divide(text: str) -> list[str]:
    """Divide the text into messages between lines, or inside a line that is too long for one."""
    messages = []
    message = ""
    for line in text.split("\n"):
        longer = f"{message}\n{line}" if message else line
        if len(longer) <= MESSAGE_LIMIT:
            message = longer
            continue
        messages.append(message)
        while len(line) > MESSAGE_LIMIT:
            messages.append(line[:MESSAGE_LIMIT])
            line = line[MESSAGE_LIMIT:]
        message = line
    # Discord rejects a message without visible text.
    return [message for message in [*messages, message] if message.strip()]
