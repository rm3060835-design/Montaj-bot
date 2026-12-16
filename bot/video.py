"""Video bilan ishlash qismi (Telegram'dan mustaqil).

Hozir: ma'lumot olish va jimlikni kesish. Keyinchalik montaj ham shu faylga qo'shiladi.
"""
import json
import re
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


# ---------------------------------------------------------------------------
# Jimlikni kesish
# ---------------------------------------------------------------------------

# Shundan past ovoz "jimlik" hisoblanadi (telefonda yozilgan nutq uchun mos).
SILENCE_NOISE_DB = -35
# Shundan qisqa pauzalar kesilmaydi — nutq tabiiy eshitilishi uchun.
SILENCE_MIN_SECONDS = 0.6
# Har bir gapning oldi va orqasidan qoldiriladigan zaxira (so'z boshi/oxiri kesilmasligi uchun).
SILENCE_PADDING = 0.15
# Bundan qisqa bo'laklar tashlab yuboriladi (shovqin chiqishi).
MIN_SEGMENT_SECONDS = 0.1
# Kesish natijasida kamida shuncha soniya qisqarmasa, video o'zgartirilmaydi.
MIN_SAVED_SECONDS = 1.0
# Bo'lak chegarasidagi "chirt" ovozining oldini olish uchun juda qisqa ovoz so'nishi.
_AUDIO_FADE = 0.01
# Filtr juda uzun bo'lib ketmasligi uchun bo'laklar soni chegarasi.
_MAX_SEGMENTS = 400

_SILENCE_START = re.compile(r"silence_start:\s*(-?[\d.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*(-?[\d.]+)")


def has_audio(path) -> bool:
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=index", "-of", "csv=p=0", str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return result.returncode == 0 and bool(result.stdout.strip())


def detect_silences(path, duration: float, noise_db: float = SILENCE_NOISE_DB,
                    min_silence: float = SILENCE_MIN_SECONDS) -> list:
    """Jim joylarni [(boshi, oxiri), ...] ko'rinishida qaytaradi."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
        "-vn", "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}",
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3 * 3600)
    except FileNotFoundError as exc:
        raise VideoError("ffmpeg topilmadi.") from exc
    if result.returncode != 0:
        raise VideoError("Ovozni tahlil qilib bo'lmadi.")

    silences = []
    start = None
    for line in result.stderr.splitlines():
        m = _SILENCE_START.search(line)
        if m:
            start = max(0.0, float(m.group(1)))
            continue
        m = _SILENCE_END.search(line)
        if m and start is not None:
            silences.append((start, min(duration, float(m.group(1)))))
            start = None
    if start is not None:  # video jimlik bilan tugagan
        silences.append((start, duration))
    return silences


def keep_segments(silences, duration: float, padding: float = SILENCE_PADDING,
                  min_segment: float = MIN_SEGMENT_SECONDS) -> list:
    """Jim joylardan tashqaridagi (saqlanadigan) bo'laklarni hisoblaydi."""
    segments = []
    cursor = 0.0       # saqlanadigan bo'lak boshi (zaxira bilan)
    speech_start = 0.0  # haqiqiy ovoz boshi (zaxirasiz)
    for s_start, s_end in sorted(silences):
        # Jimlikdan oldin haqiqatan ovoz bo'lgan bo'lsagina bo'lak qo'shamiz.
        if s_start - speech_start >= min_segment:
            segments.append((cursor, min(duration, s_start + padding)))
        speech_start = max(speech_start, s_end)
        cursor = max(cursor, s_end - padding)
    if duration - speech_start >= min_segment:
        segments.append((cursor, duration))

    # Ustma-ust tushgan yoki tegib turgan bo'laklarni birlashtiramiz.
    merged = []
    for start, end in segments:
        if merged and start <= merged[-1][1] + 1e-3:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return [(round(a, 3), round(b, 3)) for a, b in merged]


def _limit_segments(segments, max_count: int = _MAX_SEGMENTS) -> list:
    """Bo'laklar juda ko'p bo'lsa, eng qisqa oraliqlarni yopib, sonini kamaytiradi."""
    segments = list(segments)
    while len(segments) > max_count:
        gaps = [(segments[i + 1][0] - segments[i][1], i) for i in range(len(segments) - 1)]
        _, i = min(gaps)
        segments[i:i + 2] = [(segments[i][0], segments[i + 1][1])]
    return segments


def _concat_filter(segments) -> str:
    parts = []
    labels = []
    for i, (start, end) in enumerate(segments):
        fade_out = max(0.0, end - start - _AUDIO_FADE)
        parts.append(f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}]")
        parts.append(
            f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d={_AUDIO_FADE},afade=t=out:st={fade_out:.3f}:d={_AUDIO_FADE}[a{i}]"
        )
        labels.append(f"[v{i}][a{i}]")
    parts.append(f"{''.join(labels)}concat=n={len(segments)}:v=1:a=1[v][a]")
    return ";".join(parts)


def render_segments(src, dst, segments) -> None:
    """Faqat berilgan bo'laklarni qoldirib, yangi video yasaydi (asl ranglar saqlanadi)."""
    segments = _limit_segments(segments)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
        "-filter_complex", _concat_filter(segments),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(dst),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=6 * 3600)
    except FileNotFoundError as exc:
        raise VideoError("ffmpeg topilmadi.") from exc
    if result.returncode != 0 or not Path(dst).exists():
        raise VideoError("Videoni kesib bo'lmadi.")


def cut_silences(src, dst) -> dict:
    """Videodagi jim joylarni kesib tashlaydi.

    Natija: {"status": "cut" | "no_silence" | "no_audio", "before": soniya, "after": soniya,
             "removed": soniya}
    "cut" bo'lsa, yangi video dst ga yoziladi.
    """
    duration = get_duration(src)
    if not has_audio(src):
        return {"status": "no_audio", "before": duration, "after": duration, "removed": 0.0}

    silences = detect_silences(src, duration)
    segments = keep_segments(silences, duration)
    kept = sum(b - a for a, b in segments)
    if not segments or duration - kept < MIN_SAVED_SECONDS:
        return {"status": "no_silence", "before": duration, "after": duration, "removed": 0.0}

    render_segments(src, dst, segments)
    after = get_duration(dst)
    return {
        "status": "cut",
        "before": duration,
        "after": after,
        "removed": max(0.0, duration - after),
    }
