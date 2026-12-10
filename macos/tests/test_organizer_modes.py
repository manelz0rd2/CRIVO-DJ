from pathlib import Path

from crivo_dj.models import Track
from crivo_dj.organizer import bpm_range, organization_parts


def test_bpm_ranges_follow_windows_contract():
    assert bpm_range(89) == "000-089 BPM"
    assert bpm_range(124) == "120-124 BPM"
    assert bpm_range(128) == "125-129 BPM"
    assert bpm_range(None) == "BPM não analisado"


def test_combined_organization_uses_genre_and_bpm(tmp_path: Path):
    audio = tmp_path / "track.mp3"
    audio.write_bytes(b"test")
    track = Track(path=audio, genre="House", bpm=128)
    assert organization_parts(track, "genre_bpm") == ["House", "125-129 BPM"]


def test_missing_bpm_is_explicit(tmp_path: Path):
    audio = tmp_path / "track.mp3"
    audio.write_bytes(b"test")
    track = Track(path=audio, genre="UK Garage")
    assert organization_parts(track, "date_genre_bpm")[-2:] == ["UK Garage", "BPM não analisado"]
