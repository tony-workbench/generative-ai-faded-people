"""Faded People: serves the wall page and redraws one picture at a time through an image model.

The model key is read from the FAL_KEY environment variable and stays in this process. Pictures pass through
memory only; nothing is written to disk.
"""

from __future__ import annotations

import argparse
import base64
import http.client
import json
import os
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"
MODEL_URL = "https://fal.run/fal-ai/fast-lightning-sdxl/image-to-image"
PROMPT = "a photograph of a person"
STRENGTH = 0.25  # how much each redraw may change the picture; at this value the errors pile up into fragments
MAX_PICTURE = 1_500_000  # bytes of JPEG accepted per redraw
TRIES = 3  # a picture stopped by the model's content check is redrawn with a new seed
JPEG_START = b"\xff\xd8\xff"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".json": "application/json", ".jpg": "image/jpeg",
         ".svg": "image/svg+xml", ".mjs": "text/javascript; charset=utf-8", ".wasm": "application/wasm",
         ".tflite": "application/octet-stream"}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key goes to the model service's own address and nowhere it might point to."""

    def redirect_request(self, *args, **kwargs):
        return None


OPEN = urllib.request.build_opener(_NoRedirect).open


class Blocked(Exception):
    """The model's content check stopped every try."""


class ModelError(Exception):
    """The model service did not return a picture."""


def redraw(picture: bytes, key: str) -> bytes:
    """One generation: the model redraws the JPEG it is given and returns a JPEG."""
    body = json.dumps({
        "image_url": "data:image/jpeg;base64," + base64.b64encode(picture).decode(),
        "prompt": PROMPT, "strength": STRENGTH, "num_images": 1, "format": "jpeg",
        "enable_safety_checker": True, "sync_mode": True,
    }).encode()
    request = urllib.request.Request(
        MODEL_URL, data=body, headers={"Authorization": "Key " + key, "Content-Type": "application/json"})
    for _ in range(TRIES):
        try:
            with OPEN(request, timeout=60) as response:
                reply = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                raise ModelError("the model service refused the key") from None
            raise ModelError(f"the model service answered {error.code}") from None
        except (OSError, http.client.HTTPException, ValueError):
            raise ModelError("the model service could not be reached") from None
        if not isinstance(reply, dict):
            raise ModelError("the model service sent no picture")
        try:
            if (reply.get("has_nsfw_concepts") or [False])[0]:
                continue
            url = reply["images"][0]["url"]
            head, data = url.split(",", 1)
            out = base64.b64decode(data)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise ModelError("the model service sent no picture") from None
        if not head.startswith("data:image/jpeg") or not out.startswith(JPEG_START):
            raise ModelError("the model service sent no picture")
        return out
    raise Blocked()


class Handler(BaseHTTPRequestHandler):
    server_version = "FadedPeople"
    key = ""  # set by make_server
    redraw = staticmethod(redraw)
    busy = threading.Lock()
    timeout = 30  # seconds a browser may take to send a request; a stalled one is dropped

    def log_message(self, *args) -> None:  # nothing about a request or a picture is logged
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _say(self, status: int, message: str) -> None:
        self._send(status, json.dumps({"error": message}).encode(), "application/json")

    def _local(self) -> bool:
        """Only a browser that opened this server by its own address is answered.

        A page on another site that points its own name at this computer still sends that name as the host.
        """
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        if host in ("127.0.0.1", "localhost"):
            return True
        self._say(403, "open the wall at http://127.0.0.1")
        return False

    def do_GET(self) -> None:
        if not self._local():
            return
        path = self.path.split("?", 1)[0]
        if path == "/state":
            self._send(200, json.dumps({"live": bool(self.key)}).encode(), "application/json")
            return
        try:
            target = (WEB / (path.lstrip("/") or "index.html")).resolve()
            found = WEB in target.parents and target.is_file() and target.suffix in TYPES
        except (ValueError, OSError):  # a path the file system cannot take
            found = False
        if not found:
            self._say(404, "not found")
            return
        self._send(200, target.read_bytes(), TYPES[target.suffix])

    def do_POST(self) -> None:
        if not self._local():
            return
        if self.path != "/redraw":
            self._say(404, "not found")
            return
        # A page on another site cannot set this header without a permission this server never gives.
        if self.headers.get("X-Faded-People") != "1":
            self._say(403, "this request did not come from the wall page")
            return
        if not self.key:
            self._say(409, "no model key: the wall plays its recorded run")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length <= 0 or length > MAX_PICTURE:
            self.close_connection = True  # the body is not read
            self._say(413, "the picture is missing or too large")
            return
        picture = self.rfile.read(length)
        if not picture.startswith(JPEG_START):
            self._say(400, "the picture must be a JPEG")
            return
        if not self.busy.acquire(blocking=False):
            self._say(429, "a redraw is already running")
            return
        try:
            out = self.redraw(picture, self.key)
        except Blocked:
            self._say(422, "the model's content check stopped this picture")
            return
        except ModelError as error:
            self._say(502, str(error))
            return
        finally:
            self.busy.release()
        self._send(200, out, "image/jpeg")


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:  # a browser that left mid-answer is not reported
        pass


def make_server(port: int, key: str,
                redraw_with: Callable[[bytes, str], bytes] | None = None) -> ThreadingHTTPServer:
    """A server on this computer only. The camera works in a browser only on a local address."""
    attrs = {"key": key, "busy": threading.Lock()}
    if redraw_with is not None:
        attrs["redraw"] = staticmethod(redraw_with)
    return QuietServer(("127.0.0.1", port), type("WallHandler", (Handler,), attrs))


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the Faded People wall.")
    parser.add_argument("--port", type=int, default=8040)
    args = parser.parse_args()
    key = os.environ.get("FAL_KEY", "").strip()
    server = make_server(args.port, key)
    print(f"Faded People: http://127.0.0.1:{args.port}/")
    print("Live: pictures are redrawn by the model." if key else "No FAL_KEY set: playing the recorded run.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
