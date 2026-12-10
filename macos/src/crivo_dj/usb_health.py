from __future__ import annotations

import shutil
from pathlib import Path

from .metadata import AUDIO_EXTENSIONS, read_track


def diagnose(root: Path, full_read: bool = False) -> dict:
    root = root.resolve()
    if not root.is_dir(): raise FileNotFoundError(f"Dispositivo não encontrado: {root}")
    usage = shutil.disk_usage(root)
    files = [path for path in root.rglob("*") if path.is_file()]
    audio = [path for path in files if path.suffix.lower() in AUDIO_EXTENSIONS]
    unreadable, inspected = [], 0
    if full_read:
        for path in files:
            try:
                with path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""): pass
                inspected += 1
            except OSError: unreadable.append(str(path))
    rekordbox = root / "PIONEER" / "rekordbox"
    libraries = [name for name in ("EXPORT.PDB", "exportLibrary.db") if (rekordbox / name).is_file()]
    return {"root": str(root), "files": len(files), "audio": len(audio), "total_bytes": usage.total, "free_bytes": usage.free, "free_percent": round(usage.free * 100 / usage.total, 1) if usage.total else 0, "libraries": libraries, "full_read": full_read, "inspected": inspected, "unreadable": unreadable, "limitation": "Memórias USB normalmente não informam desgaste físico confiável. O CRIVO relata apenas o que conseguiu ler."}
