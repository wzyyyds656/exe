"""Capture-date precedence, fallback, and compatibility with old presets."""

import json
import struct
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import photo_date
from presets import PresetStore
from renamer import FILE_DATE, RenameOptions, build_preview, read_folder


def tiff_dates(original=b"2021:02:03 04:05:06", digitized=b"2022:03:04 05:06:07", endian="<"):
    root, exif, data = 8, 38, 68
    fields = [
        (0x0132, 2, 20, data),
        (0x8769, 4, 1, exif),
        (0x9003, 2, 20, data + 20),
        (0x9004, 2, 20, data + 40),
    ]

    def directory(entries):
        return struct.pack(endian + "H", len(entries)) + b"".join(
            struct.pack(endian + "HHII", *entry) for entry in entries
        ) + bytes(4)

    marker = b"II" if endian == "<" else b"MM"
    return (
        marker + struct.pack(endian + "HI", 42, root)
        + directory(fields[:2]) + directory(fields[2:])
        + b"2023:04:05 06:07:08\0" + original + b"\0" + digitized + b"\0"
    )


def jpeg_exif(tiff):
    exif = b"Exif\0\0" + tiff
    return b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif


class PhotoDateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_jpeg_and_tiff_use_capture_dates_in_tag_priority_order(self):
        (self.root / "photo.JPG").write_bytes(b"\xff\xd8" + jpeg_exif(tiff_dates()) + b"\xff\xd9")
        (self.root / "scan.tiff").write_bytes(tiff_dates(original=b"invalid------------", endian=">"))
        (self.root / "fallback.tif").write_bytes(tiff_dates(
            original=b"invalid------------", digitized=b"invalid------------",
        ))
        options = RenameOptions(FILE_DATE, date_as_suffix=True, date_prefer_exif=True)
        names = {entry.source.path.name: entry.target_name for entry in build_preview(read_folder(self.root), options)}
        self.assertEqual(names, {
            "photo.JPG": "photo_2021-02-03.JPG",
            "scan.tiff": "scan_2022-03-04.tiff",
            "fallback.tif": "fallback_2023-04-05.tif",
        })

    def test_missing_or_invalid_exif_falls_back_to_selected_system_date(self):
        (self.root / "damaged.jpg").write_bytes(b"\xff\xd8\xff\xe1\x00")
        (self.root / "no-exif.jpeg").write_bytes(b"\xff\xd8\xff\xd9")
        (self.root / "document.txt").write_bytes(tiff_dates())
        contents = read_folder(self.root)
        for use_created in (False, True):
            options = RenameOptions(FILE_DATE, date_prefer_exif=True, date_use_created=use_created)
            for entry in build_preview(contents, options):
                stamp = entry.source.stamp
                timestamp = stamp.created_ns if use_created else stamp.modified_ns
                date = datetime.fromtimestamp(timestamp // 1_000_000_000).date().isoformat()
                self.assertEqual(entry.target_name, f"{date}_{entry.source.path.name}")

    def test_reuses_exif_on_preview_refresh_and_reloads_when_snapshot_changes(self):
        path = self.root / "photo.jpg"
        data = b"\xff\xd8" + jpeg_exif(tiff_dates()) + b"\xff\xd9"
        path.write_bytes(data)
        options = RenameOptions(FILE_DATE, date_prefer_exif=True)
        with patch("photo_date._tiff_date", wraps=photo_date._tiff_date) as read:
            for _ in range(2):
                self.assertEqual(build_preview(read_folder(self.root), options)[0].target_name, "2021-02-03_photo.jpg")
            self.assertEqual(read.call_count, 1)
            path.write_bytes(data.replace(b"2021:", b"2019:") + bytes(1))
            self.assertEqual(build_preview(read_folder(self.root), options)[0].target_name, "2019-02-03_photo.jpg")
            self.assertEqual(read.call_count, 2)

    def test_old_preset_defaults_to_system_date_and_new_option_round_trips(self):
        store = PresetStore(self.root / "presets.json")
        store.path.write_text(json.dumps({"version": 1, "presets": {"legacy": {"mode": FILE_DATE}}}), encoding="utf-8")
        self.assertFalse(store.load()["legacy"].date_prefer_exif)
        options = RenameOptions(FILE_DATE, date_prefer_exif=True)
        store.save("capture", options)
        self.assertEqual(store.load()["capture"], options)
