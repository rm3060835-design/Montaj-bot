import subprocess

import pytest


def _make_video(path, duration, audio_expr=None):
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc=duration={duration}:size=320x240:rate=25",
    ]
    if audio_expr:
        cmd += ["-f", "lavfi", "-i", f"aevalsrc='{audio_expr}':d={duration}:s=44100"]
        cmd += ["-c:v", "libx264", "-c:a", "aac", "-shortest"]
    else:
        cmd += ["-c:v", "libx264", "-an"]
    subprocess.run(cmd + [str(path)], check=True)
    return path


@pytest.fixture(scope="session")
def media_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("media")


@pytest.fixture(scope="session")
def sample_video(media_dir):
    """3 soniya, uzluksiz ovoz — kesiladigan jimlik yo'q."""
    return _make_video(media_dir / "sample.mp4", 3, "0.5*sin(2*PI*440*t)")


@pytest.fixture(scope="session")
def gap_video(media_dir):
    """6 soniya: 1.5-3.5 soniya oralig'ida 2 soniya jimlik."""
    return _make_video(
        media_dir / "gap.mp4", 6, "if(between(t,1.5,3.5),0,0.5*sin(2*PI*440*t))"
    )


@pytest.fixture(scope="session")
def silent_video(media_dir):
    """Ovozsiz video."""
    return _make_video(media_dir / "silent.mp4", 3)
