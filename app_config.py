"""Location and atomic writes for per-user application settings."""

import json
import os
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from PySide6 import QtCore


_MAX_RECENT_FOLDERS = 8


@dataclass(frozen=True)
class WindowState:
    dark_mode: bool = False
    width: int = 1040
    height: int = 720
    maximized: bool = False
    x: int | None = None
    y: int | None = None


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


def valid_recent_folders(candidates: Iterable[object]) -> list[str]:
    folders = []
    seen = set()
    for candidate in candidates:
        if not isinstance(candidate, str) or not candidate.strip():
            continue
        try:
            folder = Path(os.path.abspath(candidate))
            if folder in seen or not folder.is_dir():
                continue
        except (OSError, ValueError):
            continue
        folders.append(str(folder))
        seen.add(folder)
        if len(folders) == _MAX_RECENT_FOLDERS:
            break
    return folders


class AppStateStore:
    """Persist lightweight UI state such as the last selected folder."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else user_config_directory() / "app_state.json"

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, ValueError, RecursionError):
            return {}
        return data if isinstance(data, dict) and data.get("version") == 1 else {}

    def load_last_folder(self) -> str:
        folders = valid_recent_folders([self._load().get("last_folder")])
        return folders[0] if folders else ""

    @staticmethod
    def _history_entries(data: dict) -> list[object]:
        recent = data.get("recent_folders")
        return [data.get("last_folder"), *(recent if isinstance(recent, list) else [])]

    def load_recent_folders(self) -> list[str]:
        return valid_recent_folders(self._history_entries(self._load()))

    def save_last_folder(self, folder: Path) -> list[str]:
        def changes(state: dict) -> dict:
            recent = valid_recent_folders([str(folder), *self._history_entries(state)])
            return {"last_folder": str(folder), "recent_folders": recent}

        return self._update(changes)["recent_folders"]

    def load_window_state(self) -> WindowState:
        state = self._load()
        defaults = WindowState()
        values = {}
        for key, default in asdict(defaults).items():
            value = state.get(key)
            if key in ("x", "y"):
                if type(value) is int and -(2**30) < value < 2**30:
                    values[key] = value
            elif type(value) is type(default) and (type(value) is bool or 0 < value < 2**30):
                values[key] = value
        return WindowState(**values)

    def save_window_state(self, state: WindowState) -> None:
        self._update(lambda _state: asdict(state))

    def _update(self, changes: Callable[[dict], dict]) -> dict:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QtCore.QLockFile(str(self.path.with_suffix(".lock")))
        if not lock.tryLock(1000):
            raise OSError("无法锁定应用状态。")
        try:
            state = self._load()
            updated = {**state, **changes(state), "version": 1}
            if state != updated:
                write_json(self.path, updated)
            return updated
        finally:
            lock.unlock()
