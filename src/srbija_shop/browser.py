"""Asks the browser extension to read one page in the user's own browser.

A visible tab is opened with a one-time address of a listener on this computer
in its #fragment, which browsers never send to the site. The person solves the
captcha if there is one. No cookies are read and nothing runs in the background.
"""

import asyncio
import hmac
import json
import os
import secrets
import shlex
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .http import ShopError

MAX_BODY = 4 * 1024 * 1024


def open_tab(url: str) -> None:
    """SRBIJA_SHOP_BROWSER chooses a browser other than the default one."""
    if command := os.environ.get("SRBIJA_SHOP_BROWSER"):
        argv = [*shlex.split(command), url]
    elif sys.platform == "win32":
        os.startfile(url)
        return
    else:
        argv = ["open" if sys.platform == "darwin" else "xdg-open", url]
    try:
        # MCP uses our stdin and stdout, so the browser must not touch them.
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as error:
        raise ShopError(f"Could not open the browser: {error}") from error


class Browser:
    def __init__(self, *, timeout: float = 180, opener=open_tab):
        self._timeout = timeout
        self._opener = opener
        self._lock = asyncio.Lock()

    async def read(self, url: str, job: dict) -> dict:
        async with self._lock:
            job = job | {"debug": bool(os.environ.get("SRBIJA_SHOP_DEBUG"))}
            loop = asyncio.get_running_loop()
            answer: asyncio.Future[dict] = loop.create_future()
            seen = threading.Event()
            token = secrets.token_urlsafe(24)

            def deliver(data: dict) -> None:
                if not answer.done():
                    answer.set_result(data)

            class Handler(BaseHTTPRequestHandler):
                timeout = 10

                def log_message(self, *_):
                    pass

                def _reply(self, status: int, body: dict | None = None) -> None:
                    data = json.dumps(body or {}).encode()
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

                def _allowed(self, path: str) -> bool:
                    parts = urlsplit(self.path)
                    given = parse_qs(parts.query).get("token", [""])[0]
                    return parts.path == path and hmac.compare_digest(given.encode(), token.encode())

                def do_GET(self):
                    if not self._allowed("/job"):
                        return self._reply(403)
                    seen.set()
                    self._reply(200, job)

                def do_POST(self):
                    if not self._allowed("/result"):
                        return self._reply(403)
                    try:
                        size = int(self.headers.get("Content-Length", ""))
                        if not 0 < size <= MAX_BODY:
                            return self._reply(413)
                        data = json.loads(self.rfile.read(size))
                        if not isinstance(data, dict):
                            raise ValueError
                    except ValueError:
                        return self._reply(400)
                    self._reply(200)
                    loop.call_soon_threadsafe(deliver, data)

            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
            try:
                self._opener(f"{url}#srbija-shop={server.server_port}.{token}")
                data = await asyncio.wait_for(answer, self._timeout)
                if (folder := os.environ.get("SRBIJA_SHOP_DEBUG")) and isinstance(data.get("html"), str):
                    name = urlsplit(url).hostname or "page"
                    Path(folder, f"{name}.html").write_text(data["html"], encoding="utf-8")
                return data
            except TimeoutError:
                if seen.is_set():
                    raise ShopError("The page was opened but not finished in time. Ask the user to look at the "
                                    "browser tab, solve the captcha if there is one, then try again.") from None
                raise ShopError("The browser extension did not answer. Ask the user to install and enable the "
                                "srbija-shop-mcp extension (see README) in their default browser.") from None
            finally:
                await asyncio.to_thread(server.shutdown)
                server.server_close()
