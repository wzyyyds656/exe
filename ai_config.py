"""AI endpoint settings and Windows user-level storage for credentials."""

from __future__ import annotations

import base64
import ctypes
import json
import os
from ctypes import wintypes
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from app_config import user_config_directory, write_json


OPENAI_COMPATIBLE = "openai"
OLLAMA_NATIVE = "ollama"
DEFAULT_URLS = {
    OPENAI_COMPATIBLE: "https://api.openai.com/v1",
    OLLAMA_NATIVE: "http://127.0.0.1:11434",
}
SERVICE_TEMPLATES = {
    "OpenAI 官方": (OPENAI_COMPATIBLE, DEFAULT_URLS[OPENAI_COMPATIBLE]),
    "DeepSeek": (OPENAI_COMPATIBLE, "https://api.deepseek.com/v1"),
    "通义千问 DashScope（北京）": (OPENAI_COMPATIBLE, "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    "智谱 BigModel": (OPENAI_COMPATIBLE, "https://open.bigmodel.cn/api/paas/v4"),
    "硅基流动 SiliconFlow": (OPENAI_COMPATIBLE, "https://api.siliconflow.cn/v1"),
    "Gemini 兼容端点": (OPENAI_COMPATIBLE, "https://generativelanguage.googleapis.com/v1beta/openai"),
    "本地 Ollama": (OLLAMA_NATIVE, DEFAULT_URLS[OLLAMA_NATIVE]),
}

STYLE_CHINESE = "chinese"
STYLE_DATE = "date"
STYLE_KEYWORDS = "keywords"
STYLE_CUSTOM = "custom"
STYLE_PHOTO_ARCHIVE = "photo_archive"
STYLE_EXPENSE = "expense"
STYLE_OFFICE_DOCUMENT = "office_document"
STYLE_ASSET_TAGS = "asset_tags"
NAMING_STYLES = {
    STYLE_CHINESE: "简洁中文描述",
    STYLE_DATE: "日期_内容摘要",
    STYLE_KEYWORDS: "英文关键词",
    STYLE_PHOTO_ARCHIVE: "照片 / 截图归档",
    STYLE_EXPENSE: "发票 / 报销单",
    STYLE_OFFICE_DOCUMENT: "办公 / 学习文档",
    STYLE_ASSET_TAGS: "素材库标签",
    STYLE_CUSTOM: "自定义要求",
}


@dataclass(frozen=True)
class AiSettings:
    provider: str = OPENAI_COMPATIBLE
    base_url: str = DEFAULT_URLS[OPENAI_COMPATIBLE]
    api_key: str = field(default="", repr=False)
    model: str = ""
    style: str = STYLE_CHINESE
    custom_prompt: str = ""

    def endpoint(self) -> str:
        return self._endpoint("chat/completions", "chat")

    def models_endpoint(self) -> str:
        return self._endpoint("models", "tags")

    def _endpoint(self, openai_route: str, ollama_route: str) -> str:
        if self.provider not in DEFAULT_URLS:
            raise ValueError("请选择有效的接口类型。")
        try:
            parsed = urlsplit(self.base_url)
            host = parsed.hostname
            port = parsed.port
        except ValueError:
            raise ValueError("接口地址格式无效。") from None
        if (
            parsed.scheme not in ("http", "https")
            or not host
            or port == 0
            or parsed.username is not None
            or parsed.query
            or parsed.fragment
            or any(char.isspace() or ord(char) < 32 for char in self.base_url)
            or "\\" in self.base_url
        ):
            raise ValueError("请输入有效的 HTTP(S) 接口地址，API Key 请填写在专用输入框。")

        path = parsed.path.rstrip("/")
        if self.provider == OLLAMA_NATIVE:
            for suffix in ("/api/chat", "/api/tags"):
                if path.endswith(suffix):
                    path = path.removesuffix(suffix) + "/api"
                    break
            path = (path if path.endswith("/api") else path + "/api") + "/" + ollama_route
        else:
            path = (path or "/v1").removesuffix("/chat/completions").removesuffix("/models")
            path += "/" + openai_route
        return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))

    def validate_connection(self) -> None:
        self.endpoint()
        if any(not 33 <= ord(char) <= 126 for char in self.api_key):
            raise ValueError("API Key 包含空格或无效字符。")

    def validate(self) -> None:
        self.validate_connection()
        if not self.model.strip():
            raise ValueError("请输入模型名称。")
        if self.style not in NAMING_STYLES:
            raise ValueError("请选择有效的命名风格。")
        if self.style == STYLE_CUSTOM and not self.custom_prompt.strip():
            raise ValueError("请输入自定义命名要求。")


class _Blob(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _protect(data: bytes, decrypt: bool = False) -> bytes:
    if os.name != "nt":
        raise OSError("保存或读取 API Key 需要 Windows 凭据保护。")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    operation = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    operation.argtypes = (
        ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob),
    )
    operation.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.LocalFree.restype = ctypes.c_void_p
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, result = _Blob(len(data), buffer), _Blob()
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.length)
    finally:
        kernel32.LocalFree(result.data)


class AiConfigStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else user_config_directory() / "ai_config.json"

    def load(self) -> AiSettings:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return AiSettings()
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or data.pop("version", None) != 1 or "api_key" in data:
                raise ValueError
            if not all(isinstance(value, str) for value in data.values()):
                raise ValueError
            encrypted = data.pop("protected_api_key", "")
            key = _protect(base64.b64decode(encrypted, validate=True), decrypt=True).decode("utf-8") if encrypted else ""
            settings = AiSettings(api_key=key, **data)
            settings.validate()
            return settings
        except (OSError, ValueError, TypeError, RecursionError):
            raise ValueError("无法读取 AI 设置或解密 API Key，请重新填写并保存。") from None

    def save(self, settings: AiSettings) -> None:
        settings.validate()
        data = asdict(settings)
        key = data.pop("api_key")
        if key:
            data["protected_api_key"] = base64.b64encode(_protect(key.encode("utf-8"))).decode("ascii")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.path, {"version": 1, **data})
