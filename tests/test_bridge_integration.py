"""Soxta ko'prik (Local Bot API Server) bilan to'liq sinov.

Haqiqiy Telegram'ga ham, haqiqiy tokenga ham murojaat qilinmaydi: kompyuterning
o'zida kichik soxta server ko'tariladi va bot u bilan xuddi haqiqiy ko'prik
bilan gaplashgandek gaplashadi.
"""
import json
import shutil
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from telegram import Update
from telegram.ext import ContextTypes

from bot import main
from bot.config import Config

TOKEN = "123456:FAKE-TOKEN-FOR-TESTS"
OWNER_ID = 111
BIG_SIZE = 300 * 1024 * 1024  # 300 MB — oddiy serverda rad etilardi


class FakeBridge:
    def __init__(self, video_file: Path):
        self.video_file = video_file
        self.calls = []  # (usul, so'rov tanasi)
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8", "replace")
                method = self.path.rsplit("/", 1)[-1]
                bridge.calls.append((method, body))
                result = bridge.answer(method)
                data = json.dumps({"ok": True, "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, method):
        now = int(datetime.now(timezone.utc).timestamp())
        chat = {"id": OWNER_ID, "type": "private"}
        if method == "getMe":
            return {"id": 123456, "is_bot": True, "first_name": "Montaj", "username": "montaj_test_bot"}
        if method == "getFile":
            return {
                "file_id": "vid", "file_unique_id": "u",
                "file_size": BIG_SIZE, "file_path": str(self.video_file),
            }
        if method in ("sendMessage", "sendVideo"):
            return {"message_id": len(self.calls), "date": now, "chat": chat, "text": "ok"}
        raise AssertionError(f"Kutilmagan so'rov: {method}")

    def methods(self):
        return [m for m, _ in self.calls]

    def stop(self):
        self.server.shutdown()


@pytest.fixture
def bridge(gap_video, tmp_path):
    # Ko'prik videoni o'z papkasiga saqlagandek qilamiz.
    server_file = tmp_path / "bridge-data" / TOKEN / "videos" / "file_0.mp4"
    server_file.parent.mkdir(parents=True)
    shutil.copy(gap_video, server_file)
    fake = FakeBridge(server_file)
    yield fake
    fake.stop()


async def test_big_video_is_cut_through_bridge(bridge, tmp_path):
    cfg = Config(
        token=TOKEN,
        allowed_user_ids=(OWNER_ID,),
        api_url=bridge.url,
        work_dir=str(tmp_path / "work"),
    )
    app = main.build_application(cfg)
    await app.initialize()
    try:
        update = Update.de_json(
            {
                "update_id": 1,
                "message": {
                    "message_id": 5,
                    "date": int(datetime.now(timezone.utc).timestamp()),
                    "chat": {"id": OWNER_ID, "type": "private"},
                    "from": {"id": OWNER_ID, "is_bot": False, "first_name": "Ega"},
                    "video": {
                        "file_id": "vid", "file_unique_id": "u", "width": 320,
                        "height": 240, "duration": 3, "file_size": BIG_SIZE,
                    },
                },
            },
            app.bot,
        )
        context = ContextTypes.DEFAULT_TYPE(application=app)
        await main.handle_video(update, context)
    finally:
        await app.shutdown()

    assert bridge.methods() == [
        "getMe", "sendMessage", "getFile", "sendMessage", "sendMessage", "sendVideo",
    ]

    texts = [parse_qs(b)["text"][0] for m, b in bridge.calls if m == "sendMessage"]
    assert texts[0].startswith("Videongizni oldim")
    assert "Davomiyligi: 6 soniya" in texts[1]
    assert texts[2] == main.CUTTING_TEXT

    # Kesilgan video ko'prikka qayta yuklanmaydi — faqat diskdagi manzili (file://) beriladi.
    sent = parse_qs(bridge.calls[-1][1])
    work_uri = (tmp_path / "work").as_uri()
    assert sent["video"][0].startswith(work_uri)
    assert sent["video"][0].endswith("/jimliksiz.mp4")
    assert sent["caption"][0].startswith("✂️ Jimlik kesildi: 6 soniya → 4 soniya")
    # Ishlatilgan video diskdan o'chirildi.
    assert not bridge.video_file.exists()
