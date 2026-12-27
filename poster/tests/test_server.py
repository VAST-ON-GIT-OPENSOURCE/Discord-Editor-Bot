import http.client
import json
import threading
import unittest

from fake_discord import GENERAL, TOKEN, FakeDiscord

from app import PosterApp
from discord_api import DiscordClient
from server import STATIC, create_server

SESSION = "test-session"


class ServerTest(unittest.TestCase):
    def setUp(self):
        discord = FakeDiscord()
        self.httpd = create_server(PosterApp(lambda token: DiscordClient(token, discord.open)), SESSION, port=0)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=5)
        self.addCleanup(connection.close)
        data = body if isinstance(body, (str, type(None))) else json.dumps(body)
        connection.request(method, path, data, {"X-Poster-Session": SESSION, **(headers or {})})
        response = connection.getresponse()
        return response, response.read().decode()

    def test_page_and_its_files(self):
        response, text = self.call("GET", "/")
        self.assertEqual(response.status, 200)
        self.assertIn(SESSION, text)
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        for path in STATIC:
            self.assertEqual(self.call("GET", path)[0].status, 200, path)

    def test_editor_is_locked_until_connected(self):
        self.assertEqual(self.call("GET", f"/api/entries?channel={GENERAL}")[0].status, 409)
        self.assertEqual(self.call("POST", "/api/save", {})[0].status, 409)
        self.assertEqual(self.call("POST", "/api/connect", {"method": "bot", "secret": TOKEN})[0].status, 200)
        self.assertEqual(self.call("GET", f"/api/entries?channel={GENERAL}")[0].status, 200)

    def test_refuses_foreign_pages(self):
        self.assertEqual(self.call("GET", "/api/state", headers={"X-Poster-Session": "wrong"})[0].status, 403)
        self.assertEqual(self.call("GET", "/", headers={"Host": "evil.example"})[0].status, 403)

    def test_bad_requests(self):
        for path, body, status in (("/api/connect", "{", 400), ("/api/connect", "[]", 400), ("/api/connect", {}, 400),
                                   ("/api/connect", {"method": "bot", "secret": "a.b.c"}, 502), ("/api/nope", {}, 404)):
            self.assertEqual(self.call("POST", path, body)[0].status, status, (path, body))
        self.assertEqual(self.call("GET", "/server.py")[0].status, 404)


if __name__ == "__main__":
    unittest.main()
