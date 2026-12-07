import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(
    os.getenv("ASTMA_INFO_RUNTIME_DIR") or os.getenv("MEDINFO_RUNTIME_DIR") or ROOT / ".runtime"
).expanduser().resolve()


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    chat_model: str
    embed_model: str
    source_mode: str
    ollama_auth: tuple[str, str] | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        mode = os.getenv("ASTMA_INFO_SOURCE_MODE") or os.getenv("MEDINFO_SOURCE_MODE", "live")
        if mode not in {"live", "snapshot"}:
            raise ValueError("ASTMA_INFO_SOURCE_MODE должен быть live или snapshot.")
        url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        username = os.getenv("OLLAMA_HTTP_USERNAME", "")
        password = os.getenv("OLLAMA_HTTP_PASSWORD", "")
        if bool(username) != bool(password):
            raise ValueError("Для HTTP-аутентификации Ollama нужны имя пользователя и пароль.")
        if username and urlsplit(url).scheme != "https":
            raise ValueError("Для передачи учётных данных Ollama нужен HTTPS.")
        return cls(
            url,
            os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:3b"),
            os.getenv("OLLAMA_EMBED_MODEL", "embeddinggemma"),
            mode,
            (username, password) if username else None,
        )
