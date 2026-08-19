"""灵犀办公 · 独立应用启动器（PyInstaller 打包入口）。"""

import multiprocessing
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

PORT = 30143
URL = f"http://127.0.0.1:{PORT}"


def _port_busy(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _open_browser():
    time.sleep(2.0)
    webbrowser.open(URL)


def _ensure_env(base: Path):
    example = base / ".env.example"
    target = base / ".env"
    if not target.exists() and example.exists():
        target.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        print("[灵犀办公] 已生成 .env，请打开编辑并填入 OFFICE_LLM_API_KEY（默认 Agnes）")


def main():
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        os.environ["OFFICE_BASE"] = str(base)
        _ensure_env(base)
    multiprocessing.freeze_support()

    if _port_busy(PORT):
        print(f"[灵犀办公] {PORT} 端口已被占用，可能已经在运行。")
        webbrowser.open(URL)
        input("按回车退出…")
        return

    threading.Thread(target=_open_browser, daemon=True).start()
    print("============================================")
    print("   灵犀办公 - 启动中...")
    print("   关闭本窗口即停止服务")
    print("============================================")

    import uvicorn
    from server.main import app

    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="info")


if __name__ == "__main__":
    main()
