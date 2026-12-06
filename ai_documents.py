"""Extract a short text excerpt for AI naming without changing the source file."""

import codecs
from itertools import islice
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from renamer import AI_TEXT_EXTENSIONS, RenameTransactionError, SourceFile, verify_source


MAX_DOCUMENT_CHARS = 2500
_TEXT_READ_BYTES = MAX_DOCUMENT_CHARS * 4 + len(codecs.BOM_UTF8)
_MAX_WORD_XML_BYTES = 16 * 1024 * 1024
_WORD_NAMESPACES = (
    "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}",
    "{http://purl.oclc.org/ooxml/wordprocessingml/main}",
)
_WORD_TEXT = {namespace + "t" for namespace in _WORD_NAMESPACES}
_WORD_SPACING = {
    namespace + tag: space
    for namespace in _WORD_NAMESPACES
    for tag, space in (("p", "\n"), ("tab", "\t"), ("br", "\n"), ("cr", "\n"))
}


class DocumentError(RuntimeError):
    """A safe, user-facing extraction error."""


class NoDocumentText(DocumentError):
    """A readable document with no text to send."""


def _read_text(path: Path) -> str:
    with path.open("rb") as stream:
        prefix = stream.read(_TEXT_READ_BYTES + 1)
    complete = len(prefix) <= _TEXT_READ_BYTES
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return codecs.getincrementaldecoder(encoding)().decode(prefix[:_TEXT_READ_BYTES], final=complete)
        except UnicodeDecodeError:
            continue
    raise DocumentError("无法读取文本编码，请将文件另存为 UTF-8 或 GB18030。")


def _read_docx(path: Path) -> str:
    try:
        with ZipFile(path) as archive:
            main_xml = archive.getinfo("word/document.xml")
            if main_xml.file_size > _MAX_WORD_XML_BYTES:
                raise DocumentError("Word 正文 XML 超出提取大小限制。")
            if main_xml.flag_bits & 1:
                raise DocumentError("Word 文档已加密，请解密后再尝试。")
            with archive.open(main_xml) as stream:
                parts = []
                remaining = MAX_DOCUMENT_CHARS
                for _, node in ElementTree.iterparse(stream):
                    text = node.text if node.tag in _WORD_TEXT else _WORD_SPACING.get(node.tag)
                    node.clear()
                    if text:
                        parts.append(text[:remaining])
                        remaining -= len(parts[-1])
                        if not remaining:
                            break
                return "".join(parts)
    except (BadZipFile, ElementTree.ParseError, EOFError, KeyError, NotImplementedError, ZlibError):
        raise DocumentError("无法读取 Word 正文，请检查 DOCX 文件是否损坏。") from None


def _read_pdf(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise DocumentError("PDF 已加密，请解密后再尝试。")
            parts = []
            remaining = MAX_DOCUMENT_CHARS
            for page in islice(reader.pages, 2):
                text = (page.extract_text() or "").strip()
                if any(char.isalnum() for char in text):
                    parts.append(text[:remaining])
                    remaining -= len(parts[-1]) + 1
                    if remaining <= 0:
                        break
    except (PyPdfError, ValueError, TypeError, KeyError, IndexError, NotImplementedError, RecursionError, OverflowError):
        raise DocumentError("无法读取 PDF 正文，请检查 PDF 文件是否损坏。") from None
    excerpt = "\n".join(parts)
    if not excerpt:
        raise NoDocumentText("扫描版 PDF 暂无可提取文字")
    return excerpt


def extract_document_text(source: SourceFile) -> str:
    suffix = source.path.suffix.lower()
    try:
        verify_source(source)
        if suffix in AI_TEXT_EXTENSIONS:
            excerpt = _read_text(source.path)
        elif suffix == ".docx":
            excerpt = _read_docx(source.path)
        elif suffix == ".pdf":
            excerpt = _read_pdf(source.path)
        else:
            raise DocumentError("不支持此文档格式。")
        verify_source(source)
    except (OSError, RenameTransactionError):
        raise DocumentError("文档无法读取或已变化，请重新读取文件夹。") from None
    excerpt = excerpt[:MAX_DOCUMENT_CHARS].strip()
    if not excerpt:
        raise NoDocumentText("文档暂无可提取文字")
    if "\x00" in excerpt:
        raise DocumentError("文档包含无法识别的文本，请检查文件格式或编码。")
    return excerpt
