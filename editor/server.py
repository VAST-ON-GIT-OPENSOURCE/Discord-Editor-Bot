"""Discord Editor Bot: a local web page to write and edit posts on your own Discord server.

It listens on 127.0.0.1 only. Every API call needs the session key that is baked into the page at start, so other web
pages in the browser cannot use the tool.
"""
import argparse
import json
import sys
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from urllib.parse import parse_qs, urlparse

from app import NotConnected, EditorApp
from discord_api import DiscordError
from posts import DraftError

HOST = "127.0.0.1"
PORT = 8765
MAX_REQUEST_BYTES = 16 * 1024 * 1024  # a 10 MB image grows by a third as base64
WEB = Path(__file__).with_name("web")
STATIC = {"/style.css": "text/css", "/main.js": "text/javascript", "/setup.js": "text/javascript",
          "/editor.js": "text/javascript", "/preview.js": "text/javascript", "/common.js": "text/javascript"}
SECURITY_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: https:; "
                               "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}


class Forbidden(Exception):
    pass


def create_server(app: EditorApp, session: str, port: int = PORT) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((HOST, port), _handler_class(app, session))
    httpd.allowed_hosts = {f"{HOST}:{httpd.server_address[1]}", f"localhost:{httpd.server_address[1]}"}
    return httpd


def _handler_class(app: EditorApp, session: str):
    page = (WEB / "index.html").read_text(encoding="utf-8").replace("__SESSION__", session).encode("utf-8")
    reads = {"/api/state": lambda _query: app.state(), "/api/entries": app.entries, "/api/entry": app.entry}
    writes = {"/api/connect": app.connect, "/api/server": app.choose_server, "/api/disconnect": app.disconnect,
              "/api/save": app.save}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._handle(self._get)

        def do_POST(self):
            self._handle(self._post)

        def _get(self):
            url = urlparse(self.path)
            if url.path == "/":
                return self._send(200, page, "text/html")
            if url.path in STATIC:
                return self._send(200, (WEB / url.path[1:]).read_bytes(), STATIC[url.path])
            query = {key: values[0] for key, values in parse_qs(url.query).items()}
            return self._route(reads.get(url.path), query)

        def _post(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_REQUEST_BYTES:
                self.close_connection = True
                return self._send_json(413, {"error": "The post is too large (images up to 10 MB)."})
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                payload = None
            if not isinstance(payload, dict):
                return self._send_json(400, {"error": "The request arrived incomplete."})
            return self._route(writes.get(urlparse(self.path).path), payload)

        def _route(self, action, argument: dict):
            if not compare_digest(self.headers.get("X-Editor-Session", "").encode(), session.encode()):
                raise Forbidden()
            if action is None:
                return self._send_json(404, {"error": "Unknown address."})
            return self._send_json(200, action(argument))

        def _handle(self, route):
            if self.headers.get("Host") not in self.server.allowed_hosts:
                return self._send_json(403, {"error": "Only reachable through 127.0.0.1."})
            try:
                route()
            except Forbidden:
                self._send_json(403, {"error": "Please reload the page (the tool was restarted)."})
            except NotConnected:
                self._send_json(409, {"error": "Not connected to Discord. Please connect first."})
            except DraftError as err:
                self._send_json(400, {"error": str(err)})
            except DiscordError as err:
                self._send_json(502, {"error": str(err)})
            except Exception:  # anything unforeseen: full trace in the window, a short note on the page
                traceback.print_exc()
                self._send_json(500, {"error": "Unexpected error, details are in the tool's window."})

        def _send_json(self, status: int, data: dict):
            self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json")

        def _send(self, status: int, body: bytes, content_type: str):
            self.send_response(status)
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, code="-", size="-"):
            if isinstance(code, int) and code >= 500:
                super().log_request(code, size)

    return Handler


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Discord Editor Bot")
    parser.add_argument("--no-browser", action="store_true", help="do not open the page in the browser")
    args = parser.parse_args(argv)
    app, session = EditorApp(), token_urlsafe(24)
    try:
        httpd = create_server(app, session)
    except OSError:  # port taken, for example by a second window
        httpd = create_server(app, session, port=0)
    url = f"http://{HOST}:{httpd.server_address[1]}/"
    print(f"Discord Editor Bot is running: {url}\nKeep this window open. Closing it ends the tool and forgets your login.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Discord Editor Bot stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
