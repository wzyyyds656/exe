"""Tests for persisted UI state and provider templates."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PySide6 import QtWidgets

import app
from ai_config import OPENAI_COMPATIBLE, SERVICE_TEMPLATES, AiConfigStore, AiSettings
from app_config import AppStateStore
from presets import PresetStore


class AppStateAndTemplatesTests(unittest.TestCase):
    def test_recent_folders_are_deduplicated_bounded_and_reordered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = AppStateStore(root / "app_state.json")
            folders = [root / f"folder {i}" for i in range(10)]
            for folder in folders:
                folder.mkdir()
                store.save_last_folder(folder)
            self.assertEqual(store.load_recent_folders(), [str(folder) for folder in folders[:1:-1]])

            store.save_last_folder(folders[9] / ".." / folders[4].name)
            expected = [str(folders[i]) for i in (4, 9, 8, 7, 6, 5, 3, 2)]
            self.assertEqual(store.load_recent_folders(), expected)
            payload = json.loads(store.path.read_text(encoding="utf-8"))
            self.assertEqual(payload["version"], 1)
            self.assertEqual(payload["recent_folders"], expected)

            folders[8].rmdir()
            store.save_last_folder(folders[4])
            self.assertEqual(store.load_recent_folders(), [value for value in expected if value != str(folders[8])])

    def test_recent_history_loads_legacy_state_and_skips_invalid_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "legacy"
            folder.mkdir()
            store = AppStateStore(root / "app_state.json")
            legacy = {"version": 1, "last_folder": str(folder)}
            store.path.write_text(json.dumps(legacy), encoding="utf-8")
            self.assertEqual(store.load_last_folder(), str(folder))
            self.assertEqual(store.load_recent_folders(), [str(folder)])

            file = root / "a.txt"
            file.touch()
            state = {**legacy, "recent_folders": [False, None, str(file), str(root / "missing"), str(folder)]}
            store.path.write_text(json.dumps(state), encoding="utf-8")
            self.assertEqual(store.load_recent_folders(), [str(folder)])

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
