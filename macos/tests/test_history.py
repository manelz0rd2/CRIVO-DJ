from pathlib import Path

import crivo_dj.history as history
from crivo_dj.models import Track
from crivo_dj.organizer import organize_tracks


def test_copy_operation_can_be_undone(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(history, "app_data_dir", lambda: tmp_path / "data")
    import crivo_dj.organizer as organizer
    monkeypatch.setattr(organizer, "save_operation", history.save_operation)
    source = tmp_path / "source" / "track.mp3"; source.parent.mkdir(); source.write_bytes(b"audio")
    destination = tmp_path / "out"
    organize_tracks([Track(path=source, title="Track", artist="DJ", genre="House")], destination, True)
    operation = history.operations()[0]; result = history.undo(operation)
    assert result[0]["status"] == "Restaurado" and source.is_file()
