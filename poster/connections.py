"""The two ways to reach Discord: a bot (every channel of one server) or a webhook (one channel).

Both offer the same calls to the app. Credentials live in these objects only, so they are gone when the tool closes.
"""
import re
from typing import Optional
from urllib.parse import urlparse

from discord_api import DiscordClient, DiscordError
from posts import DraftError

TEXT, VOICE, CATEGORY, ANNOUNCEMENT, FORUM = 0, 2, 4, 5, 15
POSTABLE = (TEXT, ANNOUNCEMENT)
LINKABLE = (TEXT, VOICE, ANNOUNCEMENT, FORUM)
PAGE = 100
PAGES_PER_CALL = 5
# View channels, send messages, embed links, attach files, read message history
BOT_PERMISSIONS = 1 << 10 | 1 << 11 | 1 << 14 | 1 << 15 | 1 << 16
SNOWFLAKE = re.compile(r"[0-9]{15,21}")
WEBHOOK_HOSTS = ("discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com")
WEBHOOK_PATH = re.compile(r"/api(?:/v[0-9]+)?/webhooks/([0-9]{15,21})/([A-Za-z0-9_-]+)/?")


def checked_id(value) -> str:
    if not isinstance(value, str) or not SNOWFLAKE.fullmatch(value):
        raise DraftError("Unknown channel, server or post.")
    return value


class BotConnection:
    kind = "bot"

    def __init__(self, client: DiscordClient):
        self._client = client
        self._me = client.request("GET", "/users/@me")
        self._application = client.request("GET", "/applications/@me")["id"]
        self._server = None
        self._channels = []

    @property
    def ready(self) -> bool:
        return self._server is not None

    def servers(self) -> list:
        found = self._client.request("GET", "/users/@me/guilds")
        return [{"id": server["id"], "name": server["name"]} for server in found]

    def choose_server(self, server_id: str) -> None:
        server = next((item for item in self.servers() if item["id"] == checked_id(server_id)), None)
        if server is None:
            raise DraftError("The bot is not on this server.")
        self._channels = _channel_list(self._client.request("GET", f"/guilds/{server['id']}/channels"))
        self._server = server

    def describe(self) -> dict:
        return {"kind": self.kind, "name": self._me["username"], "server": self._server and self._server["name"],
                "invite": f"https://discord.com/oauth2/authorize?client_id={self._application}"
                          f"&scope=bot&permissions={BOT_PERMISSIONS}"}

    def channels(self) -> list:
        return self._channels

    def entries(self, channel: str, before: Optional[str]) -> tuple:
        """The bot's own messages, newest first, and where to go on searching (None at the channel's start)."""
        self._postable(channel)
        own = []
        for _ in range(PAGES_PER_CALL):
            cursor = f"&before={checked_id(before)}" if before else ""
            page = self._client.request("GET", f"/channels/{channel}/messages?limit={PAGE}{cursor}")
            own += [message for message in page if self._is_own(message)]
            if len(page) < PAGE:
                return own, None
            before = page[-1]["id"]
        return own, before

    def message(self, channel: str, message_id: str) -> dict:
        self._postable(channel)
        message = self._client.request("GET", f"/channels/{channel}/messages/{checked_id(message_id)}")
        if not self._is_own(message):
            raise DraftError("Discord only lets a bot edit its own messages.")
        return message

    def create(self, channel: str, body: dict, files: tuple) -> dict:
        self._postable(channel)
        return self._client.request("POST", f"/channels/{channel}/messages", body, files)

    def update(self, channel: str, message_id: str, body: dict, files: tuple) -> dict:
        self._postable(channel)
        return self._client.request("PATCH", f"/channels/{channel}/messages/{checked_id(message_id)}", body, files)

    def publish(self, channel: str, message_id: str) -> None:
        """Sends an announcement to the servers that follow the channel."""
        if self._postable(channel)["type"] != "announcement":
            raise DraftError("Only announcement channels can publish to other servers.")
        self._client.request("POST", f"/channels/{channel}/messages/{checked_id(message_id)}/crosspost")

    def download(self, url: str) -> bytes:
        return self._client.download(url)

    def _is_own(self, message: dict) -> bool:
        return message["author"]["id"] == self._me["id"] and not message.get("webhook_id")

    def _postable(self, channel: str) -> dict:
        found = next((item for item in self._channels if item["id"] == channel and item["postable"]), None)
        if found is None:
            raise DraftError("Please choose a text or announcement channel.")
        return found


class WebhookConnection:
    """Discord cannot list a webhook's messages, so the list holds those of this session; older ones open by link."""
    kind = "webhook"
    ready = True

    def __init__(self, url: str, client: DiscordClient):
        self._path = _webhook_path(url)
        self._client = client
        info = client.request("GET", self._path)
        self._name = info.get("name") or "Webhook"
        self._channel = info["channel_id"]
        self._seen = {}

    def describe(self) -> dict:
        return {"kind": self.kind, "name": self._name, "server": None, "invite": None}

    def channels(self) -> list:
        return [{"id": self._channel, "name": "webhook channel", "type": "text", "category": "", "postable": True}]

    def entries(self, channel: str, before: Optional[str]) -> tuple:
        return sorted(self._seen.values(), key=lambda message: int(message["id"]), reverse=True), None

    def message(self, channel: str, message_id: str) -> dict:
        return self._remember(self._client.request("GET", f"{self._path}/messages/{checked_id(message_id)}"))

    def create(self, channel: str, body: dict, files: tuple) -> dict:
        return self._remember(self._client.request("POST", f"{self._path}?wait=true", body, files))

    def update(self, channel: str, message_id: str, body: dict, files: tuple) -> dict:
        path = f"{self._path}/messages/{checked_id(message_id)}"
        return self._remember(self._client.request("PATCH", path, body, files))

    def publish(self, channel: str, message_id: str) -> None:
        raise DraftError("Publishing to other servers needs a bot connection.")

    def download(self, url: str) -> bytes:
        return self._client.download(url)

    def _remember(self, message: dict) -> dict:
        self._seen = {**self._seen, message["id"]: message}
        return message


def _webhook_path(url: str) -> str:
    """Rebuilt from its checked parts: the tool never calls an address someone pasted."""
    parsed = urlparse(url)
    match = WEBHOOK_PATH.fullmatch(parsed.path)
    if parsed.scheme != "https" or parsed.netloc not in WEBHOOK_HOSTS or not match:
        raise DraftError("This is not a Discord webhook URL (https://discord.com/api/webhooks/…).")
    return f"/webhooks/{match[1]}/{match[2]}"


def _channel_list(channels: list) -> list:
    categories = {item["id"]: item for item in channels if item["type"] == CATEGORY}

    def order(channel: dict) -> tuple:
        parent = categories.get(channel.get("parent_id"))
        return parent["position"] if parent else -1, channel["type"] == VOICE, channel.get("position", 0)

    return [{"id": item["id"], "name": item["name"],
             "type": "announcement" if item["type"] == ANNOUNCEMENT else "text",
             "category": categories.get(item.get("parent_id"), {}).get("name", ""), "postable": item["type"] in POSTABLE}
            for item in sorted(channels, key=order) if item["type"] in LINKABLE]
