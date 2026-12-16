"""Checks of the server with the model replaced by a stand-in. Run: python3 -m unittest discover tests"""

import http.client
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64
KEY = "test-key-not-real"


def start(key, redraw_with=None):
    made = server.make_server(0, key, redraw_with)
    threading.Thread(target=made.serve_forever, daemon=True).start()
    return made, f"http://127.0.0.1:{made.server_address[1]}"


def call(url, body=None, headers=None):
    request = urllib.request.Request(url, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read(), reply.headers.get("Content-Type")
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read(), error.headers.get("Content-Type")


WALL = {"X-Faded-People": "1", "Content-Type": "image/jpeg"}


class WithoutKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made, cls.url = start("")

    @classmethod
    def tearDownClass(cls):
        cls.made.shutdown()
        cls.made.server_close()

    def test_state_says_recorded(self):
        status, body, _ = call(self.url + "/state")
        self.assertEqual((status, json.loads(body)), (200, {"live": False}))

    def test_redraw_is_refused(self):
        self.assertEqual(call(self.url + "/redraw", JPEG, WALL)[0], 409)

    def test_page_and_recorded_run_are_served(self):
        self.assertEqual(call(self.url + "/")[0], 200)
        status, body, kind = call(self.url + "/recorded/run.json")
        self.assertEqual((status, kind), (200, "application/json"))
        run = json.loads(body)
        self.assertTrue(any(part["here"] for part in run["parts"]) and any(not part["here"] for part in run["parts"]))
        for part in run["parts"]:
            for name in part["frames"]:
                self.assertTrue((server.WEB / "recorded" / name).is_file(), name)

    def test_the_face_detector_is_served_from_here_unchanged(self):
        import hashlib
        import re
        folder = server.WEB / "vendor" / "mediapipe"
        listed = re.findall(r"^\| `([^`]+)` \|.*\| `([0-9a-f]{64})` \|$", (folder / "README.md").read_text(), re.M)
        self.assertEqual(len(listed), 4)
        for name, digest in listed:
            status, body, _ = call(f"{self.url}/vendor/mediapipe/{name}")
            self.assertEqual((status, hashlib.sha256(body).hexdigest()), (200, digest), name)
        self.assertNotIn("https://", (server.WEB / "presence.js").read_text())  # nothing loaded from another site

    def test_pages_cannot_be_framed_and_load_nothing_from_elsewhere(self):
        for page in ("/", "/sign.html"):
            with urllib.request.urlopen(self.url + page, timeout=10) as reply:
                self.assertEqual(reply.headers["X-Frame-Options"], "DENY")
                self.assertEqual(reply.headers["Referrer-Policy"], "no-referrer")
                self.assertIn("Content-Security-Policy\" content=\"default-src 'none'", reply.read().decode())

    def test_files_outside_the_page_are_not_served(self):
        for path in ("/../server.py", "/%2e%2e/server.py", "/recorded/../../LICENSE", "/server.py"):
            self.assertEqual(call(self.url + path)[0], 404, path)

    def test_a_path_the_file_system_cannot_take_is_not_found(self):
        import socket
        for path in (b"/a\x00b", b"/" + b"a" * 5000):
            with socket.create_connection(self.made.server_address, timeout=10) as wire:
                wire.sendall(b"GET " + path + b" HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
                self.assertTrue(wire.recv(64).startswith(b"HTTP/1.0 404"), path[:8])


class WithKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seen = []
        cls.fail = None

        def stand_in(picture, key):
            cls.seen.append((picture, key))
            if cls.fail:
                raise cls.fail
            return JPEG + b"redrawn"

        cls.made, cls.url = start(KEY, stand_in)

    @classmethod
    def tearDownClass(cls):
        cls.made.shutdown()
        cls.made.server_close()

    def setUp(self):
        type(self).fail = None
        self.seen.clear()

    def test_state_says_live_and_keeps_the_key(self):
        status, body, _ = call(self.url + "/state")
        self.assertEqual(json.loads(body), {"live": True})
        self.assertNotIn(KEY.encode(), body)

    def test_redraw_returns_the_models_picture(self):
        status, body, kind = call(self.url + "/redraw", JPEG, WALL)
        self.assertEqual((status, body, kind), (200, JPEG + b"redrawn", "image/jpeg"))
        self.assertEqual(self.seen, [(JPEG, KEY)])

    def test_request_from_another_page_is_refused(self):
        self.assertEqual(call(self.url + "/redraw", JPEG, {"Content-Type": "image/jpeg"})[0], 403)
        self.assertEqual(self.seen, [])

    def test_request_under_another_sites_name_is_refused(self):
        other = {**WALL, "Host": "wall.example.com"}
        self.assertEqual(call(self.url + "/redraw", JPEG, other)[0], 403)
        self.assertEqual(call(self.url + "/state", headers={"Host": "wall.example.com"})[0], 403)
        self.assertEqual(call(self.url + "/", headers={"Host": "wall.example.com"})[0], 403)
        self.assertEqual(self.seen, [])

    def test_one_redraw_at_a_time(self):
        self.made.RequestHandlerClass.busy.acquire()
        self.addCleanup(self.made.RequestHandlerClass.busy.release)
        self.assertEqual(call(self.url + "/redraw", JPEG, WALL)[0], 429)
        self.assertEqual(self.seen, [])

    def test_a_request_without_a_usable_length_is_refused(self):
        for length in ("0", "many"):
            connection = http.client.HTTPConnection("127.0.0.1", self.made.server_address[1], timeout=10)
            self.addCleanup(connection.close)
            connection.putrequest("POST", "/redraw")
            for name, value in {**WALL, "Content-Length": length}.items():
                connection.putheader(name, value)
            connection.endheaders()
            self.assertEqual(connection.getresponse().status, 413, length)

    def test_only_a_jpeg_of_limited_size_is_accepted(self):
        self.assertEqual(call(self.url + "/redraw", b"GIF89a" + b"0" * 64, WALL)[0], 400)
        connection = http.client.HTTPConnection("127.0.0.1", self.made.server_address[1], timeout=10)
        self.addCleanup(connection.close)
        connection.putrequest("POST", "/redraw")
        for name, value in {**WALL, "Content-Length": str(server.MAX_PICTURE + 1)}.items():
            connection.putheader(name, value)
        connection.endheaders()
        self.assertEqual(connection.getresponse().status, 413)
        self.assertEqual(self.seen, [])

    def test_blocked_picture_and_model_failure_are_reported_without_the_key(self):
        type(self).fail = server.Blocked()
        status, body, _ = call(self.url + "/redraw", JPEG, WALL)
        self.assertEqual(status, 422)
        type(self).fail = server.ModelError("the model service answered 500")
        status, body, _ = call(self.url + "/redraw", JPEG, WALL)
        self.assertEqual(status, 502)
        self.assertNotIn(KEY.encode(), body)


class ModelCall(unittest.TestCase):
    """server.redraw against a stand-in for the model service."""

    def reply_with(self, replies):
        calls = []

        class Reply:
            def __init__(self, data):
                self.data = data

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, *args):
                return json.dumps(self.data).encode()

        def opener(request, timeout=None):
            calls.append(request)
            reply = replies[len(calls) - 1]
            if isinstance(reply, Exception):
                raise reply
            return Reply(reply)

        self.addCleanup(setattr, server, "OPEN", server.OPEN)
        server.OPEN = opener
        return calls

    def picture(self):
        import base64
        return {"images": [{"url": "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()}], "has_nsfw_concepts": [False]}

    def test_sends_the_picture_and_reads_the_answer(self):
        calls = self.reply_with([self.picture()])
        self.assertEqual(server.redraw(JPEG, KEY), JPEG)
        sent = json.loads(calls[0].data)
        self.assertEqual((sent["strength"], sent["enable_safety_checker"]), (server.STRENGTH, True))
        self.assertEqual(calls[0].get_header("Authorization"), "Key " + KEY)

    def test_a_blocked_picture_is_redone(self):
        blocked = {"images": [{"url": "data:image/jpeg;base64,AAAA"}], "has_nsfw_concepts": [True]}
        calls = self.reply_with([blocked, self.picture()])
        self.assertEqual(server.redraw(JPEG, KEY), JPEG)
        self.assertEqual(len(calls), 2)

    def test_blocked_every_time_gives_up(self):
        blocked = {"images": [{"url": "data:image/jpeg;base64,AAAA"}], "has_nsfw_concepts": [True]}
        calls = self.reply_with([blocked] * server.TRIES)
        with self.assertRaises(server.Blocked):
            server.redraw(JPEG, KEY)
        self.assertEqual(len(calls), server.TRIES)

    def test_an_answer_that_is_not_a_jpeg_is_refused(self):
        self.reply_with([{"images": [{"url": "https://example.com/picture.jpg"}]}])
        with self.assertRaises(server.ModelError):
            server.redraw(JPEG, KEY)


    def test_every_way_the_service_can_fail_is_one_plain_error(self):
        import http.client
        import socket
        refused = urllib.error.HTTPError("https://fal.run/", 500, "error with " + KEY, {}, None)
        self.addCleanup(refused.close)
        failures = [urllib.error.URLError("down"), socket.timeout("slow"), ConnectionResetError(),
                    http.client.RemoteDisconnected("gone"), ["not", "an", "object"], {"images": []}, refused]
        for failure in failures:
            self.reply_with([failure])
            with self.assertRaises(server.ModelError) as raised:
                server.redraw(JPEG, KEY)
            self.assertNotIn(KEY, str(raised.exception))

    def test_a_refused_key_is_named(self):
        for code in (401, 403):
            refused = urllib.error.HTTPError("https://fal.run/", code, "no", {}, None)
            self.addCleanup(refused.close)
            self.reply_with([refused])
            with self.assertRaises(server.ModelError) as raised:
                server.redraw(JPEG, KEY)
            self.assertEqual(str(raised.exception), "the model service refused the key")

    def test_the_key_is_not_carried_to_another_address(self):
        self.assertIsNone(server._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://example.com/"))


if __name__ == "__main__":
    unittest.main()
