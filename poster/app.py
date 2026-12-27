"""What the page can do, apart from HTTP. Everything but connecting is refused until Discord accepted the login."""
import base64
import re
from typing import Callable

import posts
from connections import BotConnection, WebhookConnection
from discord_api import DiscordClient, DiscordError, is_discord_file

BOT_PREFIX = re.compile(r"^Bot\s+", re.IGNORECASE)
MESSAGE_LINK = re.compile(r"([0-9]{15,21})/?$")


class NotConnected(Exception):
    pass


class PosterApp:
    def __init__(self, client_factory: Callable = DiscordClient):
        self._client_factory = client_factory
        self._connection = None

    def state(self) -> dict:
        connection = self._connection
        if connection is None:
            return {"stage": "disconnected"}
        if not connection.ready:
            return {"stage": "choose-server", "servers": connection.servers(), **connection.describe()}
        return {"stage": "connected", "channels": connection.channels(), **connection.describe()}

    def connect(self, payload: dict) -> dict:
        """Asks Discord whether the login works; a failed try leaves the tool disconnected."""
        self._connection = None
        secret = payload.get("secret")
        if not isinstance(secret, str) or not secret.strip():
            raise posts.DraftError("Please enter a bot token or a webhook URL.")
        secret = secret.strip()
        if payload.get("method") == "webhook":
            connection = WebhookConnection(secret, self._client_factory(None))
        elif payload.get("method") == "bot":
            connection = BotConnection(self._client_factory(BOT_PREFIX.sub("", secret)))
            servers = connection.servers()
            if len(servers) == 1:
                connection.choose_server(servers[0]["id"])
        else:
            raise posts.DraftError("Please choose bot or webhook.")
        self._connection = connection
        return self.state()

    def choose_server(self, payload: dict) -> dict:
        connection = self._connection
        if not isinstance(connection, BotConnection):
            raise NotConnected()
        connection.choose_server(payload.get("id"))
        return self.state()

    def disconnect(self, _payload: dict) -> dict:
        self._connection = None
        return self.state()

    def entries(self, query: dict) -> dict:
        found, older = self._ready().entries(query.get("channel", ""), query.get("before"))
        return {"entries": [posts.summary(message) for message in found], "older": older}

    def entry(self, query: dict) -> dict:
        """`id` is a message ID or a message link."""
        connection = self._ready()
        match = MESSAGE_LINK.search(query.get("id", "").strip())
        if not match:
            raise posts.DraftError("Please paste a message link or a message ID.")
        message = connection.message(query.get("channel", ""), match[1])
        if not posts.is_editable(message):
            raise posts.DraftError("Discord does not allow editing this kind of message.")
        view = posts.editor_view(message)
        url = view.pop("image_url")
        return {**view, "image": self._image(connection, url)}

    def save(self, payload: dict) -> dict:
        connection = self._ready()
        draft, channel = posts.parse_draft(payload.get("draft")), payload.get("channel", "")
        if payload.get("edit"):
            message = connection.message(channel, payload["edit"])
            body, files = posts.edited_message(draft, message, connection.download)
            return {"id": connection.update(channel, message["id"], body, files)["id"], "note": ""}
        body, files = posts.new_message(draft)
        created = connection.create(channel, body, files)
        note = self._publish(connection, channel, created["id"]) if payload.get("publish") else ""
        return {"id": created["id"], "note": note}

    def _ready(self):
        connection = self._connection
        if connection is None or not connection.ready:
            raise NotConnected()
        return connection

    @staticmethod
    def _publish(connection, channel: str, message_id: str) -> str:
        """The post is already out, so a failed publish is a note, not an error that invites posting again."""
        try:
            connection.publish(channel, message_id)
        except (DiscordError, posts.DraftError) as err:
            return f"It was not published to following servers: {err}"
        return ""

    @staticmethod
    def _image(connection, url):
        if not url:
            return None
        if not is_discord_file(url):
            return {"url": url}
        data = base64.b64encode(connection.download(url)).decode("ascii")
        return {"url": f"data:{posts.content_type(posts.file_name(url))};base64,{data}"}
