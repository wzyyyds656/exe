import json
import tempfile
import unittest
from pathlib import Path

from ai_config import STYLE_CHINESE, STYLE_CUSTOM
from presets import PresetStore
from renamer import AI_NAME, EXTENSION_REPLACE, NUMBER, PREFIX, REMOVE_CHARS, REMOVE_FROM_END, RenameOptions


class PresetStoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "config" / "presets.json"
        self.store = PresetStore(self.path)

    def test_round_trip_includes_rule_and_extension_options(self):
        self.assertEqual(self.store.load(), {})
        options = RenameOptions(
            REMOVE_CHARS, extension_mode=EXTENSION_REPLACE, extension=".jpg",
            remove_origin=REMOVE_FROM_END, remove_start=2, remove_end=5, remove_brackets=True,
        )
        self.store.save("  下载文件清理  ", options)
        self.assertEqual(PresetStore(self.path).load(), {"下载文件清理": options})
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], 1)
        self.assertIn("下载文件清理", payload["presets"])

    def test_duplicate_requires_explicit_overwrite_and_delete_persists(self):
        first = RenameOptions(PREFIX, text="第一版_")
        second = RenameOptions(NUMBER, start=10, width=4, keep_original=False)
        self.store.save("模板", first)
        with self.assertRaises(FileExistsError):
            self.store.save("模板", second)
        self.assertEqual(self.store.load(), {"模板": first})
        self.store.save("模板", second, overwrite=True)
        self.assertEqual(PresetStore(self.path).load(), {"模板": second})
        self.store.delete("模板")
        self.assertEqual(PresetStore(self.path).load(), {})

    def test_ai_style_round_trip_and_legacy_defaults(self):
        self.path.parent.mkdir()
        legacy = {"version": 1, "presets": {"旧 AI 预设": {"mode": AI_NAME}}}
        self.path.write_text(json.dumps(legacy), encoding="utf-8")
        older = self.store.load()["旧 AI 预设"]
        self.assertEqual((older.ai_style, older.ai_custom_prompt), (STYLE_CHINESE, ""))

        custom = RenameOptions(
            AI_NAME, extension_mode=EXTENSION_REPLACE, extension=".jpg",
            ai_style=STYLE_CUSTOM, ai_custom_prompt="用中文概括主体\n长度：10 字以内",
        )
        self.store.save("自定义 AI", custom)
        self.assertEqual(PresetStore(self.path).load(), {"旧 AI 预设": older, "自定义 AI": custom})
        self.assertEqual(self.store.delete("自定义 AI"), {"旧 AI 预设": older})

    def test_edits_from_two_store_instances_preserve_other_presets(self):
        other = PresetStore(self.path)
        first = RenameOptions(NUMBER, start=7)
        second = RenameOptions(PREFIX, text="项目_")
        self.store.save("编号", first)
        other.save("项目", second)
        self.assertEqual(self.store.load(), {"编号": first, "项目": second})
        self.store.delete("编号")
        self.assertEqual(other.load(), {"项目": second})

    def test_malformed_file_is_preserved_when_read_and_update_fail(self):
        self.path.parent.mkdir()
        for invalid in (
            b'{"version":1,"presets":',
            b'{"version":99,"presets":{}}',
            b'{"version":1,"presets":{"broken":{"mode":"invalid"}}}',
            b'{"version":1,"presets":{"broken":{"mode":"invalid","start":true}}}',
        ):
            with self.subTest(invalid=invalid):
                self.path.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    self.store.load()
                with self.assertRaises(ValueError):
                    self.store.save("模板", RenameOptions(PREFIX, text="一_"))
                self.assertEqual(self.path.read_bytes(), invalid)

    def test_invalid_settings_are_rejected_without_writing(self):
        for options in (
            RenameOptions(NUMBER, width=16),
            RenameOptions(REMOVE_CHARS, remove_origin=REMOVE_FROM_END, remove_start=4, remove_end=3),
            RenameOptions(PREFIX, extension_mode=EXTENSION_REPLACE, extension="/jpg"),
            RenameOptions(AI_NAME, ai_style="unknown"),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.store.save("模板", options)
        self.assertFalse(self.path.exists())
