"""工作区文件索引：产物、上传文件、模板。"""

import json
import shutil
import threading
from pathlib import Path
from typing import Any

from . import config, office

_lock = threading.Lock()


def _read_index() -> list[dict[str, Any]]:
    if not config.INDEX_FILE.exists():
        return []
    try:
        return json.loads(config.INDEX_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _write_index(items: list[dict[str, Any]]) -> None:
    config.INDEX_FILE.write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def save_artifact(
    kind: str,
    path: Path,
    title: str,
    preview_path: Path | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = path.resolve()
    record = {
        "id": office.new_id(),
        "kind": kind,
        "title": title,
        "filename": path.name,
        "ext": path.suffix.lstrip(".").lower(),
        "path": str(path.relative_to(config.WORKSPACE_DIR)),
        "size": path.stat().st_size if path.exists() else 0,
        "preview": (
            str(preview_path.resolve().relative_to(config.WORKSPACE_DIR))
            if preview_path and preview_path.exists()
            else None
        ),
        "created": office.now_iso(),
        **({"extra": extra} if extra else {}),
    }
    with _lock:
        items = _read_index()
        items.insert(0, record)
        # 最多保留 200 条
        _write_index(items[:200])
    return record


def list_artifacts() -> list[dict[str, Any]]:
    return _read_index()


def get_artifact(artifact_id: str) -> dict[str, Any] | None:
    for item in _read_index():
        if item["id"] == artifact_id:
            return item
    return None


def delete_artifact(artifact_id: str) -> bool:
    with _lock:
        items = _read_index()
        rest = [i for i in items if i["id"] != artifact_id]
        if len(rest) == len(items):
            return False
        removed = next(i for i in items if i["id"] == artifact_id)
        _write_index(rest)
    for key in ("path", "preview"):
        rel = removed.get(key)
        if rel:
            p = (config.WORKSPACE_DIR / rel).resolve()
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass
    return True


def save_upload(filename: str, data: bytes) -> dict[str, Any]:
    safe_name = Path(filename).name
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.UPLOAD_DIR / f"{office.new_id()}-{safe_name}"
    dest.write_bytes(data)
    return {
        "id": office.new_id(),
        "name": safe_name,
        "path": str(dest.relative_to(config.WORKSPACE_DIR)),
        "size": len(data),
        "created": office.now_iso(),
    }


def extract_bytes_text(filename: str, data: bytes) -> str | None:
    """从纯文本/PDF 字节流中提取文本（Office 文档走 officecli）。"""
    ext = Path(filename).suffix.lower()
    if ext in (".txt", ".md", ".csv", ".json"):
        return data.decode("utf-8", errors="replace")[:50000]
    if ext == ".pdf":
        try:
            import io

            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            pages = []
            for page in reader.pages[:60]:
                pages.append((page.extract_text() or "").strip())
            return ("\n".join(pages))[:50000] or None
        except Exception:
            return None
    return None


def resolve_upload(rel_path: str) -> Path:
    return office.safe_workspace_path(rel_path)


def list_templates() -> list[dict[str, Any]]:
    """扫描 templates 目录，返回 docx/pptx/xlsx 模板及其说明。"""
    results = []
    if not config.TEMPLATE_DIR.exists():
        return results
    for f in sorted(config.TEMPLATE_DIR.iterdir()):
        if f.suffix.lower() not in (".docx", ".pptx", ".xlsx"):
            continue
        desc = ""
        md = f.with_suffix(".md")
        if md.exists():
            desc = md.read_text(encoding="utf-8").strip()
        kind = {
            ".docx": "word",
            ".pptx": "slides",
            ".xlsx": "sheets",
        }.get(f.suffix.lower(), "other")
        results.append(
            {
                "name": f.stem,
                "filename": f.name,
                "kind": kind,
                "path": str(f.relative_to(config.WORKSPACE_DIR.parent)),
                "size": f.stat().st_size,
                "description": desc,
            }
        )
    return results


def resolve_template(filename: str) -> Path:
    p = (config.TEMPLATE_DIR / Path(filename).name).resolve()
    root = config.TEMPLATE_DIR.resolve()
    if root not in p.parents or not p.exists():
        raise FileNotFoundError(f"模板不存在：{filename}")
    return p


def clear_workspace() -> int:
    """清空产物与预览（保留 index 与上传由调用方决定）。"""
    count = 0
    for d in (config.ARTIFACT_DIR, config.PREVIEW_DIR):
        if d.exists():
            for f in d.iterdir():
                if f.is_file():
                    f.unlink(missing_ok=True)
                    count += 1
    with _lock:
        _write_index([])
    return count
