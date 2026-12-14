"""在本地临时端口运行前端构建产物与 FastAPI 演示服务。"""

import secrets
import socket
import subprocess
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from app.core.config import Settings
from app.main import create_app
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

base = Path(__file__).resolve().parent
dist = base.parent / "frontend" / "dist"


def demo(folder):
    return create_app(
        Settings(
            _env_file=None,
            app_env="development",
            database_url="sqlite+aiosqlite:///:memory:",
            redis_url="redis://localhost:6379/15",
            upload_dir=folder,
            jwt_secret=secrets.token_hex(32),
            model_api_key=None,
        )
    )


if __name__ == "__main__":
    if not (dist / "index.html").exists():
        raise SystemExit("请先在 frontend 目录运行 pnpm run build")
    with TemporaryDirectory() as temp, socket.socket() as sock:
        app = demo(temp)
        app.mount("/assets", StaticFiles(directory=dist / "assets"))

        @app.get("/{path:path}")
        def index(path: str):
            return FileResponse(dist / "index.html")

        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("演示服务启动失败")
            subprocess.run(["node", str(base / "browser.cjs"), str(port)], check=True)
        finally:
            server.should_exit = True
            thread.join(8)
