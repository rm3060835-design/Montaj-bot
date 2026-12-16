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
