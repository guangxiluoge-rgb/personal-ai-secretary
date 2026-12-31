from __future__ import annotations

import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

from cryptography.fernet import Fernet


def _data_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / "PersonalAILifeOS"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _persistent_secret(data_dir: Path, filename: str, factory) -> str:
    path = data_dir / filename
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    value = factory()
    path.write_text(value, encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return value


def main() -> None:
    data_dir = _data_dir()
    os.environ["ENV"] = "desktop"
    os.environ["DESKTOP_MODE"] = "true"
    os.environ["DATABASE_URL"] = f"sqlite:///{(data_dir / 'lifeos.sqlite3').as_posix()}"
    os.environ["STORAGE_DIR"] = str(data_dir / "uploads")
    os.environ["VOICE_MODEL_DIR"] = str(data_dir / "models")
    os.environ["JWT_SECRET"] = _persistent_secret(data_dir, "desktop.secret", lambda: secrets.token_urlsafe(48))
    os.environ["SETTINGS_ENCRYPTION_KEY"] = _persistent_secret(
        data_dir, "settings.key", lambda: Fernet.generate_key().decode("ascii")
    )
    (data_dir / "uploads").mkdir(exist_ok=True)
    (data_dir / "models").mkdir(exist_ok=True)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    origin = f"http://localhost:{port}"
    os.environ["DESKTOP_ORIGIN"] = origin

    import uvicorn
    import webview
    from app.db import engine
    from app.main import app
    from app.models import Base
    from app.models.admin import AdminUser, SystemSetting  # noqa: F401

    Base.metadata.create_all(bind=engine)

    server = uvicorn.Server(uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
    ))
    thread = threading.Thread(target=server.run, daemon=True, name="personal-ai-api")
    thread.start()

    url = f"{origin}/desktop"
    for _ in range(100):
        try:
            with urllib.request.urlopen(f"{origin}/health", timeout=0.5):
                break
        except Exception:
            time.sleep(0.1)
    else:
        server.should_exit = True
        raise RuntimeError("本机 API 服务启动失败")

    window = webview.create_window(
        "AI Life OS",
        url,
        width=1280,
        height=900,
        min_size=(980, 680),
        text_select=True,
    )
    window.events.closed += lambda: setattr(server, "should_exit", True)
    webview.start(debug=os.environ.get("DESKTOP_DEBUG", "").lower() == "true")


if __name__ == "__main__":
    main()
