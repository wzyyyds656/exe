"""Build rename previews and apply them without replacing existing files."""

from __future__ import annotations

import os
import re
import stat
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path


FIND_REPLACE = "查找替换"
PREFIX = "添加前缀"
SUFFIX = "添加后缀"
NUMBER = "按序号编号"
MODES = (FIND_REPLACE, PREFIX, SUFFIX, NUMBER)

UNCHANGED = "不变"
READY = "待改名"
INVALID = "名称无效"
CONFLICT = "目标重名"

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
_DEVICE_NAMES.update(f"{port}{digit}" for port in ("COM", "LPT") for digit in "123456789¹²³")
_TEMPORARY_NAME = re.compile(r"\.renamer-[0-9a-f]{32}\.tmp", re.IGNORECASE)


@dataclass(frozen=True)
class RenameOptions:
    mode: str
    find: str = ""
    replacement: str = ""
    text: str = ""
    start: int = 1
    width: int = 3
    separator: str = "_"
    keep_original: bool = True
    case_sensitive: bool = True


@dataclass(frozen=True)
class FileStamp:
    device: int
    inode: int
    created_ns: int
    modified_ns: int
    size: int

    @classmethod
    def from_stat(cls, info: os.stat_result) -> FileStamp:
        return cls(
            info.st_dev,
            info.st_ino,
            getattr(info, "st_birthtime_ns", info.st_ctime_ns),
            info.st_mtime_ns,
            info.st_size,
        )


@dataclass(frozen=True)
class SourceFile:
    path: Path
    stamp: FileStamp


@dataclass(frozen=True)
class FolderContents:
    files: tuple[SourceFile, ...]
    names: Counter[str]


@dataclass(frozen=True)
class PreviewEntry:
    source: SourceFile
    target_name: str
    status: str


@dataclass(frozen=True)
class RenamePair:
    old_path: Path
    new_path: Path
    stamp: FileStamp


class RenameTransactionError(RuntimeError):
    """An invalid plan or an error while applying a batch."""


def read_folder(folder: Path) -> FolderContents:
    files = []
    names: Counter[str] = Counter()
    for path in folder.absolute().iterdir():
        names[path.name.lower()] += 1
        if not _TEMPORARY_NAME.fullmatch(path.name):
            info = path.lstat()
            if stat.S_ISREG(info.st_mode):
                files.append(SourceFile(path, FileStamp.from_stat(info)))
    files.sort(key=lambda source: (source.path.name.lower(), source.path.name))
    return FolderContents(tuple(files), names)


def _target_stem(path: Path, index: int, options: RenameOptions) -> str:
    stem = path.stem
    match options.mode:
        case "查找替换":
            if not options.find:
                return stem
            if options.case_sensitive:
                return stem.replace(options.find, options.replacement)
            pattern = re.compile(re.escape(options.find), re.IGNORECASE)
            return pattern.sub(lambda _match: options.replacement, stem)
        case "添加前缀":
            return options.text + stem
        case "添加后缀":
            return stem + options.text
        case "按序号编号":
            number = str(options.start + index).zfill(options.width)
            return f"{number}{options.separator}{stem}" if options.keep_original else number
        case _:
            raise ValueError(f"不支持的改名规则：{options.mode}")


def _valid_name(name: str) -> bool:
    device = name.partition(".")[0].rstrip(" ").upper()
    return (
        bool(name)
        and not name.endswith((" ", "."))
        and not _INVALID_CHARS.search(name)
        and not _TEMPORARY_NAME.fullmatch(name)
        and device not in _DEVICE_NAMES
        and len(name.encode("utf-16-le", errors="surrogatepass")) <= 510
    )


def build_preview(contents: FolderContents, options: RenameOptions) -> list[PreviewEntry]:
    """Check conflicts against the folder snapshot, including directories."""
    entries = []
    moving: Counter[str] = Counter()
    targets: Counter[str] = Counter()
    for index, source in enumerate(contents.files):
        stem = _target_stem(source.path, index, options)
        name = stem + source.path.suffix
        if name == source.path.name:
            status = UNCHANGED
        elif not stem or not _valid_name(name):
            status = INVALID
        else:
            status = READY
            moving[source.path.name.lower()] += 1
            targets[name.lower()] += 1
        entries.append(PreviewEntry(source, name, status))

    for index, entry in enumerate(entries):
        key = entry.target_name.lower()
        if entry.status == READY and (targets[key] > 1 or contents.names[key] > moving[key]):
            entries[index] = PreviewEntry(entry.source, entry.target_name, CONFLICT)
    return entries


def _ensure_current(path: Path, stamp: FileStamp) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise RenameTransactionError(f"找不到文件：{path}") from None
    if not stat.S_ISREG(info.st_mode) or FileStamp.from_stat(info) != stamp:
        raise RenameTransactionError(f"文件自上次读取后已变化：{path}")


def _validate_pairs(pairs: list[RenamePair]) -> None:
    groups: dict[Path, list[RenamePair]] = defaultdict(list)
    for pair in pairs:
        if pair.old_path.parent != pair.new_path.parent or not _valid_name(pair.new_path.name):
            raise RenameTransactionError(f"目标文件名无效：{pair.new_path}")
        groups[pair.old_path.parent].append(pair)

    for folder, group in groups.items():
        names = Counter(child.name.lower() for child in folder.iterdir())
        sources = Counter(pair.old_path.name.lower() for pair in group)
        targets = Counter(pair.new_path.name.lower() for pair in group)
        if any(count > 1 for count in sources.values()):
            raise RenameTransactionError("批次中的原文件名重复。")
        for pair in group:
            _ensure_current(pair.old_path, pair.stamp)
            key = pair.new_path.name.lower()
            if targets[key] > 1 or names[key] > sources[key]:
                raise RenameTransactionError(f"目标名称已被占用：{pair.new_path}")


def _move(source: Path, target: Path, stamp: FileStamp) -> None:
    _ensure_current(source, stamp)
    # Windows Path.rename fails if the destination exists, even after validation.
    source.rename(target)


def _transactional_rename(pairs: list[RenamePair]) -> None:
    if os.name != "nt":
        raise RenameTransactionError("批量改名功能需要在 Windows 上运行。")
    _validate_pairs(pairs)
    staged: list[tuple[RenamePair, Path]] = []
    completed: list[tuple[RenamePair, Path]] = []

    try:
        for pair in pairs:
            temporary = pair.old_path.with_name(f".renamer-{uuid.uuid4().hex}.tmp")
            _move(pair.old_path, temporary, pair.stamp)
            staged.append((pair, temporary))
        for pair, temporary in staged:
            _move(temporary, pair.new_path, pair.stamp)
            completed.append((pair, temporary))
    except (OSError, RenameTransactionError) as error:
        pending = {pair: temporary for pair, temporary in staged}
        for pair, temporary in reversed(completed):
            pending[pair] = pair.new_path
            try:
                _move(pair.new_path, temporary, pair.stamp)
            except (OSError, RenameTransactionError):
                continue
            pending[pair] = temporary

        for pair, temporary in reversed(staged):
            if pending[pair] == temporary:
                try:
                    _move(temporary, pair.old_path, pair.stamp)
                except (OSError, RenameTransactionError):
                    continue
                del pending[pair]

        if pending:
            mappings = "\n".join(f"{location} → {pair.old_path.name}" for pair, location in pending.items())
            raise RenameTransactionError(
                f"操作中断，部分文件需要手动恢复。\n{error}\n\n请检查以下位置和原文件名。\n{mappings}"
            ) from error
        raise RenameTransactionError(f"操作中断，已经还原本次更改。\n{error}") from error


def apply_preview(entries: list[PreviewEntry]) -> list[RenamePair]:
    if any(entry.status not in (READY, UNCHANGED) for entry in entries):
        raise RenameTransactionError("请先处理预览中标出的冲突或无效名称。")
    pairs = [
        RenamePair(entry.source.path, entry.source.path.with_name(entry.target_name), entry.source.stamp)
        for entry in entries
        if entry.status == READY
    ]
    _transactional_rename(pairs)
    return pairs


def undo_rename(pairs: list[RenamePair]) -> None:
    reverse_pairs = [RenamePair(pair.new_path, pair.old_path, pair.stamp) for pair in pairs]
    _transactional_rename(reverse_pairs)
