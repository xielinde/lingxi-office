"""AI 演示文稿生成器：LLM 出大纲，OfficeCLI 批量建 PPT。"""

from pathlib import Path
from typing import Any

from .. import config, llm, office
from .base import append_references, finalize, load_prompt

THEMES: dict[str, dict[str, str]] = {
    "深空蓝": {
        "bg": "0F172A",
        "panel": "1E293B",
        "accent": "38BDF8",
        "text": "F1F5F9",
        "muted": "94A3B8",
        "title": "FFFFFF",
    },
    "商务白": {
        "bg": "FFFFFF",
        "panel": "F1F5F9",
        "accent": "2563EB",
        "text": "1E293B",
        "muted": "64748B",
        "title": "0F172A",
    },
    "墨绿金": {
        "bg": "0C1F1A",
        "panel": "132B23",
        "accent": "C9A227",
        "text": "F5F5DC",
        "muted": "A8B5A0",
        "title": "F5F5DC",
    },
    "高级灰": {
        "bg": "111827",
        "panel": "1F2937",
        "accent": "F59E0B",
        "text": "E5E7EB",
        "muted": "9CA3AF",
        "title": "FFFFFF",
    },
    "活力橙": {
        "bg": "FFF7ED",
        "panel": "FFEDD5",
        "accent": "EA580C",
        "text": "431407",
        "muted": "9A3412",
        "title": "431407",
    },
    "学术蓝": {
        "bg": "F8FAFC",
        "panel": "E2E8F0",
        "accent": "0F766E",
        "text": "0F172A",
        "muted": "475569",
        "title": "0F172A",
    },
}


def _shape(
    text: str,
    x: str,
    y: str,
    w: str,
    h: str,
    size: int,
    color: str,
    theme: dict[str, str],
    *,
    align: str = "left",
    bold: bool = False,
) -> dict[str, Any]:
    props = {
        "text": text,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "size": f"{size}pt",
        "color": color,
        "font.ea": "Microsoft YaHei",
        "font.latin": "Segoe UI",
        "align": align,
        "autoFit": "none",
    }
    if bold:
        props["bold"] = "true"
    return props


def _bullet_text(bullets: list[str], theme: dict[str, str]) -> str:
    if not bullets:
        return ""
    return "\n".join(f"•  {b}" for b in bullets)


def _slide_items(
    idx: int,
    slide: dict[str, Any],
    theme: dict[str, str],
    items: list[dict[str, Any]],
) -> None:
    kind = slide.get("kind") or "content"
    title = (slide.get("title") or "").strip()
    subtitle = (slide.get("subtitle") or "").strip()
    bullets = slide.get("bullets") or []
    slide_path = f"/slide[{idx}]"

    props: dict[str, Any] = {"title": title, "background": theme["bg"]}
    items.append(
        {
            "command": "add",
            "parent": "/",
            "type": "slide",
            "props": props,
        }
    )

    if kind == "cover":
        if subtitle:
            items.append(
                {
                    "command": "add",
                    "parent": slide_path,
                    "type": "shape",
                    "props": _shape(
                        subtitle,
                        "2cm",
                        "9cm",
                        "29.8cm",
                        "2.4cm",
                        18,
                        theme["muted"],
                        theme,
                        align="center",
                    ),
                }
            )
        items.append(
            {
                "command": "add",
                "parent": slide_path,
                "type": "shape",
                "props": {
                    "x": "15.9cm",
                    "y": "8.2cm",
                    "width": "2cm",
                    "height": "0.14cm",
                    "fill": theme["accent"],
                    "text": "",
                },
            }
        )
        return

    if kind == "quote":
        quote = (slide.get("quote") or "").strip()
        attribution = (slide.get("attribution") or "").strip()
        text = f"“{quote}”" if quote else title
        if attribution:
            text += f"\n—— {attribution}"
        items.append(
            {
                "command": "add",
                "parent": slide_path,
                "type": "shape",
                "props": _shape(
                    text,
                    "2cm",
                    "6cm",
                    "29.8cm",
                    "8cm",
                    26,
                    theme["title"],
                    theme,
                    align="center",
                    bold=True,
                ),
            }
        )
        return

    if kind == "two_column":
        left = slide.get("left") or {}
        right = slide.get("right") or {}
        lt = (left.get("title") or "").strip()
        lb = _bullet_text(left.get("bullets") or [], theme)
        rt = (right.get("title") or "").strip()
        rb = _bullet_text(right.get("bullets") or [], theme)
        if lt or lb:
            items.append(
                {
                    "command": "add",
                    "parent": slide_path,
                    "type": "shape",
                    "props": _shape(
                        (lt + ("\n" if lt and lb else "") + lb) or "（待补充）",
                        "1.2cm",
                        "3.8cm",
                        "15cm",
                        "13cm",
                        16,
                        theme["text"],
                        theme,
                    ),
                }
            )
        if rt or rb:
            items.append(
                {
                    "command": "add",
                    "parent": slide_path,
                    "type": "shape",
                    "props": _shape(
                        (rt + ("\n" if rt and rb else "") + rb) or "（待补充）",
                        "17.5cm",
                        "3.8cm",
                        "15cm",
                        "13cm",
                        16,
                        theme["text"],
                        theme,
                    ),
                }
            )
        return

    # section / content / end：正文要点
    body = _bullet_text(bullets, theme)
    if subtitle:
        body = subtitle + ("\n\n" + body if body else "")
    if kind == "end":
        body = subtitle or "期待与您进一步交流"
    if body:
        items.append(
            {
                "command": "add",
                "parent": slide_path,
                "type": "shape",
                "props": _shape(
                    body,
                    "1.2cm",
                    "4cm",
                    "31.4cm",
                    "13cm",
                    18,
                    theme["text"],
                    theme,
                ),
            }
        )


def generate(
    prompt: str,
    style: str = "深空蓝",
    page_count: int | None = None,
    references: list | None = None,
    **_: Any,
) -> dict:
    if style not in THEMES:
        style = "深空蓝"
    theme = THEMES[style]
    system = load_prompt("system_slides.md")
    prompt = append_references(prompt, references)
    user = f"风格：{style}（背景 {theme['bg']}，强调色 {theme['accent']}）\n"
    if page_count:
        user += f"页数要求：{page_count} 页左右\n"
    user += f"用户需求：\n{prompt}"
    spec = llm.chat_json(system, user)

    slides = spec.get("slides") or []
    if not slides:
        raise llm.LLMError("LLM 没有返回任何幻灯片内容")
    title = (spec.get("title") or "演示文稿").strip()
    filename = office.new_artifact_name("slides", "pptx", title)
    path = config.ARTIFACT_DIR / filename
    office.create(path)

    items: list[dict[str, Any]] = [
        {
            "command": "set",
            "path": "/",
            "props": {"defaultFont": "Microsoft YaHei"},
        }
    ]
    for i, slide in enumerate(slides, start=1):
        _slide_items(i, slide, theme, items)
    office.batch(path, items)

    notes_items = []
    for i, slide in enumerate(slides, start=1):
        note = (slide.get("notes") or "").strip()
        if note:
            notes_items.append(
                {
                    "command": "add",
                    "parent": f"/slide[{i}]",
                    "type": "notes",
                    "props": {"text": note},
                }
            )
    if notes_items:
        try:
            office.batch(path, notes_items, best_effort=True)
        except office.OfficeCliError:
            pass

    try:
        office.validate(path)
    except office.OfficeCliError:
        pass
    return finalize(
        "slides",
        path,
        title,
        extra={"style": style, "slides": len(slides)},
    )
