"""AI 会议纪要生成器：转写文本 -> 结构化纪要 docx。"""

from pathlib import Path
from typing import Any

from .. import config, llm, office
from .base import append_references, finalize, load_prompt
from .docs import _styles_items


def generate(
    prompt: str = "",
    transcript: str = "",
    references: list | None = None,
    **_: Any,
) -> dict:
    prompt = append_references(prompt, references)
    text = (transcript or prompt or "").strip()
    if len(text) < 30:
        raise llm.LLMError("会议转写文本太短，请上传或粘贴完整的转写内容")
    system = load_prompt("system_meeting.md")
    user = f"以下是会议转写文本，请整理成会议纪要：\n\n{text[:30000]}"
    spec = llm.chat_json(system, user)
    title = (spec.get("title") or "会议纪要").strip()
    filename = office.new_artifact_name("meeting", "docx", title)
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
    # 元信息表
    meta_rows = [
        ("日期", spec.get("date") or "待确认"),
        ("参会人", "、".join(spec.get("attendees") or []) or "待确认"),
        ("会议目标", spec.get("objective") or "待确认"),
    ]
    items.append(
        {
            "command": "add",
            "parent": "/body",
            "type": "table",
            "props": {"rows": len(meta_rows), "cols": 2, "style": "light1", "width": "100%"},
        }
    )
    for r, (k, v) in enumerate(meta_rows, start=1):
        items.append(
            {
                "command": "set",
                "path": f"/body/tbl[1]/tr[{r}]/tc[1]",
                "props": {"text": k, "bold": "true", "fill": "DEEAF6"},
            }
        )
        items.append(
            {
                "command": "set",
                "path": f"/body/tbl[1]/tr[{r}]/tc[2]",
                "props": {"text": v},
            }
        )

    # 议程与决议
    items.append(
        {
            "command": "add",
            "parent": "/body",
            "type": "paragraph",
            "props": {"text": "一、议题与讨论", "style": "Heading1"},
        }
    )
    for i, agenda in enumerate(spec.get("agenda") or [], start=1):
        topic = agenda.get("topic") or f"议题 {i}"
        items.append(
            {
                "command": "add",
                "parent": "/body",
                "type": "paragraph",
                "props": {"text": f"{i}. {topic}", "style": "Heading2"},
            }
        )
        summary = (agenda.get("summary") or "").strip()
        if summary:
            items.append(
                {
                    "command": "add",
                    "parent": "/body",
                    "type": "paragraph",
                    "props": {"text": summary, "style": "Normal"},
                }
            )
        for d in agenda.get("decisions") or []:
            items.append(
                {
                    "command": "add",
                    "parent": "/body",
                    "type": "paragraph",
                    "props": {
                        "text": f"决议：{d}",
                        "style": "Normal",
                        "listStyle": "bullet",
                    },
                }
            )

    # 行动清单
    actions = spec.get("action_items") or []
    items.append(
        {
            "command": "add",
            "parent": "/body",
            "type": "paragraph",
            "props": {"text": "二、行动清单", "style": "Heading1"},
        }
    )
    if actions:
        items.append(
            {
                "command": "add",
                "parent": "/body",
                "type": "table",
                "props": {
                    "rows": len(actions) + 1,
                    "cols": 4,
                    "style": "medium2",
                    "width": "100%",
                },
            }
        )
        headers = ["任务", "负责人", "截止时间", "状态"]
        for c, h in enumerate(headers, start=1):
            items.append(
                {
                    "command": "set",
                    "path": f"/body/tbl[2]/tr[1]/tc[{c}]",
                    "props": {
                        "text": h,
                        "bold": "true",
                        "fill": "1F4E79",
                        "color": "FFFFFF",
                        "align": "center",
                    },
                }
            )
        for r, a in enumerate(actions, start=2):
            vals = [
                a.get("task", ""),
                a.get("owner", ""),
                a.get("deadline", ""),
                "待开始",
            ]
            for c, v in enumerate(vals, start=1):
                items.append(
                    {
                        "command": "set",
                        "path": f"/body/tbl[2]/tr[{r}]/tc[{c}]",
                        "props": {"text": str(v)},
                    }
                )
    else:
        items.append(
            {
                "command": "add",
                "parent": "/body",
                "type": "paragraph",
                "props": {"text": "本次会议未产生明确行动项。", "style": "Normal"},
            }
        )

    items.append(
        {
            "command": "add",
            "parent": "/body",
            "type": "paragraph",
            "props": {"text": "三、下次会议", "style": "Heading1"},
        }
    )
    items.append(
        {
            "command": "add",
            "parent": "/body",
            "type": "paragraph",
            "props": {
                "text": spec.get("next_meeting") or "待定",
                "style": "Normal",
            },
        }
    )

    office.batch(path, items)
    try:
        office.validate(path)
    except office.OfficeCliError:
        pass
    return finalize(
        "meeting",
        path,
        title,
        extra={"actions": len(actions)},
    )
