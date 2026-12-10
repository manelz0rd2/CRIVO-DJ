from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path

from .metadata import scan_audio


def catalog() -> list[dict]:
    resource = files("crivo_dj").joinpath("resources/equipamentos.json")
    return json.loads(resource.read_text(encoding="utf-8"))["Profiles"]


def compare(root: Path, profile: dict, filesystem: str = "") -> dict:
    root = root.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Dispositivo não encontrado: {root}")
    checks = []
    supported_fs = {value.upper() for value in profile["FileSystems"]}
    if filesystem:
        checks.append({"name": "Sistema de arquivos", "level": "Compatível" if filesystem.upper() in supported_fs else "Incompatível", "detail": filesystem})
    else:
        checks.append({"name": "Sistema de arquivos", "level": "Não foi possível confirmar", "detail": "O sistema não informou o formato."})
    rekordbox = root / "PIONEER" / "rekordbox"
    device, one = (rekordbox / "EXPORT.PDB").is_file(), (rekordbox / "exportLibrary.db").is_file()
    mode = profile["LibraryMode"]
    library_ok = device if mode == "DeviceLibrary" else one if mode == "OneLibrary" else device or one
    checks.append({"name": "Biblioteca do Rekordbox", "level": "Compatível" if library_ok else "Incompatível", "detail": "Estrutura esperada encontrada." if library_ok else "A estrutura exigida não foi encontrada."})
    tracks = scan_audio(root)
    accepted = {value.upper().lstrip(".") for value in profile["Extensions"]}
    unsupported = [track for track in tracks if track.path and track.path.suffix.upper().lstrip(".") not in accepted]
    checks.append({"name": "Formatos de áudio", "level": "Incompatível" if unsupported else "Compatível" if tracks else "Não foi possível confirmar", "detail": f"{len(unsupported)} arquivo(s) fora da lista documentada." if unsupported else f"{len(tracks)} áudio(s) comparados."})
    above = [track for track in tracks if track.sample_rate and track.sample_rate > int(profile["MaximumSampleRate"])]
    checks.append({"name": "Sample rate", "level": "Incompatível" if above else "Compatível" if tracks else "Não foi possível confirmar", "detail": f"{len(above)} arquivo(s) acima do limite." if above else f"Limite: {profile['MaximumSampleRate']} Hz."})
    levels = {check["level"] for check in checks}
    overall = "Incompatível" if "Incompatível" in levels else "Não foi possível confirmar" if "Não foi possível confirmar" in levels else "Compatível"
    return {"profile": profile, "overall": overall, "checks": checks, "limitation": "A comparação cobre requisitos documentados e não substitui o teste no equipamento real."}
