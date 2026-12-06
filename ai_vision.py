"""Prepare in-memory images and the two supported vision request formats."""

from __future__ import annotations

import base64

from PySide6 import QtCore, QtGui

from ai_config import OLLAMA_NATIVE, AiSettings
from ai_protocol import AiNamingError, chat_request_body, naming_prompt
from renamer import RenameTransactionError, SourceFile, verify_source


MAX_IMAGE_EDGE = 1024
_IMAGE_FORMATS = frozenset({b"jpeg", b"jpg", b"png", b"webp", b"bmp"})


def _fit_image_size(size: QtCore.QSize) -> QtCore.QSize:
    scaled = size.scaled(MAX_IMAGE_EDGE, MAX_IMAGE_EDGE, QtCore.Qt.AspectRatioMode.KeepAspectRatio)
    return QtCore.QSize(max(1, scaled.width()), max(1, scaled.height()))


def prepare_image(source: SourceFile) -> bytes:
    """Decode and downscale a read-only source, then encode a fresh image without metadata."""
    try:
        verify_source(source)
        reader = QtGui.QImageReader(str(source.path))
        reader.setAutoTransform(True)
        original_size = reader.size()
        if not original_size.isValid() or bytes(reader.format()).lower() not in _IMAGE_FORMATS:
            raise AiNamingError("无法读取图片或图片格式不受支持。")
        if max(original_size.width(), original_size.height()) > MAX_IMAGE_EDGE:
            reader.setScaledSize(_fit_image_size(original_size))
        image = reader.read()
        verify_source(source)
    except (OSError, RenameTransactionError):
        raise AiNamingError("图片无法读取或已变化，请重新读取文件夹。") from None
    if image.isNull():
        raise AiNamingError("无法解码图片，文件可能已损坏或超过读取限制。")
    if max(image.width(), image.height()) > MAX_IMAGE_EDGE:
        image = image.scaled(
            _fit_image_size(image.size()), QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation,
        )

    clean = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_RGB32)
    if clean.isNull():
        raise AiNamingError("无法创建缩放后的图片。")
    clean.fill(QtCore.Qt.GlobalColor.white)
    with QtGui.QPainter(clean) as painter:
        painter.drawImage(0, 0, image)
    buffer = QtCore.QBuffer()
    if not buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly) or not clean.save(buffer, "JPEG", 85):
        raise AiNamingError("无法编码待发送图片。")
    return bytes(buffer.data())


def build_request_body(settings: AiSettings, source: SourceFile, jpeg: bytes) -> bytes:
    return vision_request_body(settings, naming_prompt(settings, source, image=True), jpeg)


def vision_request_body(settings: AiSettings, prompt: str, jpeg: bytes) -> bytes:
    encoded = base64.b64encode(jpeg).decode("ascii")
    if settings.provider == OLLAMA_NATIVE:
        message = {"role": "user", "content": prompt, "images": [encoded]}
    else:
        message = {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}},
            ],
        }
    return chat_request_body(settings, [message])
