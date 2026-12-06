import base64
import json
import unittest

from PySide6 import QtCore, QtGui, QtWidgets

from ai_config import OLLAMA_NATIVE, OPENAI_COMPATIBLE, AiSettings
from ai_models import AiSettingsWorker, parse_model_list
from ai_protocol import AiNamingError
from test_ai_worker import FixtureEndpoint, spin_until


class ModelListTests(unittest.TestCase):
    def test_openai_models_are_deduplicated_and_vision_models_rank_first(self):
        data = {"data": [{"id": name} for name in ("text", "gpt-4o", "gemini", "Qwen-VL", "gpt-4o", "Claude")]}
        self.assertEqual(
            parse_model_list(OPENAI_COMPATIBLE, json.dumps(data).encode()),
            ["Claude", "gemini", "gpt-4o", "Qwen-VL", "text"],
        )

    def test_ollama_supports_name_and_model_fields(self):
        data = b'{"models": [{"name": "text:latest"}, {"model": "llava:latest"}, {"name": "qwen2.5vl:7b"}]}'
        self.assertEqual(parse_model_list(OLLAMA_NATIVE, data), ["llava:latest", "qwen2.5vl:7b", "text:latest"])
        self.assertEqual(parse_model_list(OLLAMA_NATIVE, b'{"models": []}'), [])

    def test_malformed_catalog_is_rejected(self):
        for data in (b"{}", b"invalid json", b'{"data": "text"}', b'{"data": [{"name": "wrong schema"}]}'):
            with self.subTest(data=data), self.assertRaises(AiNamingError):
                parse_model_list(OPENAI_COMPATIBLE, data)

    def test_model_paths_are_derived_from_bases_or_chat_endpoints(self):
        for provider, path, expected in (
            (OPENAI_COMPATIBLE, "", "/v1/models"),
            (OPENAI_COMPATIBLE, "/chat/completions", "/models"),
            (OPENAI_COMPATIBLE, "/proxy/v1/chat/completions/", "/proxy/v1/models"),
            (OLLAMA_NATIVE, "/proxy", "/proxy/api/tags"),
            (OLLAMA_NATIVE, "/proxy/api", "/proxy/api/tags"),
            (OLLAMA_NATIVE, "/proxy/api/chat", "/proxy/api/tags"),
        ):
            with self.subTest(path=path):
                settings = AiSettings(provider=provider, base_url="https://example.test" + path)
                self.assertEqual(settings.models_endpoint(), "https://example.test" + expected)


class SettingsWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def run_request(self, provider, response, *, model="", check="catalog"):
        endpoint = FixtureEndpoint(lambda _: (response[0], response[1], {}))
        self.addCleanup(endpoint.close)
        settings = AiSettings(provider=provider, base_url=endpoint.base_url, api_key="fixture-key", model=model)
        thread = QtCore.QThread()
        worker = AiSettingsWorker(settings, check)
        results = []
        worker.moveToThread(thread)
        thread.started.connect(worker.start)
        worker.result.connect(lambda *args: results.append(args))
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.start()
        self.assertTrue(spin_until(lambda: thread.isFinished() and bool(results)))
        self.assertEqual(endpoint.authorization, ["Bearer fixture-key"])
        return endpoint.requests[0], results[0]

    def test_catalog_uses_get_for_both_endpoint_types(self):
        for provider, route, payload in (
            (OPENAI_COMPATIBLE, "/v1/models", {"data": [{"id": "test-vision"}]}),
            (OLLAMA_NATIVE, "/api/tags", {"models": [{"name": "test-vision"}]}),
        ):
            with self.subTest(provider=provider):
                request, (models, _, error) = self.run_request(provider, (200, payload))
                self.assertEqual(request, (route, None))
                self.assertEqual(models, ["test-vision"])
                self.assertFalse(error)

    def test_connection_reports_bad_key_and_does_not_expose_server_details(self):
        request, (models, message, error) = self.run_request(
            OPENAI_COMPATIBLE, (401, {"error": "echoes fixture-key"}), check="text",
        )
        self.assertEqual(request, ("/v1/models", None))
        self.assertIsNone(models)
        self.assertTrue(error)
        self.assertIn("HTTP 401", message)
        self.assertNotIn("fixture-key", message)

    def test_connection_with_model_sends_generated_sample_to_chat(self):
        request, (models, message, error) = self.run_request(
            OPENAI_COMPATIBLE, (200, {"choices": [{"message": {"content": "蓝色"}}]}),
            model="typed-vision", check="image",
        )
        path, body = request
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["model"], "typed-vision")
        encoded = body["messages"][0]["content"][1]["image_url"]["url"].split(",", 1)[1]
        self.assertEqual(QtGui.QImage.fromData(base64.b64decode(encoded)).size(), QtCore.QSize(64, 64))
        self.assertIsNone(models)
        self.assertFalse(error)
        self.assertIn("样例图片识别测试", message)

    def test_connection_with_text_model_sends_text_sample(self):
        request, (models, message, error) = self.run_request(
            OPENAI_COMPATIBLE, (200, {"choices": [{"message": {"content": "日落"}}]}),
            model="text-model", check="text",
        )
        path, body = request
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(body["model"], "text-model")
        self.assertTrue(all(isinstance(message["content"], str) for message in body["messages"]))
        self.assertIsNone(models)
        self.assertFalse(error)
        self.assertIn("样例文本测试", message)
