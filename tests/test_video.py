import pytest

from bot import video


def test_size_limit():
    assert not video.is_too_big(None)
    assert not video.is_too_big(20 * 1024 * 1024)
    assert video.is_too_big(20 * 1024 * 1024 + 1)


def test_format_size():
    assert video.format_size(5 * 1024 * 1024) == "5.0 MB"
    assert video.format_size(512 * 1024) == "512 KB"


@pytest.mark.parametrize(
    "seconds, expected",
    [
        (0, "0 soniya"),
        (2.6, "3 soniya"),
        (65, "1 daqiqa 5 soniya"),
        (120, "2 daqiqa"),
        (3725, "1 soat 2 daqiqa 5 soniya"),
    ],
)
def test_format_duration(seconds, expected):
    assert video.format_duration(seconds) == expected


def test_describe_real_video(sample_video):
    info = video.describe(sample_video)
    assert info["duration"] == pytest.approx(3.0, abs=0.2)
    assert info["size"] == sample_video.stat().st_size


def test_broken_file_raises(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"bu video emas")
    with pytest.raises(video.VideoError):
        video.describe(bad)


def test_limits():
    assert video.max_size(False) == 20 * 1024 * 1024
    assert video.max_size(True) == 4 * 1024 * 1024 * 1024
    assert video.max_send_size(False) == 50 * 1024 * 1024
    assert video.max_send_size(True) == 2000 * 1024 * 1024
    assert not video.is_too_big(3 * 1024 * 1024 * 1024, video.max_size(True))
    assert video.format_size(2000 * 1024 * 1024) == "2.0 GB"
    assert video.format_size(4 * 1024 * 1024 * 1024) == "4.0 GB"


def test_cleanup_removes_only_old_videos(tmp_path):
    import os
    import time

    work = tmp_path / "work"
    files = tmp_path / "bridge"
    old_work = work / "tmpabc" / "video.mp4"
    old_server = files / "TOKEN" / "videos" / "file_1.mp4"
    new_server = files / "TOKEN" / "videos" / "file_2.mp4"
    database = files / "TOKEN" / "td.binlog"  # ko'prikning ichki bazasi — tegilmasin
    marker = work / ".cloud_logged_out"
    for f in (old_work, old_server, new_server, database, marker):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    old = time.time() - 7 * 3600
    for f in (old_work, old_server, database, marker):
        os.utime(f, (old, old))

    removed = video.cleanup_old_files(work, files, max_age_hours=6)

    assert removed == 2
    assert not old_work.exists() and not old_server.exists()
    assert new_server.exists() and database.exists() and marker.exists()


# --- Jimlikni kesish ---

def test_keep_segments_simple():
    # 10 soniyalik video, 3-6 oralig'ida jimlik
    assert video.keep_segments([(3.0, 6.0)], 10.0, padding=0.15) == [(0.0, 3.15), (5.85, 10.0)]


def test_keep_segments_silence_at_edges():
    segs = video.keep_segments([(0.0, 2.0), (8.0, 10.0)], 10.0, padding=0.15)
    assert segs == [(1.85, 8.15)]


def test_keep_segments_all_silent():
    assert video.keep_segments([(0.0, 10.0)], 10.0) == []


def test_keep_segments_close_silences_merge():
    # Ikki jimlik orasidagi juda qisqa (0.05 s) bo'lak tashlab yuboriladi
    segs = video.keep_segments([(2.0, 4.0), (4.05, 6.0)], 8.0, padding=0.0)
    assert segs == [(0.0, 2.0), (6.0, 8.0)]


def test_limit_segments():
    segs = [(i, i + 0.5) for i in range(10)]
    limited = video._limit_segments(segs, max_count=3)
    assert len(limited) == 3
    assert limited[0][0] == 0 and limited[-1][1] == 9.5


def test_detect_silences(gap_video):
    silences = video.detect_silences(gap_video, video.get_duration(gap_video))
    assert len(silences) == 1
    start, end = silences[0]
    assert start == pytest.approx(1.5, abs=0.1)
    assert end == pytest.approx(3.5, abs=0.1)


def test_cut_silences(gap_video, tmp_path):
    out = tmp_path / "out.mp4"
    result = video.cut_silences(gap_video, out)
    assert result["status"] == "cut"
    # 6 s - 2 s jimlik + 2 * 0.15 s zaxira = 4.3 s
    assert result["after"] == pytest.approx(4.3, abs=0.15)
    assert result["removed"] == pytest.approx(1.7, abs=0.15)
    assert out.exists()
    assert video.has_audio(out)
    # Asl o'lcham saqlanadi
    import subprocess
    dims = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
         "stream=width,height", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True,
    ).stdout.strip()
    assert dims == "320,240"
    # Natijada 0.5 soniyadan uzun jimlik qolmagan
    assert video.detect_silences(out, result["after"], min_silence=0.5) == []


def test_cut_silences_nothing_to_cut(sample_video, tmp_path):
    out = tmp_path / "out.mp4"
    result = video.cut_silences(sample_video, out)
    assert result["status"] == "no_silence"
    assert not out.exists()


def test_cut_silences_no_audio(silent_video, tmp_path):
    result = video.cut_silences(silent_video, tmp_path / "out.mp4")
    assert result["status"] == "no_audio"
