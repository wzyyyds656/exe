"""Local JSON presets for rename rules and extension options."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path

from PySide6 import QtCore

from renamer import FIND_REPLACE, MAX_NAME_POSITION, RenameOptions, validate_options


_FORMAT_VERSION = 1
_OPTION_DEFAULTS = asdict(RenameOptions(FIND_REPLACE))


def _read_options(record: object) -> RenameOptions:
    if not isinstance(record, dict) or "mode" not in record:
        raise ValueError("缺少改名规则。")
    for key, value in record.items():
        if key not in _OPTION_DEFAULTS or type(value) is not type(_OPTION_DEFAULTS[key]):
            raise ValueError(f"预设选项无效：{key}")
    options = RenameOptions(**record)
    if not (0 <= options.start <= 999999 and 1 <= options.width <= 12):
        raise ValueError("预设中的序号设置超出范围。")
    if not (1 <= options.remove_start <= MAX_NAME_POSITION and 1 <= options.remove_end <= MAX_NAME_POSITION):
        raise ValueError("预设中的删除位置超出范围。")
    validate_options(options)
    return options


class PresetStore:
    def __init__(self, path: Path | None = None) -> None:
        if path is None:
            local = os.environ.get("LOCALAPPDATA")
            directory = Path(local) if local else Path.home() / "AppData" / "Local"
            path = directory / "FileRenamer" / "presets.json"
        self.path = path

    def load(self) -> dict[str, RenameOptions]:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            data = json.loads(raw)
            if (
                not isinstance(data, dict)
                or type(data.get("version")) is not int
                or data["version"] != _FORMAT_VERSION
                or not isinstance(data.get("presets"), dict)
            ):
                raise ValueError("预设文件格式或版本无效。")
            presets = {}
            for name, record in data["presets"].items():
                if not name.strip():
                    raise ValueError("预设名称为空。")
                presets[name] = _read_options(record)
            return presets
        except (ValueError, RecursionError) as error:
            raise ValueError(f"无法读取预设文件 {self.path}\n{error}") from error

    def save(self, name: str, options: RenameOptions, *, overwrite: bool = False) -> dict[str, RenameOptions]:
        name = name.strip()
        if not name:
            raise ValueError("请输入预设名称。")
        _read_options(asdict(options))
        return self._update(name, options, overwrite)

    def delete(self, name: str) -> dict[str, RenameOptions]:
        return self._update(name, None, False)

    def _update(
        self, name: str, options: RenameOptions | None, overwrite: bool
    ) -> dict[str, RenameOptions]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QtCore.QLockFile(str(self.path.with_suffix(".lock")))
        if not lock.tryLock(1000):
            raise OSError("无法锁定预设文件，请检查目录权限或稍后重试。")
        try:
            presets = self.load()
            if options is None:
                presets.pop(name, None)
            else:
                if name in presets and not overwrite:
                    raise FileExistsError(name)
                presets[name] = options
            self._write(presets)
            return presets
        finally:
            lock.unlock()

    def _write(self, presets: dict[str, RenameOptions]) -> None:
        payload = {
            "version": _FORMAT_VERSION,
            "presets": {name: asdict(options) for name, options in presets.items()},
        }
        data = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        file = QtCore.QSaveFile(str(self.path))
        if not file.open(QtCore.QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(file.errorString())
        if file.write(data) != len(data):
            file.cancelWriting()
            raise OSError(file.errorString())
        if not file.commit():
            raise OSError(file.errorString())
