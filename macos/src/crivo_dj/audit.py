from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from .models import Track

QUALITY_PROFILES = {
    "Tolerante": {"critical": 96, "review": 128, "preferred": 192},
    "Equilibrado": {"critical": 128, "review": 192, "preferred": 256},
    "Exigente": {"critical": 192, "review": 256, "preferred": 320},
}


@dataclass
class AuditRow:
    title: str
    artist: str
    path: str
    problem: str
    diagnosis: str
    priority: str
    confidence: str
    impact: str
    playlists: str
    format: str
    bitrate: int
    analysis: str


def quality_assessment(track: Track, profile: str = "Equilibrado") -> tuple[str, str]:
    extension = track.path.suffix.lower() if track.path else ""
    if extension in {".wav", ".aif", ".aiff", ".flac"}:
        return "Saudável", "Formato sem perda; bitrate não é usado como julgamento."
    if extension != ".mp3" or not track.bitrate:
        return "Revisar", "Não foi possível confirmar a qualidade apenas pelos dados disponíveis."
    limits = QUALITY_PROFILES.get(profile, QUALITY_PROFILES["Equilibrado"])
    if track.bitrate < limits["critical"]:
        return "Problema", f"MP3 abaixo de {limits['critical']} kbps."
    if track.bitrate < limits["review"]:
        return "Revisar", f"MP3 abaixo de {limits['review']} kbps; escute antes do set."
    if track.bitrate < limits["preferred"]:
        return "Preferência", f"MP3 abaixo da preferência de {limits['preferred']} kbps."
    return "Saudável", "Dentro do padrão escolhido."


def audit_tracks(tracks: list[Track], profile: str = "Equilibrado") -> list[AuditRow]:
    paths = defaultdict(list)
    identities = defaultdict(list)
    for track in tracks:
        if track.path:
            paths[str(track.path).casefold()].append(track)
        identities[(track.artist.casefold().strip(), track.title.casefold().strip())].append(track)
    rows = []
    for track in tracks:
        problems = []
        if not track.path or not track.path.is_file(): problems.append(("Arquivo ausente", "O arquivo físico não foi encontrado", "Bloqueia o uso"))
        missing = [name for name, value in (("título", track.title), ("artista", track.artist), ("gênero", track.genre)) if not value]
        if missing: problems.append(("Dados faltantes", "Sem " + ", ".join(missing), "Pede revisão"))
        quality, detail = quality_assessment(track, profile)
        if quality != "Saudável": problems.append((f"Qualidade: {quality}", detail, "Pode afetar o set" if quality in {"Problema", "Revisar"} else "Preferência"))
        if len(identities[(track.artist.casefold().strip(), track.title.casefold().strip())]) > 1: problems.append(("Duplicata possível", "Mesmo artista e título encontrados mais de uma vez", "Pede comparação"))
        if not problems: problems.append(("Saudável", "Nenhum problema confirmado", "Sem bloqueio conhecido"))
        problem, diagnosis, impact = problems[0]
        priority = "Alta" if problem == "Arquivo ausente" or quality == "Problema" else "Média" if problem != "Saudável" else "Baixa"
        rows.append(AuditRow(track.title, track.artist, str(track.path or ""), problem, diagnosis, priority, "Alta" if problem in {"Arquivo ausente", "Saudável"} else "Média", impact, "; ".join(track.playlists), (track.path.suffix.lstrip(".").upper() if track.path else ""), track.bitrate, track.analysis))
    return rows


def prepare_set(rows: list[AuditRow]) -> dict:
    blocks = [row for row in rows if row.problem in {"Arquivo ausente", "Arquivo inacessível"}]
    review = [row for row in rows if row.priority == "Média" or row.problem.startswith("Qualidade") or row.problem == "Duplicata possível"]
    information = [row for row in rows if row not in blocks and row not in review]
    return {"blocked": blocks, "review": review, "information": information, "ready": not blocks, "limitation": "Esta conferência não substitui a escuta completa nem o teste no equipamento."}
