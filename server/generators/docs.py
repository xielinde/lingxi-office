"""AI Word 文档生成器：LLM 出结构，OfficeCLI 批量建 docx（自带样式体系）。"""

from pathlib import Path
from typing import Any

from .. import config, llm, office
from .base import append_references, finalize, load_prompt


def _styles_items() -> list[dict[str, Any]]:
    return [
        {
            "command": "add",
            "parent": "/styles",
            "type": "style",
            "props": {
                "id": "Title",
                "name": "Title",
                "type": "paragraph",
                "basedOn": "Normal",
                "size": "28pt",
                "bold": "true",
                "color": "1F3864",
                "align": "center",
                "spaceAfter": "12pt",
                "font.ea": "Microsoft YaHei",
            },
        },
        {
            "command": "add",
            "parent": "/styles",
            "type": "style",
            "props": {
                "id": "Subtitle",
                "name": "Subtitle",
                "type": "paragraph",
                "basedOn": "Normal",
                "size": "14pt",
                "color": "595959",
                "align": "center",
                "spaceAfter": "24pt",
                "font.ea": "Microsoft YaHei",
            },
        },
        {
            "command": "add",
            "parent": "/styles",
            "type": "style",
            "props": {
                "id": "Heading1",
                "name": "Heading 1",
                "type": "paragraph",
                "basedOn": "Normal",
                "size": "20pt",
                "bold": "true",
                "color": "2E74B5",
                "spaceBefore": "18pt",
                "spaceAfter": "10pt",
                "font.ea": "Microsoft YaHei",
            },
        },
        {
            "command": "add",
            "parent": "/styles",
            "type": "style",
            "props": {
                "id": "Heading2",
                "name": "Heading 2",
                "type": "paragraph",
                "basedOn": "Normal",
                "size": "16pt",
                "bold": "true",
                "color": "2E74B5",
                "spaceBefore": "12pt",
                "spaceAfter": "8pt",
                "font.ea": "Microsoft YaHei",
            },
        },
        {
            "command": "set",
            "path": "/",
            "props": {
                "docDefaults.font": "Microsoft YaHei",
                "docDefaults.fontSize": "11pt",
                "docDefaults.lineSpacing": "1.5x",
            },
        },
    ]


def _cell_address(col: int, row: int) -> str:
    letters = ""
    n = col
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{letters}{row}"


def generate(prompt: str, references: list | None = None, **_: Any) -> dict:
    system = load_prompt("system_docs.md")
    prompt = append_references(prompt, references)
    spec = llm.chat_json(system, prompt)
    title = (spec.get("title") or "文档").strip()
    filename = office.new_artifact_name("doc", "docx", title)
    path = config.ARTIFACT_DIR / filename
    office.create(path)

    items = _styles_items()
    items.append(
        {
            "command": "add",
            "parent": "/body",
            "type": "paragraph",
            "props": {"text": title, "style": "Title"},
        }
    )
    subtitle = (spec.get("subtitle") or "").strip()
    if subtitle:
        items.append(
            {
                "command": "add",
                "parent": "/body",
                "type": "paragraph",
                "props": {"text": subtitle, "style": "Subtitle"},
            }
        )

    table_no = 0
    for section in spec.get("sections") or []:
        heading = (section.get("heading") or "").strip()
        if heading:
            level = section.get("level", 1)
            items.append(
                {
                    "command": "add",
                    "parent": "/body",
                    "type": "paragraph",
                    "props": {
                        "text": heading,
                        "style": "Heading1" if level == 1 else "Heading2",
                    },
                }
            )
        for para in section.get("paragraphs") or []:
            if str(para).strip():
                items.append(
                    {
                        "command": "add",
                        "parent": "/body",
                        "type": "paragraph",
                        "props": {"text": str(para).strip(), "style": "Normal"},
                    }
                )
        for bullet in section.get("bullets") or []:
            if str(bullet).strip():
                items.append(
                    {
                        "command": "add",
                        "parent": "/body",
                        "type": "paragraph",
                        "props": {
                            "text": str(bullet).strip(),
                            "style": "Normal",
                            "listStyle": "bullet",
                        },
                    }
                )
        table = section.get("table")
        if table and table.get("headers") and table.get("rows"):
            table_no += 1
            headers = table["headers"]
            rows = table["rows"]
            items.append(
                {
                    "command": "add",
                    "parent": "/body",
                    "type": "table",
                    "props": {
                        "rows": len(rows) + 1,
                        "cols": len(headers),
                        "style": "light1",
                        "width": "100%",
                    },
                }
            )
            tbl = f"/body/tbl[{table_no}]"
            for c, h in enumerate(headers, start=1):
                items.append(
                    {
                        "command": "set",
                        "path": f"{tbl}/tr[1]/tc[{c}]",
                        "props": {
                            "text": str(h).strip(),
                            "bold": "true",
                            "fill": "DEEAF6",
                            "align": "center",
                        },
                    }
                )
            for r, row in enumerate(rows, start=2):
                for c, val in enumerate(row, start=1):
                    if c <= len(headers):
                        items.append(
                            {
                                "command": "set",
                                "path": f"{tbl}/tr[{r}]/tc[{c}]",
                                "props": {"text": str(val).strip()},
                            }
                        )

    office.batch(path, items)
    try:
        office.validate(path)
    except office.OfficeCliError:
        pass
    meta = spec.get("meta") or {}
    return finalize(
        "doc",
        path,
        title,
        extra={
            "author": meta.get("author"),
            "date": meta.get("date"),
            "sections": len(spec.get("sections") or []),
        },
    )
