"""Video bilan ishlash qismi (Telegram'dan mustaqil).

Keyinchalik kesish va montaj funksiyalari shu faylga qo'shiladi.
"""
import json
import subprocess
import time
from pathlib import Path

MB = 1024 * 1024
GB = 1024 * MB

# Oddiy Telegram serveri: botga 20 MB gacha qabul qilish, 50 MB gacha yuborish.
MAX_DOWNLOAD_BYTES = 20 * MB
MAX_UPLOAD_BYTES = 50 * MB
# Ko'prik (Local Bot API Server): qabul qilishda Telegram chegara qo'ymaydi,
# eng katta video — Telegram Premium foydalanuvchisi yuboradigan 4 GB.
# Bot o'zi esa 2000 MB gacha yubora oladi.
MAX_LOCAL_BYTES = 4 * GB
MAX_LOCAL_UPLOAD_BYTES = 2000 * MB

# Ko'prik yuklab olgan fayllar turadigan papkalar (ko'prikning ichki bazasiga tegmaymiz).
_SERVER_FILE_DIRS = ("videos", "documents", "video_notes", "animations", "temp")


class VideoError(Exception):
    """Videoni o'qib bo'lmasa."""


def max_size(local_mode: bool) -> int:
    """Bot qabul qila oladigan eng katta video."""
    return MAX_LOCAL_BYTES if local_mode else MAX_DOWNLOAD_BYTES


def max_send_size(local_mode: bool) -> int:
    """Bot qaytarib yubora oladigan eng katta video."""
    return MAX_LOCAL_UPLOAD_BYTES if local_mode else MAX_UPLOAD_BYTES


def is_too_big(size_bytes, limit: int = MAX_DOWNLOAD_BYTES) -> bool:
    return size_bytes is not None and size_bytes > limit


def format_size(size_bytes: int) -> str:
    mb = size_bytes / MB
    if mb >= 1000:
        return f"{mb / 1024:.1f} GB"
    if mb >= 1:
        return f"{mb:.1f} MB"
    return f"{size_bytes / 1024:.0f} KB"


def format_duration(seconds: float) -> str:
    total = int(round(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    parts = []
    if hours:
        parts.append(f"{hours} soat")
    if minutes:
        parts.append(f"{minutes} daqiqa")
    if secs or not parts:
        parts.append(f"{secs} soniya")
    return " ".join(parts)


def get_duration(path) -> float:
    """ffprobe yordamida video davomiyligini soniyada qaytaradi."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json", str(path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except FileNotFoundError as exc:
        raise VideoError("ffprobe topilmadi (ffmpeg o'rnatilmagan).") from exc
    if result.returncode != 0:
        raise VideoError("Videoni o'qib bo'lmadi.")
    try:
        return float(json.loads(result.stdout)["format"]["duration"])
    except (KeyError, ValueError, TypeError) as exc:
        raise VideoError("Video davomiyligini aniqlab bo'lmadi.") from exc


def describe(path) -> dict:
    """Video haqida qisqa ma'lumot: davomiylik va hajm."""
    path = Path(path)
    return {
        "duration": get_duration(path),
        "size": path.stat().st_size,
    }


def cleanup_old_files(work_dir=None, files_dir=None, max_age_hours: float = 6) -> int:
    """Eskirib qolgan vaqtinchalik videolarni o'chiradi. O'chirilgan fayllar sonini qaytaradi.

    Bot xatolik bilan to'xtab qolsa ham disk asta-sekin to'lib qolmasligi uchun.
    """
    folders = []
    if work_dir:
        folders.append(Path(work_dir))
    if files_dir:
        root = Path(files_dir)
        for name in _SERVER_FILE_DIRS:
            folders.extend(root.glob(f"*/{name}"))

    cutoff = time.time() - max_age_hours * 3600
    removed = 0
    for folder in folders:
        if not folder.is_dir():
            continue
        for item in folder.rglob("*"):
            try:
                if item.is_file() and not item.name.startswith(".") and item.stat().st_mtime < cutoff:
                    item.unlink()
                    removed += 1
            except OSError:
                pass
    return removed
