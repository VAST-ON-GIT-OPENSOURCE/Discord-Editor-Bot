"""A tiny in-memory Discord that stands in for urllib's urlopen."""
import io
import json
import sys
import urllib.error
from email.parser import BytesParser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TOKEN = "fake-id.fake-time.fake-signature"
BOT, SERVER, OTHER_SERVER = "100000000000000001", "200000000000000001", "200000000000000002"
GENERAL, NEWS, VOICE, WEBHOOK = "300000000000000001", "300000000000000002", "300000000000000003", "400000000000000001"
WEBHOOK_PATH = f"/webhooks/{WEBHOOK}/fake-webhook-key"
WEBHOOK_URL = f"https://discord.com/api{WEBHOOK_PATH}"
CDN = "https://cdn.discordapp.com/attachments/1/2/"
PNG = b"\x89PNG\r\n\x1a\nfake"


class Response(io.BytesIO):
    status = 200


class FakeDiscord:
    def __init__(self, servers=(SERVER,)):
        self.servers = [{"id": item, "name": f"Server {item[-1]}"} for item in servers]
        self.messages = {GENERAL: [], NEWS: []}
        self.requests = []
        self.fail_next = []
        self._next_id = 500000000000000000

    def add(self, channel, author=BOT, **fields):
        self._next_id += 1
        message = {"id": str(self._next_id), "author": {"id": author}, "content": "", "embeds": [], "attachments": [],
                   "timestamp": "2024-01-02T03:04:05+00:00", **fields}
        self.messages[channel] = [message, *self.messages[channel]]
        return message

    def open(self, request, timeout):
        url = urlparse(request.full_url)
        body, files = _parse(request)
        self.requests.append((request.get_method(), request.full_url, dict(request.headers), body, files))
        if url.hostname == "cdn.discordapp.com":
            return Response(PNG)
        if self.fail_next:
            status, payload = self.fail_next.pop(0)
        else:
            status, payload = self._answer(request, url.path.removeprefix("/api/v10"), parse_qs(url.query), body)
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "", {}, io.BytesIO(json.dumps(payload).encode()))
        return Response(json.dumps(payload).encode() if payload is not None else b"")

    def _answer(self, request, path, query, body):
        method = request.get_method()
        if path.startswith("/webhooks/"):
            return self._webhook(method, path, body)
        if request.headers.get("Authorization") != f"Bot {TOKEN}":
            return 401, {"message": "401: Unauthorized"}
        fixed = {"/users/@me": {"id": BOT, "username": "Helper"}, "/applications/@me": {"id": BOT},
                 "/users/@me/guilds": self.servers, f"/guilds/{SERVER}/channels": _channels(),
                 f"/guilds/{OTHER_SERVER}/channels": []}
        if path in fixed:
            return 200, fixed[path]
        parts = path.strip("/").split("/")
        if parts[-1] == "crosspost":
            return 200, None
        return self._message(method, parts[1], parts[3] if len(parts) > 3 else None, query, body)

    def _webhook(self, method, path, body):
        if not path.startswith(WEBHOOK_PATH):
            return 404, {"message": "Unknown Webhook"}
        rest = path.removeprefix(WEBHOOK_PATH).strip("/").split("/")
        if method == "GET" and rest == [""]:
            return 200, {"id": WEBHOOK, "name": "Hook", "channel_id": GENERAL}
        return self._message(method, GENERAL, rest[1] if len(rest) > 1 else None, {}, body)

    def _message(self, method, channel, message_id, query, body):
        stored = self.messages[channel]
        if message_id is None and method == "GET":
            before = int(query.get("before", ["9" * 20])[0])
            return 200, [item for item in stored if int(item["id"]) < before][:100]
        if message_id is None:
            return 200, self.add(channel, **_shown(body))
        found = next((item for item in stored if item["id"] == message_id), None)
        if found is None:
            return 404, {"message": "Unknown Message"}
        if method == "PATCH":
            found.update(_shown(body))
        return 200, found


def _shown(body):
    """Discord turns attachment:// addresses into addresses on its file host."""
    text = json.dumps({key: body[key] for key in ("content", "embeds") if key in body})
    return json.loads(text.replace("attachment://", CDN))


def _channels():
    return [{"id": "600000000000000001", "name": "Main", "type": 4, "position": 0},
            {"id": NEWS, "name": "news", "type": 5, "position": 1, "parent_id": "600000000000000001"},
            {"id": GENERAL, "name": "general", "type": 0, "position": 0, "parent_id": "600000000000000001"},
            {"id": VOICE, "name": "Voice", "type": 2, "position": 0, "parent_id": "600000000000000001"}]


def _parse(request):
    if request.data is None:
        return None, []
    kind = request.headers["Content-type"]
    if kind == "application/json":
        return json.loads(request.data), []
    parts = BytesParser().parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + request.data).get_payload()
    return json.loads(parts[0].get_payload(decode=True)), [part.get_filename() for part in parts[1:]]
