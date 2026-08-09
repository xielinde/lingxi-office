"""OpenAI 兼容 LLM 客户端：JSON 模式 + 流式聊天。"""

import json
import re
import time
from typing import Any, AsyncIterator

import httpx

from . import config


class LLMError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {config.LLM_API_KEY}",
        "Content-Type": "application/json",
    }


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _extract_json(text: str) -> dict[str, Any]:
    text = _strip_fences(text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    # 兜底：抓取第一个 { ... } 块
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    snippet = text[:200].replace("\n", " ") if text.strip() else "（内容为空）"
    raise LLMError(f"LLM 未返回合法 JSON：{snippet}")


def _post(payload: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
    if not config.LLM_API_KEY:
        raise LLMError("未配置 OFFICE_LLM_API_KEY，请在 office-suite/.env 中设置")
    url = config.LLM_BASE_URL.rstrip("/") + "/chat/completions"
    timeout = timeout or config.LLM_TIMEOUT
    last_err: Exception | None = None
    for attempt in range(2):
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, json=payload, headers=_headers())
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (400, 404) and payload.get("response_format"):
                # 部分服务不支持 response_format，去掉重试一次
                payload.pop("response_format", None)
                continue
            raise LLMError(
                f"LLM 接口返回 {resp.status_code}: {resp.text[:300]}"
            )
        except httpx.HTTPError as e:
            last_err = e
            if attempt == 0:
                continue
    raise LLMError(f"LLM 请求失败：{last_err}")


def chat_json(
    system: str,
    user: str,
    temperature: float = 0.2,
    max_tokens: int = 6000,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    messages: list[dict[str, str]] = [{"role": "system", "content": system}]
    if history:
        messages.extend(history[-12:])
    messages.append({"role": "user", "content": user})
    payload: dict[str, Any] = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
        "response_format": {"type": "json_object"},
    }
    data: dict[str, Any] = {}
    last_err: LLMError | None = None
    for attempt in range(3):
        try:
            data = _post(payload)
            content = data["choices"][0]["message"]["content"]
            if not content or not content.strip():
                raise LLMError("LLM 返回内容为空")
            return _extract_json(content)
        except (KeyError, IndexError, TypeError) as e:
            last_err = LLMError(f"LLM 返回结构异常：{str(data)[:300]}")
        except LLMError as e:
            last_err = e
        if attempt < 2:
            time.sleep(1.0)
    raise last_err or LLMError("LLM 未返回合法 JSON")


async def stream_chat(
    messages: list[dict[str, str]],
    temperature: float = 0.7,
    max_tokens: int = 2000,
) -> AsyncIterator[str]:
    """流式返回增量文本（data: ... 行已剥离）。"""
    if not config.LLM_API_KEY:
        raise LLMError("未配置 OFFICE_LLM_API_KEY")
    url = config.LLM_BASE_URL.rstrip("/") + "/chat/completions"
    payload = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(config.LLM_TIMEOUT, connect=30)) as client:
        async with client.stream("POST", url, json=payload, headers=_headers()) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", errors="replace")
                raise LLMError(f"LLM 接口返回 {resp.status_code}: {body[:300]}")
            async for line in resp.aiter_lines():
                if not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    obj = json.loads(chunk)
                    delta = obj["choices"][0]["delta"].get("content") or ""
                    if delta:
                        yield delta
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
