from pathlib import Path

from crivo_dj.usb_recovery import recover, safe_name


def test_recovery_creates_playlist_folder_audio_and_m3u8(tmp_path: Path):
    source = tmp_path / "usb"; source.mkdir()
    audio = source / "track.mp3"; audio.write_bytes(b"audio")
    destination = tmp_path / "out"; destination.mkdir()
    plan = {"source": str(source), "playlists": [{"name": "Warm Up", "confirmed": [{"source": str(audio)}], "missing": [], "status": "Recuperável"}]}
    result = recover(plan, destination)
    assert (result / "Warm Up" / "track.mp3").is_file()
    assert (result / "Warm Up" / "Warm Up.m3u8").is_file()
    assert audio.read_bytes() == b"audio"


def test_playlist_name_is_safe():
    assert safe_name('House / Peak:Time') == 'House - Peak-Time'
