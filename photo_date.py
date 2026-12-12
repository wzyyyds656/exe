"""Read capture dates from JPEG EXIF and classic TIFF without decoding pixels."""

import struct
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import BinaryIO


_EXIF_SUFFIXES = {".jpg", ".jpeg", ".tif", ".tiff"}
_JPEG_HEADER_LIMIT = 4 * 1024 * 1024


def _jpeg_exif(stream: BinaryIO) -> bytes | None:
    while stream.tell() < _JPEG_HEADER_LIMIT and stream.read(1) == b"\xff":
        marker = stream.read(1)
        while marker == b"\xff" and stream.tell() < _JPEG_HEADER_LIMIT:
            marker = stream.read(1)
        if not marker or marker in (b"\x00", b"\xff", b"\xda", b"\xd9"):
            return None
        if marker == b"\x01" or 0xD0 <= marker[0] <= 0xD7:
            continue
        length = struct.unpack(">H", stream.read(2))[0] - 2
        if length < 0:
            return None
        if marker == b"\xe1" and length >= 6:
            if stream.read(6) == b"Exif\0\0":
                return stream.read(length - 6)
            length -= 6
        stream.seek(length, 1)
    return None


def _tiff_date(stream: BinaryIO) -> str | None:
    header = stream.read(8)
    endian = {b"II": "<", b"MM": ">"}.get(header[:2])
    if endian is None or len(header) != 8:
        return None
    magic, root_offset = struct.unpack(endian + "HI", header[2:])
    if magic != 42:
        return None

    def entries(offset: int, wanted: set[int]) -> dict[int, tuple[int, int, bytes]]:
        if offset < 8:
            return {}
        stream.seek(offset)
        count = struct.unpack(endian + "H", stream.read(2))[0]
        if count > 4096:
            return {}
        found = {}
        for _ in range(count):
            tag, kind, length, value = struct.unpack(endian + "HHI4s", stream.read(12))
            if tag in wanted:
                found[tag] = kind, length, value
        return found

    base = entries(root_offset, {0x8769, 0x0132, 0x9003, 0x9004})
    exif = {}
    pointer = base.get(0x8769)
    if pointer and pointer[:2] == (4, 1):
        try:
            exif = entries(struct.unpack(endian + "I", pointer[2])[0], {0x9003, 0x9004})
        except (OSError, struct.error):
            pass
    for item in (exif.get(0x9003), base.get(0x9003), exif.get(0x9004), base.get(0x9004), base.get(0x0132)):
        if item is None or item[0] != 2 or item[1] < 19:
            continue
        stream.seek(struct.unpack(endian + "I", item[2])[0])
        raw = stream.read(19)
        try:
            return datetime.strptime(raw.decode("ascii"), "%Y:%m:%d %H:%M:%S").date().isoformat()
        except ValueError:
            continue
    return None


@lru_cache(maxsize=4096)
def _cached_date(path: Path, stamp: object) -> str | None:
    # The file snapshot invalidates both successful and failed reads after a refresh.
    try:
        with path.open("rb") as stream:
            if stream.read(2) == b"\xff\xd8":
                exif = _jpeg_exif(stream)
                return _tiff_date(BytesIO(exif)) if exif else None
            stream.seek(0)
            return _tiff_date(stream)
    except (OSError, ValueError, struct.error):
        return None


def capture_date(path: Path, stamp: object) -> str | None:
    return _cached_date(path, stamp) if path.suffix.lower() in _EXIF_SUFFIXES else None
