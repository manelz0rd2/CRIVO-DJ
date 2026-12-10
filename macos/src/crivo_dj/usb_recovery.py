from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from .vendor.pdblib.pdbdatabase import PDBDatabase


def safe_name(value: str) -> str:
    return re.sub(r'[/:\\*?"<>|]', "-", value).strip().strip(".") or "Playlist sem nome"


def _source_path(root: Path, value: str) -> Path:
    normalized = value.replace("\\", "/").lstrip("/")
    return root / normalized


def analyze(root: Path) -> dict:
    root = root.resolve()
    database_path = root / "PIONEER" / "rekordbox" / "EXPORT.PDB"
    if not database_path.is_file():
        raise FileNotFoundError("A biblioteca antiga do Rekordbox não foi encontrada neste dispositivo.")
    database = PDBDatabase(); database.load_file(str(database_path))
    playlists = []
    for playlist in database["playlists"]:
        if playlist.is_folder:
            continue
        entries = database.get_playlist(playlist.id)
        confirmed, missing = [], []
        for track in entries:
            source = _source_path(root, str(track.path))
            record = {"title": str(track.title), "source": str(source), "relative": str(track.path)}
            (confirmed if source.is_file() else missing).append(record)
        status = "Recuperável" if confirmed and not missing else "Recuperação parcial" if confirmed else "Não foi possível confirmar"
        playlists.append({"name": str(playlist.name), "status": status, "confirmed": confirmed, "missing": missing})
    return {"source": str(root), "database": str(database_path), "audio_count": len(database["tracks"]), "playlists": playlists, "recoverable": sum(item["status"] == "Recuperável" for item in playlists), "partial": sum(item["status"] == "Recuperação parcial" for item in playlists), "unconfirmed": sum(item["status"] == "Não foi possível confirmar" for item in playlists)}


def recover(plan: dict, destination: Path, progress=None) -> Path:
    destination = destination.resolve()
    source = Path(plan["source"]).resolve()
    if destination == source or source in destination.parents:
        raise ValueError("Escolha um destino fora do dispositivo original.")
    root = destination / "CRIVO DJ - Cópia recuperada"
    root.mkdir(parents=True, exist_ok=False)
    total = sum(len(item["confirmed"]) for item in plan["playlists"]); current = 0
    for playlist in plan["playlists"]:
        folder = root / safe_name(playlist["name"]); folder.mkdir(parents=True, exist_ok=True)
        m3u = []
        for entry in playlist["confirmed"]:
            current += 1
            source_file = Path(entry["source"])
            target = folder / source_file.name
            index = 2
            while target.exists():
                target = folder / f"{source_file.stem} ({index}){source_file.suffix}"; index += 1
            shutil.copy2(source_file, target); m3u.append(target.name)
            if progress: progress(current, total, playlist["name"])
        (folder / f"{safe_name(playlist['name'])}.m3u8").write_text("#EXTM3U\n" + "\n".join(m3u), encoding="utf-8-sig")
    (root / "Relatorio-recuperacao.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return root
