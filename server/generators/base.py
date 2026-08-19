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


def append_references(prompt: str, references: list | None) -> str:
    """把参考文件文本并入 prompt（每个最多 15000 字，总共最多 50000 字）。"""
    if not references:
        return prompt
    parts = [
        prompt,
        "\n\n# 参考文件（重要）\n"
        "以下内容来自用户上传的参考文件，是权威事实来源。"
        "生成时必须直接采用其中的名称、数字、日期等信息，禁止写成“待补充”或占位符；"
        "与用户需求冲突时以用户需求为准。",
    ]
    total = 0
    for ref in references[:5]:
        name = (ref.get("name") if isinstance(ref, dict) else None) or "附件"
        text = (ref.get("text") if isinstance(ref, dict) else None) or ""
        text = str(text).strip()
        if not text:
            parts.append(f"\n\n【参考文件：{name}】（该文件未提取到文本，仅作参考）")
            continue
        excerpt = text[:15000]
        parts.append(f"\n\n【参考文件：{name}】\n{excerpt}")
        total += len(excerpt)
        if total >= 50000:
            parts.append("\n\n（参考内容过长，已截断）")
            break
    return "".join(parts)


def finalize(kind: str, path: Path, title: str, extra: dict | None = None):
    path = path.resolve()
    preview_path = None
    try:
        preview_path = config.PREVIEW_DIR / f"{path.stem}.html"
        office.render_html(path, preview_path)
    except Exception:
        preview_path = None
    return files.save_artifact(kind, path, title, preview_path, extra=extra)
