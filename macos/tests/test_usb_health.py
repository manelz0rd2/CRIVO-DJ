from pathlib import Path

from crivo_dj.usb_health import diagnose


def test_diagnosis_is_read_only_and_finds_library(tmp_path: Path):
    library = tmp_path / "PIONEER" / "rekordbox"; library.mkdir(parents=True)
    (library / "EXPORT.PDB").write_bytes(b"db")
    audio = tmp_path / "track.mp3"; audio.write_bytes(b"audio")
    before = audio.read_bytes(); result = diagnose(tmp_path, True)
    assert result["audio"] == 1 and "EXPORT.PDB" in result["libraries"]
    assert audio.read_bytes() == before and not result["unreadable"]
