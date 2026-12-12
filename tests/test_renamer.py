import os
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import renamer as r


class FolderTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def write(self, name, data=b"sample"):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def preview(self, mode=r.FIND_REPLACE, excluded=(), **kwargs):
        return r.build_preview(r.read_folder(self.folder), r.RenameOptions(mode, **kwargs), excluded)

    def files(self):
        return {p.name: p.read_bytes() for p in self.folder.iterdir() if p.is_file()}


class PreviewTests(FolderTest):
    def test_natural_order_in_both_directions(self):
        for name in ("照片10.JPG", "照片2.JPG", "照片1.JPG"):
            self.write(name)
        files = r.read_folder(self.folder).files
        expected = ["照片1.JPG", "照片2.JPG", "照片10.JPG"]
        self.assertEqual([source.path.name for source in files], expected)
        self.assertEqual([s.path.name for s in r.sort_files(files, descending=True)], expected[::-1])

    def test_sort_by_creation_modification_and_size(self):
        # Distinct synthetic stamps avoid depending on the filesystem's timestamp resolution.
        files = tuple(
            r.SourceFile(self.folder / name, r.FileStamp(0, 0, created, modified, size))
            for name, created, modified, size in (("a", 3, 1, 2), ("b", 1, 2, 3), ("c", 2, 3, 1))
        )
        for field, names in (("created_ns", "bca"), ("modified_ns", "abc"), ("size", "cab")):
            for descending in (False, True):
                with self.subTest(field=field, descending=descending):
                    actual = r.sort_files(files, field, descending)
                    self.assertEqual("".join(s.path.name for s in actual), names[::-1] if descending else names)

    def test_extension_modes_and_extensionless_file(self):
        self.write("portrait.JpG")
        self.write("README")
        for mode, value, expected in (
            (r.EXTENSION_KEEP, "", ["portrait.JpG", "README"]),
            (r.EXTENSION_LOWER, "", ["portrait.jpg", "README"]),
            (r.EXTENSION_UPPER, "", ["portrait.JPG", "README"]),
            (r.EXTENSION_REPLACE, "png", ["portrait.png", "README.png"]),
            (r.EXTENSION_REPLACE, ".png", ["portrait.png", "README.png"]),
        ):
            with self.subTest(mode=mode, value=value):
                self.assertEqual(
                    [e.target_name for e in self.preview(extension_mode=mode, extension=value)], expected
                )
        for value in ("", ".", "...txt", "foo/bar", "bad:ext"):
            with self.subTest(invalid_extension=value), self.assertRaises(ValueError):
                self.preview(extension_mode=r.EXTENSION_REPLACE, extension=value)

    def test_unchecked_rows_are_unchanged_and_do_not_consume_a_number(self):
        for name in ("1.jpg", "2.jpg", "10.jpg"):
            self.write(name)
        entries = self.preview(r.NUMBER, excluded={"2.jpg"}, extension_mode=r.EXTENSION_UPPER)
        self.assertEqual(
            [(e.target_name, e.status, e.checked) for e in entries],
            [("001_1.JPG", r.READY, True), ("2.jpg", r.UNCHANGED, False), ("002_10.JPG", r.READY, True)],
        )

    def test_inserts_creation_or_modification_date_on_either_side(self):
        path = self.write("原文件名.JPG")
        created = int(datetime(2022, 3, 4, 12).timestamp()) * 1_000_000_000
        modified = int(datetime(2024, 5, 6, 12).timestamp()) * 1_000_000_000
        snapshot = r.read_folder(self.folder)
        source = r.SourceFile(path, r.FileStamp(0, 0, created, modified, 6))
        snapshot = replace(snapshot, files=(source,))
        for use_created, date in ((True, "2022-03-04"), (False, "2024-05-06")):
            for as_suffix in (False, True):
                with self.subTest(use_created=use_created, as_suffix=as_suffix):
                    options = r.RenameOptions(
                        r.FILE_DATE, date_use_created=use_created, date_as_suffix=as_suffix
                    )
                    expected = f"原文件名_{date}.JPG" if as_suffix else f"{date}_原文件名.JPG"
                    entry, = r.build_preview(snapshot, options)
                    self.assertEqual((entry.target_name, entry.status), (expected, r.READY))

    def test_conflicts_include_case_insensitive_targets_and_directories(self):
        self.write("photo.jpg")
        self.write("PHOTO.gif")
        self.write("banner.gif")
        (self.folder / "Banner.PNG").mkdir()
        entries = self.preview(extension_mode=r.EXTENSION_REPLACE, extension="png")
        self.assertEqual([e.status for e in entries], [r.CONFLICT] * 3)

    def test_hidden_and_unchecked_files_keep_their_names_reserved(self):
        self.write("photo.jpg")
        self.write("photo.png")
        options = r.RenameOptions(r.FIND_REPLACE, extension_mode=r.EXTENSION_REPLACE, extension="png")
        snapshot = r.read_folder(self.folder)
        all_rows = r.build_preview(snapshot, options, excluded={"photo.png"})
        self.assertEqual([e.status for e in all_rows], [r.CONFLICT, r.UNCHANGED])
        filtered = replace(snapshot, files=snapshot.files[:1])
        self.assertEqual(r.build_preview(filtered, options)[0].status, r.CONFLICT)

    def test_invalid_windows_names_are_blocked(self):
        self.write("original.txt")
        for name in ("", "COM¹", "CON .extra", "name/child", "invalid:", "a" * 252):
            with self.subTest(name=name):
                entry, = self.preview(find="original", replacement=name)
                self.assertEqual(entry.status, r.INVALID)
                with self.assertRaises(r.RenameTransactionError):
                    r.apply_preview([entry])


class AiExtensionTests(FolderTest):
    def test_extension_rules_apply_to_checked_files_without_suggestions(self):
        for name in ("photo.JpG", "archive.Bin", "README"):
            self.write(name)
        contents = r.read_folder(self.folder)
        for mode, extension, names in (
            (r.EXTENSION_KEEP, "", ("archive.Bin", "photo.JpG", "README")),
            (r.EXTENSION_LOWER, "", ("archive.bin", "photo.jpg", "README")),
            (r.EXTENSION_UPPER, "", ("archive.BIN", "photo.JPG", "README")),
            (r.EXTENSION_REPLACE, ".png", ("archive.png", "photo.png", "README.png")),
        ):
            with self.subTest(mode=mode):
                options = r.RenameOptions(r.AI_NAME, extension_mode=mode, extension=extension)
                entries = r.build_preview(contents, options)
                self.assertEqual(tuple(entry.target_name for entry in entries), names)
                self.assertEqual(
                    [entry.status for entry in entries],
                    [r.UNCHANGED if entry.source.path.name == name else r.READY
                     for entry, name in zip(entries, names, strict=True)],
                )

    def test_extension_only_changes_still_detect_conflicts(self):
        self.write("photo.JPG")
        self.write("photo.bin")
        contents = r.read_folder(self.folder)
        options = r.RenameOptions(r.AI_NAME, extension_mode=r.EXTENSION_REPLACE, extension="png")
        entries = r.build_preview(contents, options)
        self.assertEqual([(entry.target_name, entry.status) for entry in entries], [("photo.png", r.CONFLICT)] * 2)


class ManualPreviewTests(FolderTest):
    def test_editing_checks_duplicates_and_hidden_occupied_names(self):
        self.write("a.jpg")
        self.write("b.jpg")
        self.write("occupied.txt")
        contents = r.read_folder(self.folder)
        a, b = [source for source in contents.files if source.path.suffix == ".jpg"]
        visible = replace(contents, files=(a, b))
        options = r.RenameOptions(r.PREFIX, text="new-")
        entries = r.build_preview(visible, options, manual_names={a: "NEW-B.JPG"})
        self.assertEqual([entry.status for entry in entries], [r.CONFLICT, r.CONFLICT])
        entries = r.build_preview(visible, options, manual_names={a: "occupied.txt", b: "fine.txt"})
        self.assertEqual([entry.status for entry in entries], [r.CONFLICT, r.READY])

    def test_manual_full_name_overrides_ai_and_respects_validation_and_exclusion(self):
        self.write("source.jpg")
        contents = r.read_folder(self.folder)
        source = contents.files[0]
        options = r.RenameOptions(r.AI_NAME, extension_mode=r.EXTENSION_UPPER)
        for name, status in (
            ("精修.png", r.READY), ("source.jpg", r.UNCHANGED), ("", r.INVALID),
            ("CON.txt", r.INVALID), ("../escape.jpg", r.INVALID),
        ):
            with self.subTest(name=name):
                entry, = r.build_preview(
                    contents, options, ai_suggested_stems={source: "AI建议"}, manual_names={source: name},
                )
                self.assertEqual((entry.target_name, entry.status), (name, status))
        entry, = r.build_preview(contents, options, ["source.jpg"], manual_names={source: "精修.png"})
        self.assertEqual((entry.target_name, entry.status, entry.checked), ("source.jpg", r.UNCHANGED, False))


class RemoveCharactersTests(FolderTest):
    def test_inclusive_range_from_start_or_end(self):
        self.write("甲乙丙丁戊己.JPG")
        for origin, start, end, expected in (
            (r.REMOVE_FROM_START, 1, 2, "丙丁戊己.JPG"),
            (r.REMOVE_FROM_END, 1, 2, "甲乙丙丁.JPG"),
            (r.REMOVE_FROM_START, 2, 4, "甲戊己.JPG"),
            (r.REMOVE_FROM_END, 2, 4, "甲乙己.JPG"),
            (r.REMOVE_FROM_START, 5, 10, "甲乙丙丁.JPG"),
            (r.REMOVE_FROM_END, 5, 10, "丙丁戊己.JPG"),
            (r.REMOVE_FROM_END, 8, 10, "甲乙丙丁戊己.JPG"),
        ):
            with self.subTest(origin=origin, start=start, end=end):
                entry, = self.preview(r.REMOVE_CHARS, remove_origin=origin, remove_start=start, remove_end=end)
                self.assertEqual(entry.target_name, expected)

    def test_bracket_cleanup_keeps_unmatched_and_supports_nested_pairs(self):
        self.write("【推广[会员]】片名(49)（片尾）{来源}［标签］[残缺.JPG")
        entry, = self.preview(r.REMOVE_CHARS, remove_brackets=True, extension_mode=r.EXTENSION_LOWER)
        self.assertEqual((entry.target_name, entry.status), ("片名[残缺.jpg", r.READY))

    def test_positional_deletion_precedes_bracket_cleanup(self):
        self.write("广告【会员】片名.JPG")
        entry, = self.preview(
            r.REMOVE_CHARS, remove_origin=r.REMOVE_FROM_START, remove_end=2, remove_brackets=True
        )
        self.assertEqual(entry.target_name, "片名.JPG")

    def test_invalid_ranges_are_rejected(self):
        self.write("abc.txt")
        for start, end in ((0, 3), (3, 2), (1, r.MAX_NAME_POSITION + 1)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                self.preview(r.REMOVE_CHARS, remove_origin=r.REMOVE_FROM_END, remove_start=start, remove_end=end)

    def test_empty_stem_and_conflicts_obey_existing_safety_checks(self):
        self.write("【广告】.txt")
        self.write("【来源】片名.txt")
        self.write("片名.txt")
        entries = self.preview(r.REMOVE_CHARS, remove_brackets=True)
        self.assertEqual(
            [(e.target_name, e.status) for e in entries],
            [(".txt", r.INVALID), ("片名.txt", r.CONFLICT), ("片名.txt", r.UNCHANGED)],
        )
        with self.assertRaises(r.RenameTransactionError):
            r.apply_preview(entries)


@unittest.skipUnless(os.name == "nt", "真实文件改名事务在 Windows 上运行")
class TransactionTests(FolderTest):
    def test_undo_redo_and_second_undo_reapply_a_swap(self):
        self.write("a.txt", b"A")
        self.write("b.txt", b"B")
        contents = r.read_folder(self.folder)
        by_name = {source.path.name: source for source in contents.files}
        entries = r.build_preview(
            contents, r.RenameOptions(r.FIND_REPLACE),
            manual_names={by_name["a.txt"]: "b.txt", by_name["b.txt"]: "a.txt"},
        )
        undo_plan = r.apply_preview(entries)
        self.assertEqual(self.files(), {"a.txt": b"B", "b.txt": b"A"})
        redo_plan = r.undo_rename(undo_plan)
        self.assertEqual(self.files(), {"a.txt": b"A", "b.txt": b"B"})
        undo_plan = r.redo_rename(redo_plan)
        self.assertEqual(self.files(), {"a.txt": b"B", "b.txt": b"A"})
        r.undo_rename(undo_plan)
        self.assertEqual(self.files(), {"a.txt": b"A", "b.txt": b"B"})

    def test_redo_checks_target_and_source_changes_after_undo(self):
        self.write("a.txt", b"original")
        redo_plan = r.undo_rename(r.apply_preview(self.preview(r.PREFIX, text="new-")))
        occupied = self.write("new-a.txt", b"external")
        with self.assertRaises(r.RenameTransactionError):
            r.redo_rename(redo_plan)
        self.assertEqual(self.files(), {"a.txt": b"original", "new-a.txt": b"external"})
        occupied.unlink()
        r.redo_rename(redo_plan)
        self.assertEqual(self.files(), {"new-a.txt": b"original"})

        redo_plan = r.undo_rename(r.apply_preview(self.preview(r.PREFIX, text="second-")))
        self.write("new-a.txt", b"edited outside the application")
        with self.assertRaises(r.RenameTransactionError):
            r.redo_rename(redo_plan)
        self.assertEqual(self.files(), {"new-a.txt": b"edited outside the application"})

    def test_batch_and_undo_preserve_contents_and_exclusions(self):
        self.write("1.JPG", b"first")
        self.write("2.JPG", b"second")
        self.write("10.JPG", b"last")
        original = self.files()
        entries = self.preview(r.NUMBER, excluded={"2.JPG"}, extension_mode=r.EXTENSION_LOWER)
        pairs = r.apply_preview(entries)
        self.assertEqual(self.files(), {"001_1.jpg": b"first", "2.JPG": b"second", "002_10.jpg": b"last"})
        r.undo_rename(pairs)
        self.assertEqual(self.files(), original)

    def test_two_phase_rename_supports_swapping_names(self):
        self.write("alpha.txt", b"A")
        self.write("beta.txt", b"B")
        snapshot = r.read_folder(self.folder)
        entries = [r.PreviewEntry(s, name, r.READY) for s, name in zip(snapshot.files, ("beta.txt", "alpha.txt"))]
        pairs = r.apply_preview(entries)
        self.assertEqual(self.files(), {"alpha.txt": b"B", "beta.txt": b"A"})
        r.undo_rename(pairs)
        self.assertEqual(self.files(), {"alpha.txt": b"A", "beta.txt": b"B"})

    def test_case_only_rename_and_undo(self):
        self.write("photo.JPG")
        pairs = r.apply_preview(self.preview(extension_mode=r.EXTENSION_LOWER))
        self.assertEqual(self.files(), {"photo.jpg": b"sample"})
        r.undo_rename(pairs)
        self.assertEqual(self.files(), {"photo.JPG": b"sample"})

    def test_undo_after_reusing_a_recently_vacated_destination(self):
        self.write("old.txt", b"sample")
        # NTFS can borrow the deleted entry's creation timestamp for the rename.
        time.sleep(0.03)
        destination = self.write("new.txt", b"old occupant")
        destination.unlink()
        pairs = r.apply_preview(self.preview(find="old", replacement="new"))
        self.assertEqual(pairs[0].stamp, r.FileStamp.from_stat(destination.stat()))
        r.undo_rename(pairs)
        self.assertEqual(self.files(), {"old.txt": b"sample"})

    def test_destination_created_after_preview_is_never_overwritten(self):
        self.write("one.txt")
        entries = self.preview(r.PREFIX, text="new_")
        self.write("new_one.txt", b"new file")
        with self.assertRaises(r.RenameTransactionError):
            r.apply_preview(entries)
        self.assertEqual(self.files(), {"one.txt": b"sample", "new_one.txt": b"new file"})

    def test_rollback_restores_first_file_after_second_commit_fails(self):
        self.write("one.txt", b"A")
        self.write("two.txt", b"B")
        original = self.files()
        entries = self.preview(r.PREFIX, text="new_")
        move = r._move

        def fail_second_commit(source, target, stamp):
            if target.name == "new_two.txt":
                raise OSError("test failure")
            move(source, target, stamp)

        with patch.object(r, "_move", fail_second_commit), self.assertRaises(r.RenameTransactionError):
            r.apply_preview(entries)
        self.assertEqual(self.files(), original)

    def test_undo_rejects_modified_file_or_occupied_original_name(self):
        for blocked in (True, False):
            with self.subTest(blocked=blocked):
                original_name = f"one_{blocked}.txt"
                changed_name = f"changed_{original_name}"
                self.write(original_name)
                entries = self.preview(find=original_name[:-4], replacement=changed_name[:-4])
                pairs = r.apply_preview(entries)
                self.write(original_name if blocked else changed_name, b"other content")
                before_undo = self.files()
                with self.assertRaises(r.RenameTransactionError):
                    r.undo_rename(pairs)
                self.assertEqual(self.files(), before_undo)
