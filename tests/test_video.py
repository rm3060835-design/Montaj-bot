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
