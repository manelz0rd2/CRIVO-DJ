from pathlib import Path

from crivo_dj.models import Track
from crivo_dj.track_state import TrackRegistry, identity


def test_identity_keeps_different_versions_separate():
    assert identity(Track(title="Song (Extended Mix)", artist="DJ")) != identity(Track(title="Song (Radio Edit)", artist="DJ"))


def test_registry_tracks_progress_without_losing_paths(tmp_path: Path):
    registry = TrackRegistry(tmp_path / "state.json")
    audio = tmp_path / "song.mp3"; audio.write_bytes(b"audio")
    track = Track(path=audio, title="Song", artist="DJ", source_url="https://example.test/song?x=1")
    registry.register(track, "Downloaded")
    registry.register(track, "Organized", destination=str(tmp_path / "organized"))
    state = registry.state(track)
    assert state["label"] == "Já organizada"
    assert {"Downloaded", "Organized"} <= state["events"]
    assert str(audio.resolve()) in state["record"]["known_paths"]
