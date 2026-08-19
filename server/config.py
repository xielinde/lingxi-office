"""灵犀办公全局配置。"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

if os.getenv("OFFICE_BASE"):
    BASE_DIR = Path(os.environ["OFFICE_BASE"]).resolve()
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


HOST = _env("OFFICE_HOST", "127.0.0.1")
PORT = int(_env("OFFICE_PORT", "30143"))

OFFICE_BIN = Path(
    _env(
        "OFFICE_BIN",
        str(BASE_DIR / "bin" / "officecli" / "officecli.exe"),
    )
)

WORKSPACE_DIR = Path(_env("OFFICE_WORKSPACE", str(BASE_DIR / "workspace")))
UPLOAD_DIR = WORKSPACE_DIR / "uploads"
ARTIFACT_DIR = WORKSPACE_DIR / "artifacts"
PREVIEW_DIR = WORKSPACE_DIR / "previews"
INDEX_FILE = WORKSPACE_DIR / "index.json"

TEMPLATE_DIR = Path(_env("OFFICE_TEMPLATES", str(RESOURCE_DIR / "templates")))
WEB_DIR = Path(_env("OFFICE_WEB", str(RESOURCE_DIR / "web")))
PROMPT_DIR = Path(_env("OFFICE_PROMPTS", str(RESOURCE_DIR / "server" / "prompts")))

MAX_UPLOAD_MB = int(_env("OFFICE_MAX_UPLOAD_MB", "100"))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024

LLM_BASE_URL = _env("OFFICE_LLM_BASE_URL", "https://opencode.ai/zen/v1")
LLM_API_KEY = _env("OFFICE_LLM_API_KEY", "")
LLM_MODEL = _env("OFFICE_LLM_MODEL", "laguna-s-2.1-free")
LLM_TIMEOUT = float(_env("OFFICE_LLM_TIMEOUT", "120"))

# CapsWriter 离线转写（可选；音频转会议纪要依赖它）
def _capswriter_dir() -> Path:
    env_dir = os.getenv("OFFICE_CAPSWRITER_DIR")
    if env_dir:
        return Path(env_dir)
    # 便携模式：办公套件与 CapsWriter 平级放在 Lingxi 文件夹内时自动识别
    sibling = BASE_DIR.parent / "CapsWriter-Offline-Windows-64bit"
    if sibling.is_dir():
        return sibling
    return Path(
        r"D:\创业\语音转文字\CapsWriter离线视频音频转文字_JimmyCat\CapsWriter-Offline-Windows-64bit"
    )


CAPSWRITER_DIR = _capswriter_dir()
CAPSWRITER_PORT = int(_env("OFFICE_CAPSWRITER_PORT", "6016"))
CAPSWRITER_START_TIMEOUT = int(_env("OFFICE_CAPSWRITER_START_TIMEOUT", "180"))


def ensure_dirs() -> None:
    for d in (WORKSPACE_DIR, UPLOAD_DIR, ARTIFACT_DIR, PREVIEW_DIR, TEMPLATE_DIR):
        d.mkdir(parents=True, exist_ok=True)


ensure_dirs()
