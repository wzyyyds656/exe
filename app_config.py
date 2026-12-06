"""Location and atomic writes for per-user application settings."""

import json
import os
from pathlib import Path

from PySide6 import QtCore


def user_config_directory() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    root = Path(local) if local else Path.home() / "AppData" / "Local"
    return root / "FileRenamer"


def write_json(path: Path, payload: dict) -> None:
    data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    file = QtCore.QSaveFile(str(path))
    if not file.open(QtCore.QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(file.errorString())
    if file.write(data) != len(data):
        message = file.errorString()
        file.cancelWriting()
        raise OSError(message)
    if not file.commit():
        raise OSError(file.errorString())


class AppStateStore:
    """Persist lightweight UI state such as the last selected folder."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else user_config_directory() / "app_state.json"

    def load_last_folder(self) -> str:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, ValueError, RecursionError):
            return ""
        if not isinstance(data, dict) or data.get("version") != 1:
            return ""
        folder = data.get("last_folder", "")
        if not isinstance(folder, str) or not folder.strip():
            return ""
        return folder if Path(folder).is_dir() else ""

    def save_last_folder(self, folder: Path) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.path, {"version": 1, "last_folder": str(folder)})
