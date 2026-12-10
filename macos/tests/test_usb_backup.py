from pathlib import Path

import pytest

from crivo_dj.usb_backup import create_plan, execute


def test_backup_copies_and_validates_without_changing_source(tmp_path: Path):
    source = tmp_path / "usb"; source.mkdir()
    destination = tmp_path / "copies"; destination.mkdir()
    audio = source / "Music" / "track.mp3"; audio.parent.mkdir(); audio.write_bytes(b"audio")
    before = audio.read_bytes()
    result = execute(create_plan(source, destination))
    assert (result / "Music" / "track.mp3").read_bytes() == before
    assert audio.read_bytes() == before
    assert (result / "Manifesto-SHA256.json").is_file()


def test_backup_rejects_destination_inside_source(tmp_path: Path):
    source = tmp_path / "usb"; source.mkdir()
    destination = source / "copy"; destination.mkdir()
    with pytest.raises(ValueError):
        create_plan(source, destination)
