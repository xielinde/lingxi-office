from datetime import datetime
from pathlib import Path

from .. import config, files, office


def load_prompt(name: str) -> str:
    path = config.PROMPT_DIR / name
    text = path.read_text(encoding="utf-8")
    today = datetime.now().strftime("%Y-%m-%d")
    return (
        text
        + "\n\n# 环境信息\n"
        + f"- 当前日期：{today}。除非用户明确指定，否则生成内容中的日期/年份一律以今天为准，禁止编造其他年份。\n"
    )


def finalize(kind: str, path: Path, title: str, extra: dict | None = None):
    path = path.resolve()
    preview_path = None
    try:
        preview_path = config.PREVIEW_DIR / f"{path.stem}.html"
        office.render_html(path, preview_path)
    except Exception:
        preview_path = None
    return files.save_artifact(kind, path, title, preview_path, extra=extra)
