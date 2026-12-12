"""Persist and replay each folder's recent rename batches."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from PySide6 import QtCore

from app_config import write_json
from renamer import FileStamp, PreviewEntry, RenamePair, apply_preview, redo_rename, undo_rename


MAX_BATCHES = 50


@dataclass(frozen=True)
class HistoryItem:
    old_path: Path
    new_path: Path
    before: FileStamp
    after: FileStamp

    def pair(self, *, applied: bool) -> RenamePair:
        return RenamePair(self.old_path, self.new_path, self.after if applied else self.before)


@dataclass(frozen=True)
class RenameHistory:
    batches: tuple[tuple[HistoryItem, ...], ...] = ()
    position: int = 0

    @property
    def can_undo(self) -> bool:
        return self.position > 0

    @property
    def can_redo(self) -> bool:
        return self.position < len(self.batches)

    @property
    def last_rename(self) -> list[RenamePair] | None:
        if self.can_undo:
            return [item.pair(applied=True) for item in self.batches[self.position - 1]]
        return None

    def fits_scope(self, paths: Collection[Path] | None, *, undo: bool) -> bool:
        if paths is None or not (self.can_undo if undo else self.can_redo):
            return True
        batch = self.batches[self.position - 1 if undo else self.position]
        return all((item.new_path if undo else item.old_path) in paths for item in batch)

    def apply(self, entries: list[PreviewEntry]) -> tuple[RenameHistory, list[RenamePair]]:
        pairs = apply_preview(entries)
        if not pairs:
            return self, pairs
        before = {entry.source.path: entry.source.stamp for entry in entries}
        batch = tuple(HistoryItem(pair.old_path, pair.new_path, before[pair.old_path], pair.stamp) for pair in pairs)
        batches = (*self.batches[:self.position], batch)[-MAX_BATCHES:]
        return RenameHistory(batches, len(batches)), pairs

    def replay(self, *, undo: bool) -> tuple[RenameHistory, list[RenamePair]]:
        if (undo and not self.can_undo) or (not undo and not self.can_redo):
            return self, []

        index = self.position - 1 if undo else self.position
        batch = self.batches[index]
        plan = [item.pair(applied=undo) for item in batch]
        pairs = undo_rename(plan) if undo else redo_rename(plan)

        # Carry new creation timestamps to batches that expected the exact previous state.
        batches = list(self.batches)
        if undo:
            changes = {(item.old_path, item.before): pair.stamp for item, pair in zip(batch, pairs)}
            for i, earlier in enumerate(batches[:index]):
                batches[i] = tuple(
                    replace(item, after=changes.get((item.new_path, item.after), item.after)) for item in earlier
                )
            batches[index] = tuple(replace(item, before=pair.stamp) for item, pair in zip(batch, pairs))
        else:
            changes = {(item.new_path, item.after): pair.stamp for item, pair in zip(batch, pairs)}
            for i in range(index + 1, len(batches)):
                batches[i] = tuple(
                    replace(item, before=changes.get((item.old_path, item.before), item.before)) for item in batches[i]
                )
            batches[index] = tuple(replace(item, after=pair.stamp) for item, pair in zip(batch, pairs))
        return RenameHistory(tuple(batches), index if undo else index + 1), pairs


class RenameHistoryStore:
    """Store rename records outside the folders that FileRenamer scans."""

    def __init__(self, directory: Path, folder: Path) -> None:
        self.folder = folder
        key = hashlib.sha256(os.path.normcase(str(folder)).encode("utf-8", "surrogatepass")).hexdigest()
        self.path = directory / "rename_history" / f"{key}.json"

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QtCore.QLockFile(str(self.path.with_suffix(".lock")))
        if not lock.tryLock(1000):
            raise OSError("无法锁定改名历史，请稍后重试。")
        try:
            yield
        finally:
            lock.unlock()

    def load(self) -> RenameHistory:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return RenameHistory()
        try:
            if type(data["version"]) is not int or data["version"] != 1:
                raise ValueError("无法识别改名历史的版本。")
            records = data["batches"]
            position = data["position"]
            if (
                not isinstance(records, list) or len(records) > MAX_BATCHES
                or type(position) is not int or not 0 <= position <= len(records)
                or any(not isinstance(batch, list) or not batch for batch in records)
            ):
                raise ValueError("改名历史批次无效。")
            batches = tuple(tuple(self._read_item(item) for item in batch) for batch in records)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"改名历史格式无效：{self.path}") from error
        return RenameHistory(batches, position)

    def _read_item(self, record: dict) -> HistoryItem:
        paths = [Path(record[key]) for key in ("old", "new")]
        if any(path.anchor or not path.name or ".." in path.parts or ":" in str(path) for path in paths):
            raise ValueError("改名历史路径无效。")
        stamps = [record[key] for key in ("before", "after")]
        if any(not isinstance(stamp, dict) or any(type(value) is not int for value in stamp.values()) for stamp in stamps):
            raise ValueError("改名历史文件状态无效。")
        before, after = (FileStamp(**stamp) for stamp in stamps)
        return HistoryItem(self.folder / paths[0], self.folder / paths[1], before, after)

    def save(self, history: RenameHistory) -> None:
        batches = [
            [
                {
                    "old": item.old_path.relative_to(self.folder).as_posix(),
                    "new": item.new_path.relative_to(self.folder).as_posix(),
                    "before": asdict(item.before),
                    "after": asdict(item.after),
                }
                for item in batch
            ]
            for batch in history.batches
        ]
        write_json(self.path, {"version": 1, "position": history.position, "batches": batches})
