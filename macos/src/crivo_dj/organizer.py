from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from .models import Track


def safe_component(value: str, fallback: str) -> str:
    value = re.sub(r"[/:\x00]", "-", value).strip().strip(".")
    return value or fallback


BPM_RANGES = (
    (0, 89, "000-089 BPM"), (90, 99, "090-099 BPM"),
    (100, 109, "100-109 BPM"), (110, 119, "110-119 BPM"),
    (120, 124, "120-124 BPM"), (125, 129, "125-129 BPM"),
    (130, 134, "130-134 BPM"), (135, 139, "135-139 BPM"),
    (140, 999, "140+ BPM"),
)


def bpm_range(value: float | None) -> str:
    if not value:
        return "BPM não analisado"
    rounded = int(round(value))
    for minimum, maximum, name in BPM_RANGES:
        if minimum <= rounded <= maximum:
            return name
    return "BPM não analisado"


def organization_parts(track: Track, mode: str) -> list[str]:
    genre = safe_component(track.genre, "Gênero faltante")
    bpm = bpm_range(track.bpm)
    date = datetime.fromtimestamp(track.path.stat().st_mtime).strftime("%Y - %m") if track.path and track.path.exists() else "Data faltante"
    return {
        "date": [date], "genre": [genre], "date_genre": [date, genre],
        "bpm": [bpm], "genre_bpm": [genre, bpm], "date_bpm": [date, bpm],
        "date_genre_bpm": [date, genre, bpm],
    }.get(mode, [genre])


def organize_tracks(tracks: list[Track], destination: Path, copy_files: bool = True, mode: str = "genre") -> list[Track]:
    destination.mkdir(parents=True, exist_ok=True)
    results: list[Track] = []
    for track in tracks:
        if not track.path or not track.path.is_file():
            raise FileNotFoundError(f"Arquivo não encontrado: {track.path}")
        artist = safe_component(track.artist, "Artista não informado")
        title = safe_component(track.title, track.path.stem)
        folder = destination.joinpath(*organization_parts(track, mode))
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{artist} - {title}{track.path.suffix.lower()}"
        if target.exists() and target.resolve() != track.path.resolve():
            index = 2
            while True:
                alternative = target.with_stem(f"{target.stem} ({index})")
                if not alternative.exists():
                    target = alternative
                    break
                index += 1
        if target.resolve() != track.path.resolve():
            if copy_files:
                shutil.copy2(track.path, target)
            else:
                shutil.move(track.path, target)
        track.path = target.resolve()
        track.status = "Organizada"
        results.append(track)
    return results

