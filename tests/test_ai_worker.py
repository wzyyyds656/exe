import json
import tempfile
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

from PySide6 import QtCore, QtGui, QtWidgets

from ai_config import OLLAMA_NATIVE, AiSettings
from ai_session import AiSession
from renamer import read_folder


class FixtureEndpoint:
    def __init__(self, respond):
        self.requests = []
        self.authorization = []
        self.respond = respond

        class Handler(BaseHTTPRequestHandler):
            def do_GET(handler):
                handler.respond(None)

            def do_POST(handler):
                length = int(handler.headers["Content-Length"])
                handler.respond(json.loads(handler.rfile.read(length)))

            def respond(handler, request):
                self.requests.append((handler.path, request))
                self.authorization.append(handler.headers.get("Authorization"))
                status, payload, headers = self.respond(len(self.requests))
                data = json.dumps(payload).encode("utf-8")
                handler.send_response(status)
                handler.send_header("Content-Type", "application/json")
                handler.send_header("Content-Length", str(len(data)))
                for key, value in headers.items():
                    handler.send_header(key, value)
                handler.end_headers()
                try:
                    handler.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def spin_until(predicate, timeout=4):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)
    return predicate()


class AiWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        folder = Path(directory.name)
        image = QtGui.QImage(30, 20, QtGui.QImage.Format.Format_RGB32)
        image.fill(0xff336699)
        for index in range(3):
            self.assertTrue(image.save(str(folder / f"{index}.jpg")))
        self.sources = read_folder(folder).files
        self.session = AiSession(self.app)
        self.done = []
        self.progress = []
        self.session.finished.connect(lambda *args: self.done.append(args))
        self.session.progress.connect(lambda *args: self.progress.append(args))
        self.addCleanup(self._close_session)

    def _close_session(self):
        self.session.cancel()
        self.assertTrue(spin_until(lambda: not self.session.running))
        self.session.deleteLater()

    def test_stop_aborts_in_flight_response_and_keeps_only_completed_suggestions(self):
        release_second = Event()

        def respond(index):
            if index == 2:
                release_second.wait(6)
            return 200, {"choices": [{"message": {"content": f"图片{index}.jpg"}}]}, {}

        endpoint = FixtureEndpoint(respond)
        self.addCleanup(endpoint.close)
        self.addCleanup(release_second.set)
        self.session.start(AiSettings(base_url=endpoint.base_url, model="mock-vision"), self.sources)
        self.assertTrue(spin_until(lambda: len(endpoint.requests) == 2 and len(self.session.suggestions) == 1))
        self.assertEqual(self.progress, [(1, 3), (2, 3)])
        self.session.cancel()
        self.assertTrue(spin_until(lambda: bool(self.done), timeout=2))
        self.assertEqual(self.done, [(True, 1, 0, 0)])
        self.assertEqual(self.session.suggestions, {self.sources[0]: "图片1"})
        self.assertFalse(release_second.is_set())
        self.assertEqual([path for path, _ in endpoint.requests], ["/v1/chat/completions"] * 2)

    def test_ollama_recovers_from_a_request_failure_and_continues(self):
        def respond(index):
            if index == 1:
                return 429, {"error": "服务并发上限已达到"}, {}
            return 200, {"message": {"content": "港口夜景.png"}}, {}

        endpoint = FixtureEndpoint(respond)
        self.addCleanup(endpoint.close)
        settings = AiSettings(provider=OLLAMA_NATIVE, base_url=endpoint.base_url, model="mock-vision")
        self.session.start(settings, self.sources[:2])
        self.assertTrue(spin_until(lambda: bool(self.done)))
        self.assertEqual(self.done, [(False, 1, 1, 0)])
        self.assertEqual(self.session.suggestions, {self.sources[1]: "港口夜景"})
        self.assertIn("请求受限", self.session.errors[self.sources[0]])
        self.assertIn("服务并发上限已达到", self.session.errors[self.sources[0]])
        self.assertEqual([path for path, _ in endpoint.requests], ["/api/chat"] * 2)
        body = endpoint.requests[1][1]
        self.assertTrue(body["messages"][0]["images"][0])

    def test_redirect_is_not_followed(self):
        endpoint = FixtureEndpoint(lambda _: (307, {}, {"Location": "/other"}))
        self.addCleanup(endpoint.close)
        self.session.start(AiSettings(base_url=endpoint.base_url, model="mock"), self.sources[:1])
        self.assertTrue(spin_until(lambda: bool(self.done)))
        self.assertEqual(self.done, [(False, 0, 1, 0)])
        self.assertIn("重定向", self.session.errors[self.sources[0]])
        self.assertEqual(len(endpoint.requests), 1)

    def test_openai_http_error_includes_redacted_service_message(self):
        endpoint = FixtureEndpoint(
            lambda _: (400, {"error": {"message": "Model only accepts text, key fixture-key"}}, {}),
        )
        self.addCleanup(endpoint.close)
        settings = AiSettings(base_url=endpoint.base_url, model="mock", api_key="fixture-key")
        self.session.start(settings, self.sources[:1])
        self.assertTrue(spin_until(lambda: bool(self.done)))
        message = self.session.errors[self.sources[0]]
        self.assertIn("HTTP 400", message)
        self.assertIn("Model only accepts text", message)
        self.assertNotIn("fixture-key", message)
