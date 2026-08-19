"""AI 表格生成器：LLM 出数据，OfficeCLI 批量建 xlsx（含公式与图表）。"""

from pathlib import Path
from typing import Any

from .. import config, llm, office
from .base import append_references, finalize, load_prompt


def _cell(col: int, row: int) -> str:
    letters = ""
    n = col
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row}"


def generate(prompt: str, references: list | None = None, **_: Any) -> dict:
    system = load_prompt("system_sheets.md")
    prompt = append_references(prompt, references)
    spec = llm.chat_json(system, prompt)
    title = (spec.get("title") or "数据表").strip()
    filename = office.new_artifact_name("sheet", "xlsx", title)
    path = config.ARTIFACT_DIR / filename
    office.create(path)

    sheets = spec.get("sheets") or []
    if not sheets:
        raise llm.LLMError("LLM 没有返回任何表格数据")

    items: list[dict[str, Any]] = []
    active_sheet = "Sheet1"
    for si, sheet in enumerate(sheets):
        name = (sheet.get("name") or f"Sheet{si + 1}").strip()
        columns = sheet.get("columns") or []
        rows = sheet.get("rows") or []
        if not columns:
            continue
        if si == 0:
            items.append(
                {
                    "command": "set",
                    "path": "/Sheet1",
                    "props": {"name": name},
                }
            )
            active_sheet = name
        else:
            items.append(
                {
                    "command": "add",
                    "parent": "/",
                    "type": "sheet",
                    "props": {"name": name},
                }
            )
            active_sheet = name

        for c, col in enumerate(columns, start=1):
            items.append(
                {
                    "command": "set",
                    "path": f"/{active_sheet}/{_cell(c, 1)}",
                    "props": {
                        "text": str(col).strip(),
                        "bold": "true",
                        "fill": "1F4E79",
                        "color": "FFFFFF",
                        "alignment.horizontal": "center",
                    },
                }
            )

        for r, row in enumerate(rows, start=2):
            for c, val in enumerate(row, start=1):
                if c > len(columns):
                    break
                text = str(val).strip()
                props: dict[str, Any] = {"text": text}
                if r % 2 == 0:
                    props["fill"] = "F2F7FB"
                items.append(
                    {
                        "command": "set",
                        "path": f"/{active_sheet}/{_cell(c, r)}",
                        "props": props,
                    }
                )

        totals = sheet.get("totals") or {}
        total_cols = totals.get("columns") or []
        if total_cols:
            total_row = len(rows) + 2
            items.append(
                {
                    "command": "set",
                    "path": f"/{active_sheet}/A{total_row}",
                    "props": {
                        "text": totals.get("label", "合计"),
                        "bold": "true",
                        "fill": "DEEAF6",
                    },
                }
            )
            for tc in total_cols:
                if tc in columns:
                    col_idx = columns.index(tc) + 1
                    letter = _cell(col_idx, 1)[:-1] if col_idx else "A"
                    if not letter:
                        letter = "A"
                    start = _cell(col_idx, 2)
                    end = _cell(col_idx, len(rows) + 1)
                    items.append(
                        {
                            "command": "set",
                            "path": f"/{active_sheet}/{_cell(col_idx, total_row)}",
                            "props": {
                                "formula": f"SUM({start}:{end})",
                                "bold": "true",
                                "fill": "DEEAF6",
                                "numberformat": "#,##0",
                            },
                        }
                    )

        chart = sheet.get("chart")
        if chart and rows:
            chart_type = str(chart.get("type") or "column").lower()
            if chart_type == "bar":
                chart_type = "bar"
            elif chart_type == "pie":
                chart_type = "pie"
            else:
                chart_type = "column"
            last_col = _cell(len(columns), 1)[:-1] if len(columns) > 1 else "A"
            if not last_col:
                last_col = "A"
            data_range = f"{active_sheet}!A1:{last_col}{len(rows) + 1}"
            chart_props: dict[str, Any] = {
                "chartType": chart_type,
                "dataRange": data_range,
                "title": chart.get("title") or title,
                "legend": "bottom",
                "height": "9cm",
                "width": "16cm",
                "x": "0.5cm",
                "y": f"{min(len(rows) + 4, 20)}cm",
                "roundedCorners": "true",
            }
            if chart.get("x_label"):
                chart_props["xaxis.title"] = chart["x_label"]
            if chart.get("y_label"):
                chart_props["yaxis.title"] = chart["y_label"]
            items.append(
                {
                    "command": "add",
                    "parent": f"/{active_sheet}",
                    "type": "chart",
                    "props": chart_props,
                }
            )

    office.batch(path, items)
    try:
        office.validate(path)
    except office.OfficeCliError:
        pass
    return finalize(
        "sheet",
        path,
        title,
        extra={"sheets": len(sheets)},
    )
