from pathlib import Path

from crivo_dj.audit import audit_tracks, prepare_set, quality_assessment
from crivo_dj.models import Track


def test_lossless_is_not_flagged_by_bitrate(tmp_path: Path):
    path = tmp_path / "track.wav"; path.write_bytes(b"audio")
    assert quality_assessment(Track(path=path, bitrate=0))[0] == "Saudável"


def test_missing_file_blocks_prepare_set(tmp_path: Path):
    rows = audit_tracks([Track(path=tmp_path / "missing.mp3", title="Track", artist="DJ", genre="House")])
    result = prepare_set(rows)
    assert not result["ready"] and len(result["blocked"]) == 1


def test_quality_profile_changes_classification(tmp_path: Path):
    path = tmp_path / "track.mp3"; path.write_bytes(b"audio")
    track = Track(path=path, bitrate=160)
    assert quality_assessment(track, "Tolerante")[0] == "Preferência"
    assert quality_assessment(track, "Exigente")[0] == "Problema"
