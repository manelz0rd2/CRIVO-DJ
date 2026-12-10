from pathlib import Path

from crivo_dj.equipment import catalog, compare


def test_catalog_contains_cdj_and_xdj_profiles():
    names = {item["Name"] for item in catalog()}
    assert "Pioneer DJ CDJ-3000" in names
    assert "Pioneer DJ XDJ-RX3" in names


def test_one_library_requirement_is_honest(tmp_path: Path):
    profile = next(item for item in catalog() if item["Id"] == "xdj-az")
    result = compare(tmp_path, profile, "FAT32")
    library = next(item for item in result["checks"] if item["name"] == "Biblioteca do Rekordbox")
    assert library["level"] == "Incompatível"
