"""Build rename previews and apply them without replacing existing files."""

from __future__ import annotations

import os
import re
import stat
import unicodedata
import uuid
from collections import Counter, defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from ai_config import NAMING_STYLES, STYLE_CHINESE
from photo_date import capture_date


FIND_REPLACE = "查找替换"
PREFIX = "添加前缀"
SUFFIX = "添加后缀"
NUMBER = "按序号编号"
FILE_DATE = "插入文件日期"
REMOVE_CHARS = "删除字符"
AI_NAME = "AI 智能命名"
MODES = (FIND_REPLACE, PREFIX, SUFFIX, NUMBER, FILE_DATE, REMOVE_CHARS, AI_NAME)

AI_IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp"})
AI_TEXT_EXTENSIONS = frozenset({".txt", ".md", ".csv", ".json", ".log"})
AI_DOCUMENT_EXTENSIONS = AI_TEXT_EXTENSIONS | {".docx", ".pdf"}
_AI_EXTENSIONS = AI_IMAGE_EXTENSIONS | AI_DOCUMENT_EXTENSIONS
_IMAGE_NAME_EXTENSIONS = AI_IMAGE_EXTENSIONS | {".gif", ".tif", ".tiff", ".heic", ".avif"}

REMOVE_NONE = "none"
REMOVE_FROM_START = "start"
REMOVE_FROM_END = "end"
REMOVE_ORIGINS = (REMOVE_NONE, REMOVE_FROM_START, REMOVE_FROM_END)
MAX_NAME_POSITION = 255

EXTENSION_KEEP = "保持不变"
EXTENSION_LOWER = "统一转小写"
EXTENSION_UPPER = "统一转大写"
EXTENSION_REPLACE = "替换为指定扩展名"
EXTENSION_MODES = (EXTENSION_KEEP, EXTENSION_LOWER, EXTENSION_UPPER, EXTENSION_REPLACE)

UNCHANGED = "不变"
READY = "待改名"
INVALID = "名称无效"
CONFLICT = "目标重名"

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
_DEVICE_NAMES.update(f"{port}{digit}" for port in ("COM", "LPT") for digit in "123456789¹²³")
_TEMPORARY_NAME = re.compile(r"\.renamer-[0-9a-f]{32}\.tmp", re.IGNORECASE)
_NUMBER_PART = re.compile(r"([0-9]+)")
_BRACKETS = dict(zip("[【(（{［", "]】)）}］"))
_CLOSING_BRACKETS = frozenset(_BRACKETS.values())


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
    extension_mode: str = EXTENSION_KEEP
    extension: str = ""
    date_use_created: bool = False
    date_as_suffix: bool = False
    remove_origin: str = REMOVE_NONE
    remove_start: int = 1
    remove_end: int = 1
    remove_brackets: bool = False
    ai_style: str = STYLE_CHINESE
    ai_custom_prompt: str = ""
    use_regex: bool = False
    date_prefer_exif: bool = False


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
    names_by_parent: Mapping[Path, Counter[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class PreviewEntry:
    source: SourceFile
    target_name: str
    status: str
    checked: bool = True
    detail: str = ""
    skipped: str = ""


@dataclass(frozen=True)
class RenamePair:
    old_path: Path
    new_path: Path
    stamp: FileStamp


class RenameTransactionError(RuntimeError):
    """An invalid plan or an error while applying a batch."""


def _is_link(info: os.stat_result) -> bool:
    # Windows directory junctions are mount-point reparse entries, not symbolic links.
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT


def read_folder(
    folder: Path, include_subfolders: bool = False, *, file_paths: Collection[Path] | None = None,
) -> FolderContents:
    root = folder.absolute()
    files = []
    names_by_parent: dict[Path, Counter[str]] = {}
    pending = [root]
    while pending:
        parent = pending.pop()
        # Recheck before traversing, in case a pending directory was replaced.
        if include_subfolders and _is_link(parent.lstat()):
            if parent == root:
                raise OSError(f"无法递归读取链接目录：{root}")
            continue
        names: Counter[str] = Counter()
        names_by_parent[parent] = names
        for path in parent.iterdir():
            names[path.name.lower()] += 1
            if file_paths is not None and path not in file_paths and not include_subfolders:
                continue
            if _TEMPORARY_NAME.fullmatch(path.name):
                continue
            info = path.lstat()
            if _is_link(info):
                continue
            if stat.S_ISREG(info.st_mode):
                if file_paths is None or path in file_paths:
                    files.append(SourceFile(path, FileStamp.from_stat(info)))
            elif include_subfolders and stat.S_ISDIR(info.st_mode):
                pending.append(path)
    if not include_subfolders:
        return FolderContents(sort_files(files), names_by_parent[root])
    return FolderContents(sort_files(files, root=root), names_by_parent[root], names_by_parent)


def _natural_name(name: str) -> tuple:
    parts = _NUMBER_PART.split(name.casefold())
    return tuple(int(part) if index % 2 else part for index, part in enumerate(parts)), name


def sort_files(
    files: Collection[SourceFile], field: str = "name", descending: bool = False, *, root: Path | None = None,
) -> tuple[SourceFile, ...]:
    def key(source: SourceFile) -> tuple:
        parts = source.path.relative_to(root).parts if root is not None else (source.path.name,)
        return tuple(map(_natural_name, parts))

    if field == "name":
        return tuple(sorted(files, key=key, reverse=descending))
    ordered = sorted(files, key=key)
    ordered.sort(key=lambda source: getattr(source.stamp, field), reverse=descending)
    return tuple(ordered)


def _without_bracketed_text(stem: str) -> str:
    """Keep unmatched brackets and remove correctly matched spans, including nesting."""
    characters: list[str] = []
    openings: list[tuple[str, int]] = []
    for char in stem:
        if char in _BRACKETS:
            openings.append((_BRACKETS[char], len(characters)))
        elif char in _CLOSING_BRACKETS and openings:
            expected, start = openings.pop()
            if char == expected:
                del characters[start:]
                continue
            openings.clear()
        characters.append(char)
    return "".join(characters)


def _remove_characters(stem: str, options: RenameOptions) -> str:
    if options.remove_origin != REMOVE_NONE:
        length = len(stem)
        start = min(options.remove_start - 1, length)
        end = min(options.remove_end, length)
        if options.remove_origin == REMOVE_FROM_END:
            start, end = length - end, length - start
        stem = stem[:start] + stem[end:]
    return _without_bracketed_text(stem) if options.remove_brackets else stem


@lru_cache(maxsize=32)
def _regex_replace(find: str, replacement: str, case_sensitive: bool) -> tuple[re.Pattern[str], str]:
    try:
        pattern = re.compile(find, 0 if case_sensitive else re.IGNORECASE)
    except (re.error, OverflowError, RecursionError) as error:
        raise ValueError(f"正则表达式无效：{error}") from error

    # Accept $1 and $$ alongside Python's \1 and \g<name>.
    def convert(match: re.Match[str]) -> str:
        token = match[0]
        if token == "$$":
            return "$"
        if token.startswith("$"):
            return rf"\g<{token[1:]}>"
        return token

    replacement = re.sub(r"\\[\s\S]|\$\$|\$[0-9]+", convert, replacement)
    try:
        pattern.sub(replacement, "")
    except (re.error, IndexError, OverflowError) as error:
        raise ValueError(f"正则替换内容无效：{error}") from error
    return pattern, replacement


def _target_stem(source: SourceFile, index: int, options: RenameOptions) -> str:
    stem = source.path.stem
    match options.mode:
        case "查找替换":
            if not options.find:
                return stem
            if options.use_regex:
                pattern, replacement = _regex_replace(options.find, options.replacement, options.case_sensitive)
                return pattern.sub(replacement, stem)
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
        case "插入文件日期":
            stamp = source.stamp
            date = capture_date(source.path, stamp) if options.date_prefer_exif else None
            if date is None:
                timestamp = stamp.created_ns if options.date_use_created else stamp.modified_ns
                date = datetime.fromtimestamp(timestamp // 1_000_000_000).date().isoformat()
            return f"{stem}_{date}" if options.date_as_suffix else f"{date}_{stem}"
        case "删除字符":
            return _remove_characters(stem, options)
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


def is_ai_image(source: SourceFile) -> bool:
    return source.path.suffix.lower() in AI_IMAGE_EXTENSIONS


def is_ai_supported(source: SourceFile) -> bool:
    return source.path.suffix.lower() in _AI_EXTENSIONS


def sanitize_ai_stem(text: str, source_suffix: str = "") -> str:
    """Extract a single safe filename stem from model text."""
    extensions = AI_DOCUMENT_EXTENSIONS if source_suffix.lower() in AI_DOCUMENT_EXTENSIONS else _IMAGE_NAME_EXTENSIONS
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("```", "~~~")):
            continue
        line = re.sub(r"^(?:[-*•]\s+|\d+[.)、]\s+|>\s*)", "", line).strip()
        line = re.sub(r"^\**\s*(?:建议(?:文件)?名[称]?|新文件名|文件名|filename)\s*[:：]\s*\**\s*",
                      "", line, flags=re.IGNORECASE)
        line = line.strip(" `*\"'“”‘’")
        base, _, suffix = line.rpartition(".")
        if base and "." + suffix.casefold() in extensions:
            line = base.strip(" `*\"'“”‘’")
        line = unicodedata.normalize("NFC", line)
        line = "".join(char for char in line if unicodedata.category(char) not in {"Cc", "Cf", "Cs"})
        stem = _INVALID_CHARS.sub("_", line).strip(" ._")
        if not stem:
            continue
        stem = stem.encode("utf-16-le")[:360].decode("utf-16-le", errors="ignore").rstrip(" .")
        if stem.partition(".")[0].rstrip(" ").upper() in _DEVICE_NAMES:
            stem = "_" + stem
        return stem
    return ""


def _replacement_extension(value: str) -> str:
    return "." + value.strip().removeprefix(".")


class InvalidExtensionError(ValueError):
    """The replacement extension cannot be used in a Windows filename."""


def validate_options(options: RenameOptions) -> None:
    if options.mode not in MODES or options.extension_mode not in EXTENSION_MODES:
        raise ValueError("无法识别改名规则或扩展名选项。")
    if not isinstance(options.ai_style, str) or options.ai_style not in NAMING_STYLES:
        raise ValueError("请选择有效的命名风格。")
    if options.extension_mode == EXTENSION_REPLACE:
        suffix = _replacement_extension(options.extension)
        if suffix.startswith("..") or not _valid_name(f"x{suffix}"):
            raise InvalidExtensionError("请输入有效的目标扩展名，例如 jpg 或 .jpg。")
    if options.mode == REMOVE_CHARS:
        if options.remove_origin not in REMOVE_ORIGINS:
            raise ValueError("请选择有效的删除方向。")
        if options.remove_origin != REMOVE_NONE and not (
            1 <= options.remove_start <= options.remove_end <= MAX_NAME_POSITION
        ):
            raise ValueError(f"删除位置须在 1 至 {MAX_NAME_POSITION} 之间，且起始位不能大于结束位。")
    if options.mode == FIND_REPLACE and options.use_regex and options.find:
        _regex_replace(options.find, options.replacement, options.case_sensitive)


def build_preview(
    contents: FolderContents,
    options: RenameOptions,
    excluded: Collection[str | Path] = (),
    *,
    ai_suggested_stems: Mapping[SourceFile, str] | None = None,
    manual_names: Mapping[SourceFile, str] | None = None,
) -> list[PreviewEntry]:
    """Check conflicts inside each parent, using the full snapshot before filtering."""
    validate_options(options)
    entries = []
    ai_suggested_stems = ai_suggested_stems or {}
    manual_names = manual_names or {}
    moving: Counter[tuple[Path, str]] = Counter()
    targets: Counter[tuple[Path, str]] = Counter()
    replacement = (
        _replacement_extension(options.extension) if options.extension_mode == EXTENSION_REPLACE else ""
    )
    index = 0
    for source in contents.files:
        if source.path in excluded or source.path.name in excluded or str(source.path) in excluded:
            entries.append(PreviewEntry(source, source.path.name, UNCHANGED, checked=False))
            continue

        if source in manual_names:
            name = manual_names[source]
            valid = _valid_name(name)
            index += 1
        else:
            if options.mode == AI_NAME:
                suggestion = ai_suggested_stems.get(source) if is_ai_supported(source) else None
                stem = source.path.stem if suggestion is None else suggestion
            else:
                try:
                    stem = _target_stem(source, index, options)
                except (OverflowError, OSError):
                    entries.append(PreviewEntry(source, "", INVALID))
                    continue
            index += 1
            suffix = source.path.suffix
            if options.extension_mode == EXTENSION_LOWER:
                suffix = suffix.lower()
            elif options.extension_mode == EXTENSION_UPPER:
                suffix = suffix.upper()
            elif options.extension_mode == EXTENSION_REPLACE:
                suffix = replacement
            name = stem + suffix
            valid = bool(stem) and _valid_name(name)
        if name == source.path.name:
            status = UNCHANGED
        elif not valid:
            status = INVALID
        else:
            status = READY
            moving[source.path.parent, source.path.name.lower()] += 1
            targets[source.path.parent, name.lower()] += 1
        entries.append(PreviewEntry(source, name, status))

    for index, entry in enumerate(entries):
        parent = entry.source.path.parent
        name = entry.target_name.lower()
        key = (parent, name)
        names = contents.names_by_parent.get(parent, contents.names)
        if entry.status == READY and (targets[key] > 1 or names[name] > moving[key]):
            entries[index] = PreviewEntry(entry.source, entry.target_name, CONFLICT)
    return entries


def _ensure_current(path: Path, stamp: FileStamp, *, allow_created_change: bool = False) -> FileStamp:
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise RenameTransactionError(f"找不到文件：{path}") from None
    current = FileStamp.from_stat(info)
    if allow_created_change:
        stamp = replace(stamp, created_ns=current.created_ns)
    if _is_link(info) or not stat.S_ISREG(info.st_mode) or current != stamp:
        raise RenameTransactionError(f"文件自上次读取后已变化：{path}")
    return current


def verify_source(source: SourceFile) -> None:
    _ensure_current(source.path, source.stamp)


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
    # NTFS may assign the previous creation time for a name reused by our moves.
    _ensure_current(source, stamp, allow_created_change=True)
    # Windows Path.rename fails if the destination exists, even after validation.
    source.rename(target)


def _transactional_rename(pairs: list[RenamePair]) -> list[RenamePair]:
    if os.name != "nt":
        raise RenameTransactionError("批量改名功能需要在 Windows 上运行。")
    _validate_pairs(pairs)
    staged: list[tuple[RenamePair, Path]] = []
    completed: list[tuple[RenamePair, Path]] = []
    renamed: list[RenamePair] = []

    try:
        for pair in pairs:
            temporary = pair.old_path.with_name(f".renamer-{uuid.uuid4().hex}.tmp")
            _ensure_current(pair.old_path, pair.stamp)
            _move(pair.old_path, temporary, pair.stamp)
            staged.append((pair, temporary))
        for pair, temporary in staged:
            _move(temporary, pair.new_path, pair.stamp)
            completed.append((pair, temporary))
            stamp = _ensure_current(pair.new_path, pair.stamp, allow_created_change=True)
            renamed.append(replace(pair, stamp=stamp))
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
    return renamed


def apply_preview(entries: list[PreviewEntry]) -> list[RenamePair]:
    if any(entry.status not in (READY, UNCHANGED) for entry in entries):
        raise RenameTransactionError("请先处理预览中标出的冲突或无效名称。")
    pairs = [
        RenamePair(entry.source.path, entry.source.path.with_name(entry.target_name), entry.source.stamp)
        for entry in entries
        if entry.status == READY
    ]
    return _transactional_rename(pairs)


def undo_rename(pairs: list[RenamePair]) -> list[RenamePair]:
    """Undo a batch and return a forward plan stamped after the undo."""
    restored = _transactional_rename(_reverse_pairs(pairs))
    return _reverse_pairs(restored)


def redo_rename(pairs: list[RenamePair]) -> list[RenamePair]:
    """Reapply the forward plan from undo_rename and return a fresh undo history."""
    return _transactional_rename(pairs)


def _reverse_pairs(pairs: list[RenamePair]) -> list[RenamePair]:
    return [RenamePair(pair.new_path, pair.old_path, pair.stamp) for pair in pairs]
