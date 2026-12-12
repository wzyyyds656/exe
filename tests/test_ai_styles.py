import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6 import QtTest, QtWidgets

from ai_config import (
    NAMING_STYLES,
    STYLE_ASSET_TAGS,
    STYLE_CHINESE,
    STYLE_CUSTOM,
    STYLE_EXPENSE,
    STYLE_OFFICE_DOCUMENT,
    STYLE_PHOTO_ARCHIVE,
    AiConfigStore,
    AiSettings,
)
from ai_protocol import naming_prompt
from app import FileRenamerWindow
from app_config import AppStateStore
from presets import PresetStore
from renamer import AI_NAME, EXTENSION_UPPER, PREFIX, RenameOptions, read_folder
from test_ai_worker import FixtureEndpoint, spin_until
from ui_ai import AiSettingsDialog
from ui_dialogs import PresetNameDialog, ThemedDialog


class AiStyleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = AiConfigStore(self.root / "ai_config.json")

    def test_scene_templates_constrain_image_and_document_prompts(self):
        (self.root / "private.txt").write_text("样例", encoding="utf-8")
        source, = read_folder(self.root).files
        for style, pattern, constraints in (
            (STYLE_PHOTO_ARCHIVE, "日期_主体_场景氛围", ("YYYY-MM-DD", "省略日期")),
            (STYLE_EXPENSE, "日期_开票方_金额_类目", ("取总额", "不写票号")),
            (STYLE_OFFICE_DOCUMENT, "年份_主题_文档类型", ("四位年份", "会议纪要")),
            (STYLE_ASSET_TAGS, "主体_色调_构图关键词", ("俯拍", "缺少依据")),
        ):
            settings = AiSettings(model="fixture", style=style)
            settings.validate()
            self.assertIn(style, NAMING_STYLES)
            for image in (True, False):
                with self.subTest(style=style, image=image):
                    prompt = naming_prompt(settings, source, image=image)
                    for needle in (pattern, *constraints, "只输出一行", "不要输出扩展名"):
                        self.assertIn(needle, prompt)
                    self.assertNotIn(source.path.name, prompt)

    def test_legacy_config_with_and_without_style_fields(self):
        for fields, expected in (
            ({}, AiSettings(model="fixture", style=STYLE_CHINESE)),
            ({"style": "custom", "custom_prompt": "用中文描述主体"},
             AiSettings(model="fixture", style=STYLE_CUSTOM, custom_prompt="用中文描述主体")),
        ):
            with self.subTest(fields=fields):
                original = json.dumps({"version": 1, "model": "fixture", **fields})
                self.store.path.write_text(original, encoding="utf-8")
                self.assertEqual(self.store.load(), expected)
                self.assertEqual(self.store.path.read_text(encoding="utf-8"), original)


class AiStyleUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.store = AiConfigStore(self.root / "ai_config.json")
        self.presets = PresetStore(self.root / "presets.json")

    def open_window(self, settings):
        self.store.save(settings)
        window = FileRenamerWindow(
            preset_store=self.presets, ai_config_store=self.store,
            state_store=AppStateStore(self.root / "app_state.json"),
        )
        self.addCleanup(window.close)
        window.rule_panel.set_mode(AI_NAME)
        return window

    def test_sidebar_changes_and_preset_controls_round_trip(self):
        window = self.open_window(AiSettings(model="fixture", style=STYLE_PHOTO_ARCHIVE))
        panel = window.rule_panel
        self.assertEqual(panel.ai_style.currentData(), STYLE_PHOTO_ARCHIVE)
        self.assertTrue(panel.ai_custom_prompt.isHidden())
        changes = QtTest.QSignalSpy(panel.changed)
        panel.ai_style.setCurrentIndex(panel.ai_style.findData(STYLE_CUSTOM))
        self.assertFalse(panel.ai_custom_prompt.isHidden())
        prompt = "保留主题\n长度不超过十字"
        panel.ai_custom_prompt.setPlainText(prompt)
        self.assertEqual(changes.count(), 2)
        panel.extension_mode.setCurrentText(EXTENSION_UPPER)
        expected = RenameOptions(AI_NAME, extension_mode=EXTENSION_UPPER, ai_style=STYLE_CUSTOM, ai_custom_prompt=prompt)
        self.assertEqual(panel.build_options(), expected)
        bar = panel.preset_bar
        def save_named(dialog):
            dialog.name_edit.setText("我的风格")
            return QtWidgets.QDialog.DialogCode.Accepted

        with patch.object(PresetNameDialog, "exec", save_named):
            bar.save_button.click()
        self.assertEqual(self.presets.load(), {"我的风格": expected})

        panel.set_options(RenameOptions(PREFIX, text="项目_"))
        count = changes.count()
        bar.combo.activated.emit(bar.combo.findData("我的风格"))
        self.assertEqual(changes.count(), count + 1)
        self.assertEqual(panel.build_options(), expected)
        self.assertFalse(panel.ai_custom_prompt.isHidden())
        panel.set_ai_running(True)
        self.assertFalse(panel.ai_style.isEnabled())
        self.assertFalse(panel.ai_custom_prompt.isEnabled())
        panel.set_ai_running(False)
        with patch.object(ThemedDialog, "exec", return_value=QtWidgets.QDialog.DialogCode.Accepted):
            bar.delete_button.click()
        self.assertEqual(self.presets.load(), {})
        self.assertEqual(panel.build_options(), expected)

    def test_connection_dialog_preserves_sidebar_values_and_allows_empty_draft(self):
        settings = AiSettings(model="old-model", style=STYLE_CUSTOM, custom_prompt="旧版命名要求")
        window = self.open_window(settings)
        panel = window.rule_panel
        self.assertEqual(panel.ai_style.currentData(), STYLE_CUSTOM)
        self.assertEqual(panel.ai_custom_prompt.toPlainText(), settings.custom_prompt)

        def save_new_model(dialog):
            self.assertIsNone(dialog.findChild(QtWidgets.QComboBox, "AiStyleCombo"))
            self.assertIsNone(dialog.findChild(QtWidgets.QPlainTextEdit, "AiPrompt"))
            dialog.model.setEditText("new-model")
            dialog.accept()
            return dialog.result()

        panel.set_options(RenameOptions(AI_NAME, ai_style=STYLE_EXPENSE))
        with patch.object(AiSettingsDialog, "exec", save_new_model):
            panel.ai_settings_button.click()
        self.assertEqual(self.store.load(), AiSettings(model="new-model", style=STYLE_EXPENSE))
        self.assertEqual(panel.build_options().ai_style, STYLE_EXPENSE)

        draft = RenameOptions(AI_NAME, ai_style=STYLE_CUSTOM)
        panel.set_options(draft)
        with patch.object(AiSettingsDialog, "exec", save_new_model):
            panel.ai_settings_button.click()
        self.assertEqual(self.store.load().style, STYLE_EXPENSE)
        self.assertEqual(panel.build_options(), draft)

    def test_session_uses_current_style_and_a_new_style_clears_only_ai_results(self):
        endpoint = FixtureEndpoint(lambda _: (200, {"choices": [{"message": {"content": "报销单"}}]}, {}))
        self.addCleanup(endpoint.close)
        window = self.open_window(AiSettings(base_url=endpoint.base_url, model="fixture"))
        folder = self.root / "files"
        folder.mkdir()
        (folder / "invoice.txt").write_text("差旅报销 99 元", encoding="utf-8")
        (folder / "manual.other").touch()
        window.load_folder_path(folder)
        invoice, manual = window.contents.files
        window._edit_name(manual, "手动保留.other")
        panel = window.rule_panel
        panel.set_ai_naming(STYLE_CUSTOM, "  ")
        window._start_ai()
        self.assertIn("请输入自定义命名要求", window.status_label.text())
        self.assertEqual(endpoint.requests, [])

        panel.set_ai_naming(STYLE_EXPENSE, "保留一份自定义草稿")
        window._start_ai()
        self.assertTrue(spin_until(lambda: not window.ai_session.running))
        request, = endpoint.requests
        self.assertIn("日期_开票方_金额_类目", request[1]["messages"][0]["content"])
        self.assertNotIn("保留一份自定义草稿", request[1]["messages"][0]["content"])
        saved = self.store.load()
        self.assertEqual((saved.style, saved.custom_prompt), (STYLE_EXPENSE, "保留一份自定义草稿"))
        self.assertEqual({entry.source: entry.target_name for entry in window.entries}[invoice], "报销单.txt")

        panel.ai_style.setCurrentIndex(panel.ai_style.findData(STYLE_OFFICE_DOCUMENT))
        self.assertFalse(window.apply_button.isEnabled())
        self.assertTrue(spin_until(lambda: not window.ai_session.suggestions))
        self.assertEqual(
            {entry.source: entry.target_name for entry in window.entries},
            {invoice: "invoice.txt", manual: "手动保留.other"},
        )
