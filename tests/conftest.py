import subprocess

import pytest


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory):
    """ffmpeg bilan 3 soniyalik sinov videosi yaratadi."""
    path = tmp_path_factory.mktemp("media") / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-c:v", "libx264", "-c:a", "aac", "-shortest", str(path),
        ],
        check=True,
    )
    return path
