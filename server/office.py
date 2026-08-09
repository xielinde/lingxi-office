"""OfficeCLI 封装：创建、批量编辑、渲染、校验、合并、文本提取。"""

import json
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config


class OfficeCliError(RuntimeError):
    """OfficeCLI 执行失败。"""


def _run(args: list[str], timeout: int = 180) -> subprocess.CompletedProcess:
    env = dict(__import__("os").environ)
    env["OFFICECLI_NO_AUTO_RESIDENT"] = "1"
    env["OFFICECLI_SKIP_UPDATE"] = "1"
    try:
        proc = subprocess.run(
            [str(config.OFFICE_BIN), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=str(config.WORKSPACE_DIR),
            env=env,
        )
    except FileNotFoundError as e:
        raise OfficeCliError(
            f"找不到 OfficeCLI：{config.OFFICE_BIN}，请检查 OFFICE_BIN 配置"
        ) from e
    except subprocess.TimeoutExpired as e:
        raise OfficeCliError(f"OfficeCLI 执行超时（>{timeout}s）：{' '.join(args[:4])}") from e

    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise OfficeCliError(f"OfficeCLI 失败：{detail[:600]}")
    return proc


def version() -> str:
    proc = _run(["--version"], timeout=30)
    return proc.stdout.strip()


def create(path: Path, force: bool = True) -> None:
    path = _abs(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    args = ["create", str(path)]
    if force:
        args.append("--force")
    _run(args, timeout=60)


def batch(path: Path, items: list[dict[str, Any]], best_effort: bool = False) -> dict[str, Any]:
    """一次打开/保存周期内执行多条命令。items 为 batch JSON。"""
    path = _abs(path)
    if not items:
        return {"success": True, "applied": 0}
    args = ["batch", str(path), "--commands", json.dumps(items, ensure_ascii=False)]
    if best_effort:
        args.append("--best-effort")
    args.append("--json")
    proc = _run(args, timeout=240)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise OfficeCliError(f"OfficeCLI batch 返回无法解析：{proc.stdout[:400]}")
    if not payload.get("success"):
        detail = payload.get("error") or payload.get("summary") or payload
        raise OfficeCliError(f"批量编辑失败：{json.dumps(detail, ensure_ascii=False)[:600]}")
    return payload


def render_html(path: Path, out: Path, page: int | None = None) -> Path:
    path = _abs(path)
    out = _abs(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["view", str(path), "html", "-o", str(out)]
    if page is not None:
        args += ["--page", str(page)]
    try:
        _run(args, timeout=180)
    except OfficeCliError as e:
        raise OfficeCliError(f"文档渲染失败：{e}") from e
    if not out.exists():
        raise OfficeCliError("OfficeCLI 未生成预览文件")
    return out


def extract_text(path: Path, max_lines: int = 3000) -> str:
    path = _abs(path)
    args = ["view", str(path), "text", "--max-lines", str(max_lines)]
    proc = _run(args, timeout=120)
    # 去掉首行 "File: ..." 之类的元信息行
    lines = proc.stdout.splitlines()
    if lines and lines[0].startswith("File:"):
        lines = lines[1:]
    return "\n".join(lines).strip()


def validate(path: Path) -> dict[str, Any]:
    path = _abs(path)
    proc = _run(["validate", str(path)], timeout=120)
    text = (proc.stdout or proc.stderr or "").strip()
    ok = "OK" in text.upper() or "VALID" in text.upper() or "0 issue" in text.lower()
    return {"ok": ok, "detail": text[:500]}


def merge(template: Path, out: Path, data: dict[str, Any]) -> None:
    template = _abs(template)
    out = _abs(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "merge",
            str(template),
            str(out),
            "--data",
            json.dumps(data, ensure_ascii=False),
        ],
        timeout=120,
    )


def dump(path: Path) -> dict[str, Any]:
    path = _abs(path)
    proc = _run(["dump", str(path)], timeout=180)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise OfficeCliError(f"dump 输出无法解析：{proc.stdout[:300]}")


def _abs(path: Path) -> Path:
    p = Path(path)
    if not p.is_absolute():
        p = config.WORKSPACE_DIR / p
    return p.resolve()


def safe_workspace_path(path: str) -> Path:
    """把用户提供的相对路径解析到工作区内，阻止目录穿越。"""
    root = config.WORKSPACE_DIR.resolve()
    p = (root / path).resolve()
    if root not in p.parents and p != root:
        raise OfficeCliError("非法文件路径")
    return p


def new_artifact_name(kind: str, ext: str, title: str | None = None) -> str:
    safe = "".join(ch for ch in (title or kind) if ch.isalnum() or ch in " -_()（）")[:40].strip()
    safe = safe or kind
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{safe}-{ts}.{ext}"


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
