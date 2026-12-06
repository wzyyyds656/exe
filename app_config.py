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
