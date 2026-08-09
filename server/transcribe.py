"""CapsWriter 离线转写封装：音频 -> 文本（/api/transcribe 用）。"""

import os
import socket
import subprocess
import time
from pathlib import Path

from . import config


class TranscriptionError(RuntimeError):
    pass


_server_proc: subprocess.Popen | None = None


def _port_open(host: str = "127.0.0.1", port: int | None = None) -> bool:
    port = port or config.CAPSWRITER_PORT
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex((host, port)) == 0


def _hidden_startup() -> subprocess.STARTUPINFO:
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 0
    return info


def status() -> dict:
    d = config.CAPSWRITER_DIR
    server_exe = d / "start_server.exe"
    client_exe = d / "start_client.exe"
    models = d / "models" / "paraformer-offline-zh"
    return {
        "available": server_exe.exists() and client_exe.exists() and models.is_dir(),
        "dir": str(d),
        "models": models.is_dir(),
        "server_running": _port_open(),
    }


def ensure_server() -> None:
    """确保 CapsWriter 服务端在跑（首次启动加载模型，可能需 1~3 分钟）。"""
    global _server_proc

    if _port_open():
        return

    d = config.CAPSWRITER_DIR
    server_exe = d / "start_server.exe"
    if not server_exe.exists():
        raise TranscriptionError(
            f"未找到 CapsWriter 服务端：{server_exe}。请安装 CapsWriter-Offline，"
            "或在 .env 中配置 OFFICE_CAPSWRITER_DIR"
        )

    _server_proc = subprocess.Popen(
        [str(server_exe)],
        cwd=str(d),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        startupinfo=_hidden_startup(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    deadline = time.time() + config.CAPSWRITER_START_TIMEOUT
    while time.time() < deadline:
        if _port_open():
            return
        if _server_proc.poll() is not None:
            raise TranscriptionError(
                "CapsWriter 服务端启动后立即退出，请检查模型目录是否完整"
            )
        time.sleep(1)
    raise TranscriptionError(
        f"CapsWriter 服务端启动超时（{config.CAPSWRITER_START_TIMEOUT}s），请手动启动 start_server.exe 排查"
    )


def transcribe(audio_path: Path) -> str:
    """转写单个音视频文件，返回整理后的整段文本。"""
    audio_path = Path(audio_path).resolve()
    if not audio_path.exists():
        raise TranscriptionError(f"音频文件不存在：{audio_path}")

    ensure_server()

    d = config.CAPSWRITER_DIR
    client_exe = d / "start_client.exe"
    if not client_exe.exists():
        raise TranscriptionError(f"未找到 CapsWriter 客户端：{client_exe}")

    merge_out = audio_path.with_suffix(".merge.txt")
    txt_out = audio_path.with_suffix(".txt")
    for f in (merge_out, txt_out, audio_path.with_suffix(".json"), audio_path.with_suffix(".srt")):
        f.unlink(missing_ok=True)

    env = os.environ.copy()
    env["PATH"] = str(d) + os.pathsep + env.get("PATH", "")

    try:
        proc = subprocess.run(
            [str(client_exe), str(audio_path)],
            cwd=str(d),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3600,
            startupinfo=_hidden_startup(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as e:
        raise TranscriptionError("转写超时（>60 分钟），请缩短音频或检查 CapsWriter 服务端") from e

    if not merge_out.exists():
        detail = (proc.stdout or proc.stderr or "").strip()[-500:]
        raise TranscriptionError(f"转写未生成结果：{detail or '客户端异常退出'}")

    text = merge_out.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise TranscriptionError("转写完成但没有识别到内容，请确认音频包含清晰人声")
    return text

