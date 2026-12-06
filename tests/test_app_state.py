"""Tests for persisted UI state and provider templates."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PySide6 import QtWidgets

import app
from ai_config import OPENAI_COMPATIBLE, SERVICE_TEMPLATES, AiConfigStore, AiSettings
from app_config import AppStateStore
from presets import PresetStore


class AppStateAndTemplatesTests(unittest.TestCase):
    def test_deepseek_template_is_configured_as_openai_compatible(self) -> None:
        self.assertIn("DeepSeek", SERVICE_TEMPLATES)
        provider, base_url = SERVICE_TEMPLATES["DeepSeek"]
        self.assertEqual(provider, OPENAI_COMPATIBLE)
        settings = AiSettings(provider=provider, base_url=base_url, model="deepseek-chat")
        self.assertEqual(settings.endpoint(), "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(settings.models_endpoint(), "https://api.deepseek.com/v1/models")

    def test_last_folder_persists_across_window_restarts(self) -> None:
        qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertIsNotNone(qt_app)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target_dir = root / "photos"
            target_dir.mkdir()
            state_store = AppStateStore(root / "app_state.json")
            preset_store = PresetStore(root / "presets.json")
            ai_store = AiConfigStore(root / "ai_config.json")

            first = app.FileRenamerWindow(
                preset_store=preset_store, ai_config_store=ai_store, state_store=state_store
            )
            self.assertEqual(first._initial_folder_for_dialog(), "")
            first.load_folder_path(target_dir)
            first.close()

            restarted = app.FileRenamerWindow(
                preset_store=preset_store, ai_config_store=ai_store, state_store=state_store
            )
            self.assertEqual(restarted._initial_folder_for_dialog(), str(target_dir.absolute()))
            restarted.close()

            target_dir.rmdir()
            self.assertEqual(state_store.load_last_folder(), "")


if __name__ == "__main__":
    unittest.main()
