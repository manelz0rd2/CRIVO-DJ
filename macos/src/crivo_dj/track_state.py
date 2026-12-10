from __future__ import annotations

import json
import os
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from .models import Track
from .paths import app_data_dir

EVENTS = {"Downloaded", "Organized", "RekordboxExported", "UsbExported"}


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "").casefold()
    return " ".join("".join(char if char.isalnum() else " " for char in text if not unicodedata.combining(char)).split())


def identity(track: Track) -> str:
    url = (track.source_url or "").split("?", 1)[0].split("#", 1)[0].strip().casefold()
    if url:
        return f"url:{url}"
    artist, title = normalize(track.artist), normalize(track.title)
    if artist or title:
        return f"track:{artist}|{title}"
    return f"path:{os.path.normcase(os.path.abspath(track.path))}" if track.path else ""


class TrackRegistry:
    def __init__(self, path: Path | None = None):
        self.path = path or app_data_dir() / "track-state.json"

    def _read(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            return value if isinstance(value.get("tracks"), list) else {"version": 1, "tracks": []}
        except (OSError, ValueError, AttributeError):
            return {"version": 1, "tracks": []}

    def _write(self, value: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    @staticmethod
    def _match(record: dict, track: Track, key: str) -> bool:
        if record.get("identity") == key:
            return True
        if track.path and os.path.normcase(os.path.abspath(track.path)) in {os.path.normcase(path) for path in record.get("known_paths", [])}:
            return True
        return bool(normalize(track.artist) and normalize(track.title) and normalize(record.get("artist", "")) == normalize(track.artist) and normalize(record.get("title", "")) == normalize(track.title))

    def register(self, track: Track, event: str, playlist: str = "", destination: str = "") -> None:
        if event not in EVENTS:
            raise ValueError(f"Evento desconhecido: {event}")
        key = identity(track)
        if not key:
            return
        data = self._read()
        record = next((item for item in data["tracks"] if self._match(item, track, key)), None)
        if record is None:
            record = {"identity": key, "title": track.title, "artist": track.artist, "source_url": track.source_url, "known_paths": [], "events": []}
            data["tracks"].append(record)
        if track.path:
            path = str(track.path.resolve())
            if path not in record["known_paths"]:
                record["known_paths"].append(path)
        record.update(title=track.title, artist=track.artist, source_url=track.source_url or record.get("source_url", ""))
        record["events"].append({"type": event, "at": datetime.now(timezone.utc).isoformat(), "path": str(track.path or ""), "playlist": playlist, "destination": destination})
        self._write(data)

    def state(self, track: Track) -> dict:
        key, data = identity(track), self._read()
        record = next((item for item in data["tracks"] if self._match(item, track, key)), None)
        if record is None:
            return {"known": False, "label": "Nova"}
        types = {event.get("type") for event in record.get("events", [])}
        label = "Já exportada para USB" if "UsbExported" in types else "Já enviada ao Rekordbox" if "RekordboxExported" in types else "Já organizada" if "Organized" in types else "Já baixada" if "Downloaded" in types else "Conhecida"
        return {"known": True, "label": label, "events": types, "record": record}
