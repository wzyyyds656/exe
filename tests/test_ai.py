import base64
import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6 import QtGui

from ai_config import OLLAMA_NATIVE, OPENAI_COMPATIBLE, STYLE_CUSTOM, STYLE_DATE, AiConfigStore, AiSettings
from ai_protocol import AiNamingError, parse_response, server_error_summary
from ai_vision import build_request_body, prepare_image
from renamer import AI_NAME, CONFLICT, EXTENSION_REPLACE, READY, UNCHANGED, RenameOptions, build_preview, read_folder


class AiTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def test_base_urls_expand_to_supported_routes(self):
        for provider, url, expected in (
            (OPENAI_COMPATIBLE, "https://example.test", "https://example.test/v1/chat/completions"),
            (OPENAI_COMPATIBLE, "https://example.test/proxy/v1/", "https://example.test/proxy/v1/chat/completions"),
            (OPENAI_COMPATIBLE, "https://example.test/chat/completions", "https://example.test/chat/completions"),
            (OLLAMA_NATIVE, "http://127.0.0.1:11434", "http://127.0.0.1:11434/api/chat"),
            (OLLAMA_NATIVE, "http://localhost:11434/api/", "http://localhost:11434/api/chat"),
            (OLLAMA_NATIVE, "http://localhost:11434/api/chat", "http://localhost:11434/api/chat"),
        ):
            with self.subTest(provider=provider, url=url):
                self.assertEqual(AiSettings(provider=provider, base_url=url).endpoint(), expected)
        for url in (
            "file:///test", "https://user:pass@example.test", "https://example.test/api?key=test",
            "http://[::1", "http://localhost:0", "http://localhost:bad",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                AiSettings(base_url=url).endpoint()

    def test_profile_round_trip_without_credentials(self):
        store = AiConfigStore(self.folder / "config" / "ai.json")
        self.assertEqual(store.load(), AiSettings())
        settings = AiSettings(
            provider=OLLAMA_NATIVE, base_url="http://localhost:11434", model="fixture",
            style=STYLE_CUSTOM, custom_prompt="主题-编号",
        )
        store.save(settings)
        self.assertEqual(store.load(), settings)
        self.assertNotIn("api_key", json.loads(store.path.read_bytes()))

    @unittest.skipUnless(os.name == "nt", "API Key 使用 Windows 用户级加密")
    def test_profile_keeps_api_key_encrypted_and_out_of_repr(self):
        store = AiConfigStore(self.folder / "ai.json")
        # This is generated test data and never sent to any endpoint.
        key = base64.b64encode(os.urandom(24)).decode("ascii")
        settings = AiSettings(model="fixture", api_key=key)
        store.save(settings)
        payload = store.path.read_text(encoding="utf-8")
        self.assertNotIn(key, payload)
        self.assertNotIn(key, repr(settings))
        self.assertIn("protected_api_key", json.loads(payload))
        self.assertEqual(store.load(), settings)

    def test_both_request_formats_and_date_or_custom_prompt(self):
        (self.folder / "private-original-name.jpg").touch()
        source, = read_folder(self.folder).files
        stamp = replace(source.stamp, modified_ns=int(datetime(2024, 5, 6, 12).timestamp()) * 1_000_000_000)
        source = replace(source, stamp=stamp)
        data = b"fixture image"
        b64 = base64.b64encode(data).decode("ascii")
        options = AiSettings(model="fixture", style=STYLE_DATE)
        request = json.loads(build_request_body(options, source, data))
        self.assertFalse(request["stream"])
        self.assertEqual(request["model"], "fixture")
        parts = request["messages"][0]["content"]
        self.assertIn("2024-05-06", parts[0]["text"])
        self.assertNotIn(source.path.name, parts[0]["text"])
        self.assertEqual(parts[1]["image_url"]["url"], f"data:image/jpeg;base64,{b64}")
        options = replace(options, provider=OLLAMA_NATIVE, style=STYLE_CUSTOM, custom_prompt="名称以海边开头")
        body = json.loads(build_request_body(options, source, data))["messages"][0]
        self.assertIn(options.custom_prompt, body["content"])
        self.assertEqual(body["images"], [b64])

    def test_images_are_resized_in_memory_without_exposing_metadata(self):
        path = self.folder / "wide.png"
        image = QtGui.QImage(1440, 900, QtGui.QImage.Format.Format_ARGB32)
        image.fill(0x00336699)
        image.setText("Comment", "private metadata")
        self.assertTrue(image.save(str(path)))
        original = path.read_bytes()
        source, = read_folder(self.folder).files
        jpeg = prepare_image(source)
        decoded = QtGui.QImage.fromData(jpeg)
        self.assertEqual((decoded.width(), decoded.height()), (1024, 640))
        self.assertEqual(decoded.pixelColor(10, 10).name(), "#ffffff")
        self.assertNotIn(b"private metadata", jpeg)
        self.assertEqual(path.read_bytes(), original)
        path.write_bytes(b"modified")
        with self.assertRaises(AiNamingError):
            prepare_image(source)

    def test_simulated_responses_clean_markdown_paths_extensions_and_reserved_names(self):
        for raw, expected in (
            ("\x60\x60\x60text\n文件名： “夏日:海边?.JpG”\n\x60\x60\x60\n说明", "夏日_海边"),
            ("- ../folder\\wave.png", "folder_wave"),
            ("CON.jpg", "_CON"),
            ("2024.05.06", "2024.05.06"),
        ):
            with self.subTest(raw=raw):
                openai = {"choices": [{"message": {"content": raw}}]}
                ollama = {"message": {"content": raw}}
                self.assertEqual(parse_response(OPENAI_COMPATIBLE, json.dumps(openai).encode()), expected)
                self.assertEqual(parse_response(OLLAMA_NATIVE, json.dumps(ollama).encode()), expected)
        malformed = [b"{}", b"broken json", b'{"message":{"content":"<>?"}}']
        for body in malformed:
            with self.subTest(body=body), self.assertRaises(AiNamingError):
                parse_response(OLLAMA_NATIVE, body)

    def test_server_error_summary_handles_nested_errors_redacts_and_truncates(self):
        long_detail = "很长" * 150
        summary = server_error_summary(
            {"error": {"message": f"缺少权限\n\t账号 fixture-key，Bearer private-token，sk-unrelated-key。{long_detail}"}},
            "fixture-key",
        )
        self.assertIn("缺少权限 账号 [已隐藏]", summary)
        self.assertNotIn("private-token", summary)
        self.assertNotIn("sk-unrelated-key", summary)
        self.assertNotIn("\n", summary)
        self.assertTrue(summary.endswith("…"))
        self.assertLessEqual(len(summary), 200)
        self.assertEqual(server_error_summary({"error": ""}, ""), "")

    def test_structured_error_inside_successful_http_response_is_reported(self):
        body = b'{"error":{"message":"No such model at key fixture-key"}}'
        with self.assertRaises(AiNamingError) as error:
            parse_response(OPENAI_COMPATIBLE, body, api_key="fixture-key")
        self.assertIn("No such model", str(error.exception))
        self.assertNotIn("fixture-key", str(error.exception))

    def test_ai_preview_checks_final_names_and_excludes_missing_or_unsupported_rows(self):
        for name in ("1.jpg", "2.PNG", "3.webp", "new.jpg", "notes.bin"):
            (self.folder / name).touch()
        snapshot = read_folder(self.folder)
        sources = {source.path.name: source for source in snapshot.files}
        options = RenameOptions(AI_NAME)
        suggestions = {sources["1.jpg"]: "new", sources["2.PNG"]: "NEW", sources["notes.bin"]: "renamed"}
        entries = build_preview(snapshot, options, ai_suggested_stems=suggestions)
        self.assertEqual(
            [(e.target_name, e.status) for e in entries],
            [("new.jpg", CONFLICT), ("NEW.PNG", READY), ("3.webp", UNCHANGED),
             ("new.jpg", UNCHANGED), ("notes.bin", UNCHANGED)],
        )
        replace_extension = replace(options, extension_mode=EXTENSION_REPLACE, extension=".bmp")
        collision = build_preview(snapshot, replace_extension, ai_suggested_stems=suggestions)
        self.assertEqual([e.status for e in collision[:2]], [CONFLICT, CONFLICT])
        extension_collision = build_preview(snapshot, replace_extension, {"1.jpg"}, ai_suggested_stems=suggestions)
        self.assertEqual((extension_collision[1].target_name, extension_collision[1].status), ("NEW.bmp", CONFLICT))
        self.assertEqual((extension_collision[3].target_name, extension_collision[3].status), ("new.bmp", CONFLICT))
        selected = build_preview(snapshot, replace_extension, {"1.jpg", "new.jpg"}, ai_suggested_stems=suggestions)
        self.assertEqual([(e.target_name, e.status) for e in selected[:2]], [("1.jpg", UNCHANGED), ("NEW.bmp", READY)])
        self.assertFalse(selected[0].checked)
