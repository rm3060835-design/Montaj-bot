"""Video bilan ishlash qismi (Telegram'dan mustaqil).

Keyinchalik kesish va montaj funksiyalari shu faylga qo'shiladi.
"""
import json
import subprocess
from pathlib import Path

# Telegram Bot API bot orqali 20 MB dan katta faylni yuklab olishga ruxsat bermaydi.
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024


class VideoError(Exception):
    """Videoni o'qib bo'lmasa."""


def is_too_big(size_bytes) -> bool:
    return size_bytes is not None and size_bytes > MAX_DOWNLOAD_BYTES


def format_size(size_bytes: int) -> str:
    mb = size_bytes / (1024 * 1024)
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
