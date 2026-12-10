from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

from .paths import app_data_dir


def _folder() -> Path:
    path = app_data_dir() / "History"; path.mkdir(parents=True, exist_ok=True); return path


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""): digest.update(block)
    return digest.hexdigest()


def save_operation(action: str, items: list[dict]) -> Path:
    value = {"id": datetime.now().strftime("%Y%m%d-%H%M%S-%f"), "created": datetime.now().isoformat(), "action": action, "items": items, "undone": False}
    path = _folder() / f"{value['id']}.json"; path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"); return path


def operations() -> list[dict]:
    result = []
    for path in sorted(_folder().glob("*.json"), reverse=True):
        try: result.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError): pass
    return result


def undo(operation: dict) -> list[dict]:
    results = []
    for item in reversed(operation["items"]):
        source, destination = Path(item["source"]), Path(item["destination"])
        try:
            if not destination.is_file(): raise FileNotFoundError("O arquivo organizado não existe mais.")
            if item.get("hash") and file_hash(destination) != item["hash"]: raise RuntimeError("O arquivo foi alterado depois da organização.")
            if operation["action"] == "Move":
                if source.exists(): raise FileExistsError("A origem já contém outro arquivo.")
                source.parent.mkdir(parents=True, exist_ok=True); shutil.move(destination, source)
            else: destination.unlink()
            results.append({"file": str(destination), "status": "Restaurado"})
        except Exception as exc: results.append({"file": str(destination), "status": "Conflito", "error": str(exc)})
    operation["undone"] = not any(item["status"] == "Conflito" for item in results)
    (_folder() / f"{operation['id']}.json").write_text(json.dumps(operation, ensure_ascii=False, indent=2), encoding="utf-8")
    return results
