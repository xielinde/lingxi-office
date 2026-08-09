"""模板合并生成器：{{key}} 占位符 + JSON 数据 -> 新文档。"""

from pathlib import Path
from typing import Any

from .. import config, office
from .base import finalize


def generate(template: str = "", data: dict | str = "", **_: Any) -> dict:
    if not template:
        raise ValueError("请选择模板")
    if isinstance(data, str):
        import json

        try:
            data = json.loads(data)
        except json.JSONDecodeError as e:
            raise ValueError("模板数据必须是合法 JSON") from e
    if not isinstance(data, dict):
        raise ValueError("模板数据必须是 JSON 对象")

    template_path = (config.TEMPLATE_DIR / Path(template).name).resolve()
    if not template_path.exists():
        raise ValueError(f"模板不存在：{template}")

    stem = template_path.stem
    filename = office.new_artifact_name("merged", template_path.suffix.lstrip("."), stem)
    out = config.ARTIFACT_DIR / filename
    office.merge(template_path, out, data)
    return finalize("merge", out, f"{stem}（已合并）", extra={"template": template})

