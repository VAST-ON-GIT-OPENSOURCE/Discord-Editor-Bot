import base64
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from fake_discord import (CDN, GENERAL, NEWS, OTHER_SERVER, PNG, SERVER, TOKEN, VOICE, WEBHOOK_URL, FakeDiscord)

from app import NotConnected, EditorApp
from discord_api import DiscordClient, DiscordError
from posts import DraftError

IMAGE = {"data": base64.b64encode(PNG).decode()}
STRANGER = "100000000000000009"


def draft(**changes):
    return {"title": "Hello", "body": "World", "color": 255, "image": None, **changes}


def app_for(discord):
    return EditorApp(lambda token: DiscordClient(token, discord.open, sleep=lambda seconds: None))


class ConnectTest(unittest.TestCase):
    def setUp(self):
        self.discord = FakeDiscord()
        self.app = app_for(self.discord)

    def test_starts_disconnected_and_refuses_the_editor(self):
        self.assertEqual(self.app.state(), {"stage": "disconnected"})
        for call in (self.app.entries, self.app.entry, self.app.save, self.app.choose_server):
            with self.assertRaises(NotConnected):
                call({"channel": GENERAL, "draft": draft()})
        self.assertEqual(self.discord.requests, [])

    def test_bot_on_one_server_is_connected_at_once(self):
        state = self.app.connect({"method": "bot", "secret": f"  Bot {TOKEN} "})
        self.assertEqual((state["stage"], state["name"], state["server"]), ("connected", "Helper", "Server 1"))
        self.assertEqual([item["name"] for item in state["channels"]], ["general", "news", "Voice"])
        self.assertEqual([item["postable"] for item in state["channels"]], [True, True, False])

    def test_state_never_contains_the_secret(self):
        self.assertNotIn(TOKEN, str(self.app.connect({"method": "bot", "secret": TOKEN})))
        self.assertNotIn("fake-webhook-key", str(self.app.connect({"method": "webhook", "secret": WEBHOOK_URL})))

    def test_rejected_login_stays_disconnected(self):
        for method, secret in (("bot", "a.b.c"), ("bot", "nonsense"), ("webhook", WEBHOOK_URL.replace("fake", "wrong"))):
            with self.assertRaises(DiscordError):
                self.app.connect({"method": method, "secret": secret})
            self.assertEqual(self.app.state(), {"stage": "disconnected"})

    def test_missing_input(self):
        for payload in ({}, {"method": "bot", "secret": " "}, {"method": "other", "secret": "x"}):
            with self.assertRaises(DraftError):
                self.app.connect(payload)

    def test_several_servers_need_a_choice_before_the_editor_opens(self):
        app = app_for(FakeDiscord(servers=(SERVER, OTHER_SERVER)))
        state = app.connect({"method": "bot", "secret": TOKEN})
        self.assertEqual((state["stage"], len(state["servers"])), ("choose-server", 2))
        with self.assertRaises(NotConnected):
            app.entries({"channel": GENERAL})
        with self.assertRaises(DraftError):
            app.choose_server({"id": "200000000000000009"})
        self.assertEqual(app.choose_server({"id": SERVER})["stage"], "connected")

    def test_bot_without_server_gets_an_invite(self):
        state = app_for(FakeDiscord(servers=())).connect({"method": "bot", "secret": TOKEN})
        self.assertEqual((state["stage"], state["servers"]), ("choose-server", []))
        self.assertIn("scope=bot", state["invite"])

    def test_foreign_webhook_addresses_are_never_called(self):
        for url in ("https://evil.example/api/webhooks/400000000000000001/key", "http://discord.com/api/webhooks/1/k",
                    "https://discord.com@evil.example/api/webhooks/400000000000000001/key", "x"):
            with self.assertRaises(DraftError):
                self.app.connect({"method": "webhook", "secret": url})
        self.assertEqual(self.discord.requests, [])

    def test_disconnect_forgets_the_login(self):
        self.app.connect({"method": "bot", "secret": TOKEN})
        self.assertEqual(self.app.disconnect({}), {"stage": "disconnected"})
        with self.assertRaises(NotConnected):
            self.app.entries({"channel": GENERAL})


class BotEditorTest(unittest.TestCase):
    def setUp(self):
        self.discord = FakeDiscord()
        self.app = app_for(self.discord)
        self.app.connect({"method": "bot", "secret": TOKEN})

    def save(self, **payload):
        return self.app.save({"channel": GENERAL, "draft": draft(), **payload})

    def test_new_post_with_image(self):
        self.save(draft=draft(image=IMAGE))
        _, _, _, body, files = self.discord.requests[-1]
        self.assertEqual(files, ["0-image.png"])
        self.assertEqual(body["embeds"], [{"title": "Hello", "description": "World", "color": 255,
                                          "image": {"url": "attachment://0-image.png"}}])
        self.assertEqual(body["allowed_mentions"], {"parse": []})

    def test_list_holds_only_own_messages(self):
        self.save()
        self.discord.add(GENERAL, author=STRANGER, content="someone else")
        self.assertEqual([item["label"] for item in self.app.entries({"channel": GENERAL})["entries"]], ["Hello"])

    def test_long_channels_are_searched_in_steps(self):
        self.discord.add(GENERAL, content="oldest")
        for _ in range(600):
            self.discord.add(GENERAL, author=STRANGER)
        first = self.app.entries({"channel": GENERAL})
        self.assertEqual(first["entries"], [])
        second = self.app.entries({"channel": GENERAL, "before": first["older"]})
        self.assertEqual(([item["label"] for item in second["entries"]], second["older"]), (["oldest"], None))

    def test_edit_keeps_image_color_and_other_embeds(self):
        message = self.discord.add(GENERAL, embeds=[
            {"type": "rich", "image": {"url": CDN + "banner.png", "width": 5}},
            {"type": "rich", "title": "Old", "color": 7, "image": {"url": CDN + "pic.png?ex=1"}, "footer": {"text": "f"}}])
        self.save(edit=message["id"], draft=draft(color=None, image="keep"))
        method, _, _, body, files = self.discord.requests[-1]
        self.assertEqual((method, files), ("PATCH", ["0-banner.png", "1-pic.png"]))
        self.assertEqual(body["embeds"], [
            {"image": {"url": "attachment://0-banner.png"}},
            {"title": "Hello", "description": "World", "color": 7, "image": {"url": "attachment://1-pic.png"},
             "footer": {"text": "f"}}])

    def test_repeated_edits_do_not_grow_the_file_name(self):
        message = self.discord.add(GENERAL, embeds=[{"type": "rich", "title": "Old", "image": {"url": CDN + "pic.png"}}])
        for _ in range(3):
            self.save(edit=message["id"], draft=draft(image="keep"))
        self.assertEqual(self.discord.requests[-1][4], ["0-pic.png"])

    def test_edit_keeps_loose_files(self):
        message = self.discord.add(GENERAL, embeds=[{"type": "rich", "title": "Old"}],
                                   attachments=[{"id": "700000000000000001", "filename": "notes.txt"}])
        self.save(edit=message["id"], draft=draft(image="keep"))
        self.assertEqual(self.discord.requests[-1][3]["attachments"], [{"id": "700000000000000001"}])

    def test_downloads_do_not_carry_the_token(self):
        message = self.discord.add(GENERAL, embeds=[{"type": "rich", "title": "Old", "image": {"url": CDN + "pic.png"}}])
        image = self.app.entry({"channel": GENERAL, "id": message["id"]})["image"]
        self.assertTrue(image["url"].startswith("data:image/png"))
        self.assertNotIn("Authorization", self.discord.requests[-1][2])

    def test_edit_can_remove_or_replace_the_image(self):
        message = self.discord.add(GENERAL, embeds=[{"type": "rich", "title": "Old", "image": {"url": CDN + "pic.png"}}])
        self.save(edit=message["id"], draft=draft(image=IMAGE))
        self.assertEqual(self.discord.requests[-1][4], ["0-image.png"])
        self.save(edit=message["id"], draft=draft(image=None))
        self.assertEqual(self.discord.requests[-1][3]["attachments"], [])
        self.assertNotIn("image", self.discord.requests[-1][3]["embeds"][0])

    def test_plain_message_stays_plain(self):
        message = self.discord.add(GENERAL, content="old", embeds=[{"type": "link", "title": "preview"}])
        self.assertEqual(self.app.entry({"channel": GENERAL, "id": message["id"]})["style"], "plain")
        plain = draft(title="", body="new", color=None, image="keep")
        self.save(edit=message["id"], draft=plain)
        self.assertEqual(self.discord.requests[-1][3], {"content": "new", "allowed_mentions": {"parse": []}})
        for bad in ({**plain, "body": ""}, {**plain, "body": "x" * 2001}, {**plain, "title": "T"}):
            with self.assertRaises(DraftError):
                self.save(edit=message["id"], draft=bad)

    def test_refuses_what_discord_cannot_edit(self):
        foreign = self.discord.add(GENERAL, author=STRANGER)
        poll = self.discord.add(GENERAL, poll={"question": {}})
        for message in (foreign, poll):
            with self.assertRaises(DraftError):
                self.save(edit=message["id"])
            with self.assertRaises(DraftError):
                self.app.entry({"channel": GENERAL, "id": message["id"]})

    def test_rejects_bad_drafts(self):
        for bad in (None, draft(title="", body=""), draft(title="x" * 257), draft(body="x" * 4097), draft(color=-1),
                    draft(color="red"), draft(title=5), draft(image={"data": "%"}), draft(image="keep"),
                    draft(image={"data": base64.b64encode(b"text").decode()})):
            with self.assertRaises(DraftError):
                self.save(draft=bad)
        self.assertEqual(self.discord.messages[GENERAL], [])

    def test_only_known_text_channels(self):
        for channel in (VOICE, "../users/@me", "300000000000000099", None):
            with self.assertRaises(DraftError):
                self.save(channel=channel)

    def test_only_plain_message_ids(self):
        calls = len(self.discord.requests)
        for message_id in ("500000000000000001\n", "\u0665" * 18, "../../x", 5):
            with self.assertRaises(DraftError):
                self.save(edit=message_id)
        self.assertEqual(len(self.discord.requests), calls)

    def test_publish_only_when_asked(self):
        self.save(channel=NEWS)
        self.assertFalse(self.discord.requests[-1][1].endswith("/crosspost"))
        self.save(channel=NEWS, publish=True)
        self.assertTrue(self.discord.requests[-1][1].endswith("/crosspost"))

    def test_failed_publish_still_reports_the_post(self):
        result = self.save(publish=True)
        self.assertIn("not published", result["note"])
        self.assertEqual(len(self.discord.messages[GENERAL]), 1)


class WebhookEditorTest(unittest.TestCase):
    def setUp(self):
        self.discord = FakeDiscord()
        self.app = app_for(self.discord)
        self.channel = self.app.connect({"method": "webhook", "secret": WEBHOOK_URL})["channels"][0]["id"]

    def test_post_list_and_edit(self):
        created = self.app.save({"channel": self.channel, "draft": draft()})
        self.app.save({"channel": self.channel, "draft": draft(title="New"), "edit": created["id"]})
        self.assertEqual([item["label"] for item in self.app.entries({"channel": self.channel})["entries"]], ["New"])

    def test_older_post_opens_by_link(self):
        message = self.discord.add(GENERAL, embeds=[{"type": "rich", "title": "Old"}])
        link = f"https://discord.com/channels/{SERVER}/{GENERAL}/{message['id']}"
        self.assertEqual(self.app.entry({"channel": self.channel, "id": link})["title"], "Old")
        with self.assertRaises(DraftError):
            self.app.entry({"channel": self.channel, "id": "no link"})

    def test_errors_do_not_leak_the_webhook_key(self):
        with self.assertRaises(DiscordError) as caught:
            self.app.entry({"channel": self.channel, "id": "500000000000000099"})
        self.assertNotIn("fake-webhook-key", str(caught.exception))


class ClientTest(unittest.TestCase):
    def test_waits_out_a_rate_limit(self):
        discord, waits = FakeDiscord(), []
        discord.fail_next = [(429, {"retry_after": 2})]
        DiscordClient(TOKEN, discord.open, waits.append).request("GET", "/users/@me")
        self.assertEqual(waits, [2.0])

    def test_network_error_is_not_retried(self):
        calls = []

        def broken(request, timeout):
            calls.append(request)
            raise OSError("offline")

        with self.assertRaises(DiscordError):
            DiscordClient(TOKEN, broken).request("POST", "/channels/1/messages", {})
        self.assertEqual(len(calls), 1)

    def test_login_is_not_carried_along_a_redirect(self):
        seen = []

        class Redirecting(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Redirecting)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch("discord_api.API_BASE", f"http://127.0.0.1:{server.server_address[1]}"):
            with self.assertRaises(DiscordError):
                DiscordClient(TOKEN).request("GET", "/start")
        self.assertEqual(seen, ["/start"])

    def test_downloads_only_from_discord(self):
        for url in ("https://evil.example/attachments/a.png", "http://cdn.discordapp.com/attachments/a.png", "file:///etc"):
            with self.assertRaises(DiscordError):
                DiscordClient(TOKEN, FakeDiscord().open).download(url)


if __name__ == "__main__":
    unittest.main()
