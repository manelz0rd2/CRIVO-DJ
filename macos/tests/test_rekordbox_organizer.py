from pathlib import Path

from crivo_dj.models import Track
from crivo_dj.rekordbox_organizer import group_library


def test_groups_rekordbox_tracks_with_same_modes_as_files(tmp_path: Path):
    path = tmp_path / "track.mp3"; path.write_bytes(b"audio")
    groups = group_library([Track(path=path, genre="House", bpm=128)], "genre_bpm")
    assert list(groups) == ["House — 125-129 BPM"]


def test_can_exclude_unanalyzed_bpm(tmp_path: Path):
    path = tmp_path / "track.mp3"; path.write_bytes(b"audio")
    assert group_library([Track(path=path, genre="House")], "genre_bpm", False) == {}
