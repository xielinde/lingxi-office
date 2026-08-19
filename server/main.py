"""灵犀办公 · FastAPI 主服务。"""

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from pydantic import BaseModel, Field

from . import config, files, llm, office, transcribe
from .generators import run_tool
from .generators.base import load_prompt

app = FastAPI(title="灵犀办公", version="1.0.0")


@app.middleware("http")
async def no_cache_web(request, call_next):
    """前端静态资源禁用缓存，避免改版后用户看到旧界面。"""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


class GenerateRequest(BaseModel):
    prompt: str = Field(default="", description="用户任务描述")
    style: str = Field(default="深空蓝", description="PPT 风格")
    page_count: int | None = Field(default=None, ge=3, le=30)
    transcript: str = Field(default="", description="会议转写文本")
    template: str = Field(default="", description="模板文件名")
    data: dict | str | None = Field(default=None, description="模板合并数据")
    references: list[dict[str, str | None]] = Field(
        default_factory=list,
        description="参考文件列表：[{name, text}]",
    )


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


class UploadResponse(BaseModel):
    id: str
    name: str
    path: str
    size: int
    text: str | None = None
    created: str


def _artifact_file(record: dict[str, Any], key: str = "path") -> Path:
    rel = record.get(key)
    if not rel:
        raise HTTPException(404, "文件不存在")
    p = office.safe_workspace_path(rel)
    if not p.exists():
        raise HTTPException(404, "文件已被删除")
    return p


@app.get("/api/health")
def health():
    try:
        ver = office.version()
    except Exception as e:
        ver = f"异常：{e}"
    capswriter = transcribe.status()
    return {
        "ok": True,
        "officecli": ver,
        "capswriter": capswriter,
        "llm": {
            "configured": bool(config.LLM_API_KEY),
            "model": config.LLM_MODEL,
            "base": config.LLM_BASE_URL,
        },
    }


@app.get("/api/config")
def api_config():
    capswriter = transcribe.status()
    return {
        "model": config.LLM_MODEL,
        "base": config.LLM_BASE_URL,
        "capswriter": capswriter,
        "max_upload_mb": config.MAX_UPLOAD_MB,
        "styles": ["深空蓝", "商务白", "墨绿金", "高级灰", "活力橙", "学术蓝"],
        "tools": ["slides", "doc", "sheet", "meeting", "merge"],
    }


@app.post("/api/generate/{tool}")
async def api_generate(tool: str, body: GenerateRequest):
    params = body.model_dump(exclude_none=True)
    try:
        artifact = await asyncio.to_thread(run_tool, tool, params)
    except (ValueError, llm.LLMError, office.OfficeCliError) as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # 统一兜底，避免把内部堆栈透传
        raise HTTPException(500, f"生成失败：{e}") from e
    return artifact


@app.post("/api/chat")
async def api_chat(body: ChatRequest):
    async def events():
        try:
            history = [
                {"role": m.role, "content": m.content}
                for m in body.messages
                if m.role in ("user", "assistant")
            ]
            if not history or history[-1]["role"] != "user":
                yield _sse("error", {"message": "请先输入内容"})
                yield _sse("done", {})
                return
            last = history[-1]["content"]
            yield _sse("start", {"model": config.LLM_MODEL})
            system = load_prompt("system_assistant.md")
            decision = await asyncio.to_thread(
                llm.chat_json, system, last, 0.2, 3000, history[:-1]
            )
            reply = str(decision.get("reply") or "").strip()
            action = decision.get("action") or {}
            artifact = None
            tool = action.get("tool")
            if tool:
                yield _sse("progress", {"message": f"正在使用「{tool}」生成文档…"})
                params = action.get("params") or {}
                artifact = await asyncio.to_thread(run_tool, tool, params)
                if not reply:
                    reply = "文档已生成，右侧可直接预览和下载。"
            yield _sse("message", {"content": reply, "artifact": artifact})
        except (ValueError, llm.LLMError, office.OfficeCliError) as e:
            yield _sse("error", {"message": str(e)})
        except Exception as e:
            yield _sse("error", {"message": f"处理失败：{e}"})
        finally:
            yield _sse("done", {})

    return StreamingResponse(events(), media_type="text/event-stream")


@app.post("/api/upload")
async def api_upload(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"文件超过 {config.MAX_UPLOAD_MB}MB 上限")
    ext = Path(file.filename or "").suffix.lower()
    allow = {
        ".txt", ".md", ".csv", ".docx", ".pptx", ".xlsx", ".json", ".pdf",
        ".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".amr", ".wma",
        ".mp4", ".mov", ".mkv", ".avi", ".png", ".jpg", ".jpeg", ".gif",
        ".webp", ".bmp",
    }
    if ext not in allow:
        raise HTTPException(415, f"不支持的文件类型：{ext or '无扩展名'}")
    rec = files.save_upload(file.filename or "upload", data)
    text = None
    if ext in (".txt", ".md", ".csv", ".json", ".pdf"):
        text = files.extract_bytes_text(file.filename or "upload", data)
    elif ext in (".docx", ".pptx", ".xlsx"):
        try:
            text = office.extract_text(files.resolve_upload(rec["path"]), 2000)
        except Exception:
            text = None
    return {**rec, "text": text}


@app.get("/api/files")
def api_files():
    return files.list_artifacts()


@app.get("/api/files/{artifact_id}/download")
def api_download(artifact_id: str):
    rec = files.get_artifact(artifact_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    p = _artifact_file(rec)
    return FileResponse(
        p,
        filename=rec.get("filename") or p.name,
        media_type="application/octet-stream",
    )


@app.get("/api/files/{artifact_id}/preview")
def api_preview(artifact_id: str):
    rec = files.get_artifact(artifact_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    p = _artifact_file(rec)
    if not rec.get("preview"):
        try:
            preview_path = config.PREVIEW_DIR / f"{p.stem}.html"
            office.render_html(p, preview_path)
            rec["preview"] = str(preview_path.relative_to(config.WORKSPACE_DIR))
        except office.OfficeCliError as e:
            raise HTTPException(422, f"无法生成预览：{e}") from e
    return FileResponse(_artifact_file(rec, "preview"), media_type="text/html; charset=utf-8")


@app.delete("/api/files/{artifact_id}")
def api_delete(artifact_id: str):
    if not files.delete_artifact(artifact_id):
        raise HTTPException(404, "记录不存在")
    return {"ok": True}


@app.get("/api/templates")
def api_templates():
    return files.list_templates()


@app.get("/api/templates/{filename}/download")
def api_template_download(filename: str):
    try:
        p = files.resolve_template(filename)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    return FileResponse(p, filename=p.name, media_type="application/octet-stream")


@app.get("/api/templates/{filename}/preview")
def api_template_preview(filename: str):
    try:
        p = files.resolve_template(filename)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    preview_path = config.PREVIEW_DIR / f"template-{p.stem}.html"
    try:
        if not preview_path.exists():
            office.render_html(p, preview_path)
    except office.OfficeCliError as e:
        raise HTTPException(422, f"无法生成模板预览：{e}") from e
    return FileResponse(preview_path, media_type="text/html; charset=utf-8")


@app.post("/api/merge")
async def api_merge(body: GenerateRequest):
    return await api_generate("merge", body)


@app.post("/api/extract")
async def api_extract(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "文件过大")
    ext = Path(file.filename or "").suffix.lower()
    rec = files.save_upload(file.filename or "upload", data)
    if ext in (".txt", ".md", ".csv", ".json", ".pdf"):
        return {**rec, "text": files.extract_bytes_text(file.filename or "upload", data)}
    if ext in (".docx", ".pptx", ".xlsx"):
        try:
            text = office.extract_text(files.resolve_upload(rec["path"]), 5000)
        except office.OfficeCliError as e:
            raise HTTPException(422, str(e)) from e
        return {**rec, "text": text}
    raise HTTPException(415, "仅支持文本或 Office 文档提取内容")


@app.post("/api/transcribe")
async def api_transcribe(file: UploadFile = File(...)):
    """上传音/视频文件，用 CapsWriter 离线转写为文本。"""
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"文件超过 {config.MAX_UPLOAD_MB}MB 上限")
    ext = Path(file.filename or "").suffix.lower()
    audio_ext = {
        ".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".amr", ".wma",
        ".mp4", ".mov", ".mkv", ".avi",
    }
    if ext not in audio_ext:
        raise HTTPException(415, "请上传音/视频文件（mp3/wav/m4a/flac/ogg/mp4 等）")
    rec = files.save_upload(file.filename or "audio", data)
    audio_path = files.resolve_upload(rec["path"])
    try:
        text = await asyncio.to_thread(transcribe.transcribe, audio_path)
    except transcribe.TranscriptionError as e:
        raise HTTPException(422, str(e)) from e
    return {**rec, "text": text, "engine": "capswriter"}


@app.post("/api/clear")
def api_clear():
    return {"removed": files.clear_workspace()}


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# 前端静态资源（放在最后，避免吞掉 /api）
app.mount("/", StaticFiles(directory=str(config.WEB_DIR), html=True), name="web")
