from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class BackupFile:
    source: str
    relative: str
    size: int
    modified: float


@dataclass(frozen=True)
class BackupPlan:
    source: str
    destination: str
    files: tuple[BackupFile, ...]
    total_bytes: int
    available_bytes: int


def _inside(candidate: Path, parent: Path) -> bool:
    try:
        candidate.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def create_plan(source: Path, destination: Path) -> BackupPlan:
    source, destination = source.resolve(), destination.resolve()
    if not source.is_dir():
        raise FileNotFoundError(f"A origem não foi encontrada: {source}")
    if not destination.is_dir():
        raise FileNotFoundError(f"O destino não foi encontrado: {destination}")
    if _inside(destination, source):
        raise ValueError("Escolha um destino fora do dispositivo original.")
    files = tuple(BackupFile(str(path), str(path.relative_to(source)), path.stat().st_size, path.stat().st_mtime) for path in source.rglob("*") if path.is_file())
    usage = shutil.disk_usage(destination)
    total = sum(item.size for item in files)
    if usage.free < total + 100 * 1024 * 1024:
        raise OSError("O destino não possui espaço livre suficiente para uma cópia validada.")
    return BackupPlan(str(source), str(destination), files, total, usage.free)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def execute(plan: BackupPlan, progress: Callable[[int, int, str], None] | None = None) -> Path:
    source, destination = Path(plan.source), Path(plan.destination)
    if not source.is_dir() or not destination.is_dir():
        raise FileNotFoundError("A origem ou o destino foi desconectado antes da cópia.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    partial = destination / f"CRIVO DJ - Cópia segura - {stamp}.incompleta"
    final = destination / f"CRIVO DJ - Cópia segura - {stamp}"
    partial.mkdir(parents=False, exist_ok=False)
    manifest = []
    try:
        for index, item in enumerate(plan.files, 1):
            source_file = Path(item.source)
            target = partial / item.relative
            if progress:
                progress(index, len(plan.files), item.relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            source_hash = sha256(source_file)
            shutil.copy2(source_file, target)
            if sha256(target) != source_hash:
                raise IOError(f"A validação falhou para: {item.relative}")
            manifest.append({"relative": item.relative, "size": item.size, "sha256": source_hash})
        if sum(item["size"] for item in manifest) != plan.total_bytes:
            raise IOError("O total de bytes copiados não corresponde à origem.")
        (partial / "Manifesto-SHA256.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        partial.rename(final)
        report = {"success": True, "source": plan.source, "copy": str(final), "files": len(manifest), "bytes": plan.total_bytes, "source_unchanged": True}
        (final / "Relatorio-tecnico.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return final
    except Exception as exc:
        (partial / "LEIA-ME-COPIA-INCOMPLETA.txt").write_text(f"A cópia não foi validada. O dispositivo original não foi alterado.\n\n{exc}", encoding="utf-8")
        raise
