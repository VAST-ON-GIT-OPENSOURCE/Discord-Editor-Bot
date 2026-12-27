"""Small Discord REST client (standard library only).

Errors never contain the request path: a webhook's path holds its secret token.
"""
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from multipart import encode

API_BASE = "https://discord.com/api/v10"
USER_AGENT = "DiscordBot (https://localhost, 1.0)"
TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
ATTACHMENT_HOSTS = ("cdn.discordapp.com", "media.discordapp.net")
ATTACHMENT_LIMIT = 25 * 1024 * 1024
MAX_ATTEMPTS = 3
TIMEOUT_S = 30
MAX_WAIT_S = 20.0
NETWORK_ERROR = 0
FRIENDLY = {
    401: "Discord does not accept these credentials. Copy the token or webhook URL again.",
    403: "The bot is not allowed to do that here. Check its permissions for this channel.",
    404: "Discord cannot find that. It may have been deleted.",
    413: "The upload is too large for this server.",
    429: "Discord is rate limiting. Wait a moment and try again.",
}


class DiscordError(RuntimeError):
    """Discord refused a call. The text is safe to show on the page."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the login along to wherever a redirect points."""

    def redirect_request(self, *args):
        return None


_open_directly = urllib.request.build_opener(_NoRedirect).open


class DiscordClient:
    """token None: calls go out without a login, as webhook calls do."""

    def __init__(self, token: Optional[str] = None, opener: Callable = _open_directly,
                 sleep: Callable = time.sleep):
        if token is not None and not TOKEN_SHAPE.fullmatch(token):
            raise DiscordError(401, "This does not look like a bot token (three parts separated by dots).")
        self._token = token
        self._open = opener
        self._sleep = sleep

    def request(self, method: str, path: str, body: Any = None, files: tuple = ()) -> Any:
        """files are (filename, bytes, content type). Only rate-limited calls are repeated: after a network error
        Discord may already have created the message."""
        for _ in range(MAX_ATTEMPTS):
            status, payload = self._send(method, path, body, files)
            if status != 429:
                break
            wait = _retry_after(payload)
            if wait > MAX_WAIT_S:
                break
            self._sleep(wait)
        if status == NETWORK_ERROR:
            raise DiscordError(status, "No connection to Discord. Check your internet connection.")
        if status >= 300:
            raise DiscordError(status, _explain(status, payload))
        return payload

    def download(self, url: str) -> bytes:
        """An image of an existing post. Only Discord's own file hosts, and without the token."""
        if not is_discord_file(url):
            raise DiscordError(400, "Only images stored on Discord can be loaded.")
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with self._open(request, timeout=TIMEOUT_S) as response:
                data = response.read(ATTACHMENT_LIMIT + 1)
        except OSError as err:
            raise DiscordError(502, "The image of this post could not be loaded from Discord.") from err
        if len(data) > ATTACHMENT_LIMIT:
            raise DiscordError(413, "The image of this post is too large to load.")
        return data

    def _send(self, method: str, path: str, body: Any, files: tuple) -> tuple:
        headers = {"User-Agent": USER_AGENT}
        if self._token:
            headers = {**headers, "Authorization": f"Bot {self._token}"}
        data = None
        if files:
            data, content_type = encode(body or {}, list(files))
            headers = {**headers, "Content-Type": content_type}
        elif body is not None:
            data, headers = json.dumps(body).encode("utf-8"), {**headers, "Content-Type": "application/json"}
        request = urllib.request.Request(API_BASE + path, data=data, method=method, headers=headers)
        try:
            with self._open(request, timeout=TIMEOUT_S) as response:
                return response.status, _decode(response.read())
        except urllib.error.HTTPError as err:
            with err:
                return err.code, _decode(err.read())
        except OSError:
            return NETWORK_ERROR, None


def is_discord_file(url: Any) -> bool:
    parsed = urlparse(url) if isinstance(url, str) else None
    return bool(parsed and parsed.scheme == "https" and parsed.hostname in ATTACHMENT_HOSTS
                and "attachments/" in parsed.path)


def _retry_after(payload: Any) -> float:
    try:
        return float(payload["retry_after"])
    except (KeyError, TypeError, ValueError):
        return 1.0


def _explain(status: int, payload: Any) -> str:
    detail = payload.get("message") if isinstance(payload, dict) else None
    hint = FRIENDLY.get(status) or f"Discord reports an error ({status})."
    return f"{hint} (Discord: {detail})" if detail else hint


def _decode(raw: bytes) -> Any:
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None
