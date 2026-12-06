import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from PySide6 import QtGui, QtWidgets
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ai_config import OLLAMA_NATIVE, OPENAI_COMPATIBLE, STYLE_CUSTOM, AiSettings
from ai_documents import MAX_DOCUMENT_CHARS, DocumentError, NoDocumentText, extract_document_text
from ai_session import AiSession
from renamer import AI_NAME, CONFLICT, READY, UNCHANGED, RenameOptions, build_preview, read_folder
from test_ai_worker import FixtureEndpoint, spin_until


def write_pdf(path, *pages):
    """Write a PDF with text pages and image-only pages (None)."""
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(220, 100)
        stream = DecodedStreamObject()
        if text is None:
            stream.set_data(b"q 50 0 0 50 20 20 cm BI /W 1 /H 1 /CS /RGB /BPC 8 ID \xff\x00\x00\nEI Q")
        else:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            })
            stream.set_data(b"BT /F1 12 Tf 12 70 Td (" + text.encode("ascii") + b") Tj ET")
        page.replace_contents(stream)
    with path.open("wb") as file:
        writer.write(file)


class DocumentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def source(self, name):
        return next(source for source in read_folder(self.folder).files if source.path.name == name)

    def test_text_formats_and_encodings_use_bounded_character_prefix(self):
        for name, encoding, chinese in (
            ("brief.TXT", "utf-8-sig", "项目周报"),
            ("readme.md", "utf-8", "项目😀"),
            ("spend.csv", "gbk", "名称,预算"),
            ("fields.json", "gb18030", "标题𠀀"),
            ("runtime.log", "gb18030", "运行日志"),
        ):
            with self.subTest(name=name):
                original = (chinese * 900).encode(encoding)
                path = self.folder / name
                path.write_bytes(original)
                self.assertEqual(extract_document_text(self.source(name)), (chinese * 900)[:MAX_DOCUMENT_CHARS])
                self.assertEqual(path.read_bytes(), original)

    def test_changed_text_is_rejected_and_empty_text_skipped(self):
        path = self.folder / "empty.txt"
        path.write_text("   \n", encoding="utf-8")
        source = self.source(path.name)
        with self.assertRaises(NoDocumentText):
            extract_document_text(source)
        path.write_text("new content", encoding="utf-8")
        with self.assertRaisesRegex(DocumentError, "已变化"):
            extract_document_text(source)

    def test_docx_extracts_body_runs_breaks_and_table_text(self):
        path = self.folder / "report.docx"
        namespace = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        body = (
            f'<w:document xmlns:w="{namespace}"><w:body>'
            '<w:p><w:r><w:t>季度</w:t></w:r><w:r><w:t>报告</w:t><w:tab/><w:t>A</w:t></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>表单</w:t><w:br/><w:t>内容</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            f'<w:p><w:r><w:t>{"预算" * 1500}</w:t></w:r></w:p></w:body></w:document>'
        )
        with ZipFile(path, "w") as archive:
            archive.writestr("word/header1.xml", "unshared header")
            archive.writestr("word/document.xml", body.encode("utf-8"))
        expected = "季度报告\tA\n表单\n内容\n" + "预算" * 1500
        self.assertEqual(extract_document_text(self.source(path.name)), expected[:MAX_DOCUMENT_CHARS])

    def test_bad_docx_is_an_extraction_error(self):
        path = self.folder / "invalid.docx"
        with ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", b"<invalid")
        with self.assertRaisesRegex(DocumentError, "无法读取 Word 正文"):
            extract_document_text(self.source(path.name))

    def test_pdf_extracts_up_to_two_pages_and_limits_characters(self):
        path = self.folder / "handbook.pdf"
        first = "A" * 1400
        second = "B" * 1400
        write_pdf(path, first, second, "excluded third page")
        self.assertEqual(extract_document_text(self.source(path.name)), (first + "\n" + second)[:MAX_DOCUMENT_CHARS])

    def test_pdf_reads_second_page_after_a_scan_and_still_ignores_third(self):
        path = self.folder / "mixed.pdf"
        write_pdf(path, None, "second-page text", "excluded third page")
        self.assertEqual(extract_document_text(self.source(path.name)), "second-page text")

    def test_image_only_pdf_is_skipped(self):
        path = self.folder / "scan.pdf"
        write_pdf(path, None, None)
        with self.assertRaisesRegex(NoDocumentText, "扫描版 PDF 暂无可提取文字"):
            extract_document_text(self.source(path.name))


class DocumentQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.session = AiSession(self.app)
        self.done = []
        self.session.finished.connect(lambda *args: self.done.append(args))
        self.addCleanup(self._close_session)

    def _close_session(self):
        self.session.cancel()
        self.assertTrue(spin_until(lambda: not self.session.running))
        self.session.deleteLater()

    def test_openai_queue_routes_documents_and_images_and_skips_scans(self):
        excerpt = "采购计划：" + "办公用品" * 1000
        (self.folder / "1-private-name.txt").write_text(excerpt, encoding="utf-8")
        write_pdf(self.folder / "2-scan.pdf", None)
        image = QtGui.QImage(30, 20, QtGui.QImage.Format.Format_RGB32)
        image.fill(0xff336699)
        self.assertTrue(image.save(str(self.folder / "3-image.png")))
        (self.folder / "采购_计划.txt").touch()
        folder = read_folder(self.folder)
        text, scan, image, occupied = folder.files

        def respond(index):
            name = "文件名： “采购:计划?.TXT”" if index == 1 else "办公场景.png"
            return 200, {"choices": [{"message": {"content": name}}]}, {}

        endpoint = FixtureEndpoint(respond)
        self.addCleanup(endpoint.close)
        settings = AiSettings(
            provider=OPENAI_COMPATIBLE, base_url=endpoint.base_url, model="fixture",
            style=STYLE_CUSTOM, custom_prompt="使用审批主题",
        )
        self.session.start(settings, (text, scan, image))
        self.assertTrue(spin_until(lambda: bool(self.done)))
        self.assertEqual(self.done, [(False, 2, 0, 1)])
        self.assertEqual(self.session.skipped, {scan: "扫描版 PDF 暂无可提取文字"})
        self.assertEqual(len(endpoint.requests), 2)
        path, request = endpoint.requests[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertIn(settings.custom_prompt, request["messages"][0]["content"])
        self.assertEqual(request["messages"][1], {"role": "user", "content": excerpt[:MAX_DOCUMENT_CHARS]})
        self.assertNotIn(text.path.name, str(request))
        _, request = endpoint.requests[1]
        self.assertEqual(request["messages"][0]["content"][1]["type"], "image_url")
        entries = build_preview(folder, RenameOptions(AI_NAME), ai_suggested_stems=self.session.suggestions)
        self.assertEqual([(entry.target_name, entry.status) for entry in entries], [
            (occupied.path.name, CONFLICT), (scan.path.name, UNCHANGED), ("办公场景.png", READY),
            (occupied.path.name, UNCHANGED),
        ])

    def test_ollama_text_request_uses_plain_text_and_cleans_document_extension(self):
        excerpt = "升级说明"
        (self.folder / "brief.md").write_bytes(excerpt.encode("gbk"))
        source, = read_folder(self.folder).files
        endpoint = FixtureEndpoint(lambda _: (200, {"message": {"content": "文件名：升级说明.md"}}, {}))
        self.addCleanup(endpoint.close)
        self.session.start(AiSettings(provider=OLLAMA_NATIVE, base_url=endpoint.base_url, model="text"), (source,))
        self.assertTrue(spin_until(lambda: bool(self.done)))
        self.assertEqual(self.done, [(False, 1, 0, 0)])
        path, request = endpoint.requests[0]
        self.assertEqual(path, "/api/chat")
        self.assertEqual(request["messages"][1], {"role": "user", "content": excerpt})
        self.assertEqual(self.session.suggestions, {source: "升级说明"})
