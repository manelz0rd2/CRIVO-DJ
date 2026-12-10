from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .models import Track
from .organizer import organization_parts
from .rekordbox import audit_database, write_playlist


def load_library(database: Path, source_playlist: str = "") -> list[Track]:
    result = audit_database(database)
    tracks = []
    for item in result["tracks"]:
        if source_playlist and source_playlist not in item["playlists"]:
            continue
        tracks.append(Track(path=Path(item["location"]), title=item["title"], artist=item["artist"], album=item["album"], genre=item["genre"], year=item["year"] or None, bpm=item["bpm"] or None, key=item["key"], bitrate=item["bitrate"], sample_rate=item["sampleRate"], playlists=item["playlists"], analysis=item["analysis"]))
    return tracks


def group_library(tracks: list[Track], mode: str, include_unanalyzed: bool = True) -> dict[str, list[Track]]:
    groups = defaultdict(list)
    for track in tracks:
        parts = organization_parts(track, mode)
        if not include_unanalyzed and "BPM não analisado" in parts:
            continue
        groups[" — ".join(parts)].append(track)
    return dict(groups)


def create_grouped_playlists(database: Path, tracks: list[Track], mode: str, prefix: str = "CRIVO DJ", include_unanalyzed: bool = True) -> list[dict]:
    results = []
    for name, members in group_library(tracks, mode, include_unanalyzed).items():
        results.append(write_playlist(database, f"{prefix} — {name}" if prefix else name, members))
    return results
