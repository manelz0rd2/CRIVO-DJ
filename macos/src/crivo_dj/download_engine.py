"""Download queue services: bounded retries, source matching and atomic output."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

from .models import Track
from .downloads import _bundled_ffmpeg, _spotdl_command, _entry_track, source_name, validate_url


class DownloadProblem(Exception):
    def __init__(self, code: str, message: str, detail: str = '', retryable: bool = False):
        super().__init__(message)
        self.code, self.detail, self.retryable = code, detail, retryable


@dataclass
class Candidate:
    url: str
    title: str
    artist: str
    duration: float
    source: str
    score: float = 0
    safe: bool = False
    reason: str = ''
    preview: bool = False


@dataclass
class QueueItem:
    track: Track
    state: str = 'ready'
    message: str = 'Pronta para baixar'
    detail: str = ''
    progress: int = 0
    candidates: list[Candidate] = field(default_factory=list)
    chosen: Candidate | None = None
    files: list[Path] = field(default_factory=list)
    actual_source: str = ''


def classify_error(exc: Exception) -> DownloadProblem:
    if isinstance(exc, DownloadProblem):
        return exc
    detail = str(exc)
    text = detail.lower()
    if isinstance(exc, PermissionError) or any(s in text for s in ('permission denied', 'operation not permitted')):
        return DownloadProblem('permission', 'Sem acesso à pasta. Escolha outra pasta de destino.', detail)
    if 'no space left' in text:
        return DownloadProblem('disk', 'O disco está cheio. Libere espaço antes de tentar novamente.', detail)
    if any(s in text for s in ('429', 'too many requests')):
        return DownloadProblem('network', 'A fonte limitou as consultas. Aguarde um pouco e tente novamente.', detail, True)
    if isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)) or any(s in text for s in ('timed out', 'timeout', 'connection reset', 'connection refused', 'temporary failure', 'failed to resolve', 'nodename nor servname', 'network is unreachable', 'remote end closed', 'http error 500', 'http error 502', 'http error 503', 'http error 504')):
        return DownloadProblem('network', 'A conexão com a fonte falhou. Você pode tentar novamente.', detail, True)
    if any(s in text for s in ('sign in', 'login', 'private video', 'members-only', '403', 'age-restricted')):
        return DownloadProblem('restricted', 'Esta fonte exige acesso ou bloqueou o download. Tentaremos outra fonte disponível.', detail)
    if any(s in text for s in ('not available', 'unavailable', 'not found', 'no results')):
        return DownloadProblem('unavailable', 'O áudio não está disponível nesta fonte.', detail)
    return DownloadProblem('unknown', 'Não foi possível concluir esta faixa. Veja os detalhes ou tente novamente.', detail)


def check_cancel(cancel: threading.Event):
    if cancel.is_set():
        raise DownloadProblem('cancelled', 'Pausado. Continue quando quiser.')


def retry(operation: Callable, cancel: threading.Event, report: Callable[[str], None], attempts: int = 3):
    for attempt in range(attempts):
        check_cancel(cancel)
        try:
            return operation()
        except Exception as exc:
            error = classify_error(exc)
            if cancel.is_set():
                check_cancel(cancel)
            if not error.retryable or attempt + 1 == attempts:
                raise error from exc
            delay = (2, 5)[min(attempt, 1)]
            report(f'Conexão instável · nova tentativa {attempt + 2}/{attempts} em {delay}s')
            if cancel.wait(delay):
                check_cancel(cancel)


def _run_helper(args: list[str], cancel: threading.Event, timeout: int = 120) -> str:
    env = os.environ.copy()
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    env['NO_COLOR'] = '1'
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(_spotdl_command() + args, stdout=log, stderr=subprocess.STDOUT, env=env)
        start = time.monotonic()
        try:
            while process.poll() is None:
                check_cancel(cancel)
                if time.monotonic() - start > timeout:
                    raise TimeoutError('O Spotify demorou mais de 120 segundos para responder.')
                cancel.wait(.15)
            log.seek(0)
            output = log.read().decode('utf-8', 'replace')
            if process.returncode:
                raise RuntimeError(output[-12000:])
            return output
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def _options() -> dict:
    # Keep provider caches off: no hidden writes or stale extractor responses.
    options = dict(quiet=True, no_warnings=True, noprogress=True, cachedir=False, socket_timeout=20, retries=0, extractor_retries=0)
    ffmpeg = Path(_bundled_ffmpeg())
    deno = ffmpeg.parent / 'deno'
    if not deno.exists() and not getattr(sys, 'frozen', False):
        deno = Path(__file__).resolve().parents[2] / 'vendor' / 'deno'
    if deno.exists():
        options['js_runtimes'] = {'deno': {'path': str(deno)}}
    return options


def resolve_tracks(url: str, cancel: threading.Event, report: Callable[[str], None]) -> list[Track]:
    url = validate_url(url)
    if source_name(url) == 'Spotify':
        def load():
            report('Lendo as faixas do Spotify…')
            with tempfile.TemporaryDirectory(prefix='crivo-metadata-') as folder:
                target = Path(folder) / 'tracks.spotdl'
                output = _run_helper(['save', url, '--save-file', str(target), '--ffmpeg', _bundled_ffmpeg()], cancel)
                if not target.is_file():
                    raise DownloadProblem('metadata', 'O Spotify não retornou as faixas. Confira se o link é público.', output)
                records = json.loads(target.read_text())
                tracks = []
                for record in records:
                    tracks.append(Track(source_url=record['url'], title=record['name'], artist=record.get('artist') or ', '.join(record.get('artists', [])), album=record.get('album_name') or '', duration=float(record.get('duration') or 0), artwork_url=record.get('cover_url') or '', source='Spotify'))
                if not tracks:
                    raise DownloadProblem('empty', 'Este link não retornou nenhuma faixa pública.')
                return tracks
        return retry(load, cancel, report, attempts=2)
    from yt_dlp import YoutubeDL
    def load_direct():
        report('Lendo título, artista e duração…')
        with YoutubeDL({**_options(), 'extract_flat': 'in_playlist', 'skip_download': True}) as ydl:
            data = ydl.extract_info(url, download=False)
        if not data:
            raise DownloadProblem('empty', 'O link não retornou nenhum áudio disponível.')
        entries = data.get('entries')
        tracks = [_entry_track(entry, url) for entry in entries if entry] if entries is not None else [_entry_track(data, url)]
        check_cancel(cancel)
        return tracks
    return retry(load_direct, cancel, report)


def _words(value: str) -> set[str]:
    value = ''.join(c for c in unicodedata.normalize('NFKD', value.casefold()) if not unicodedata.combining(c))
    return set(re.findall(r'[a-z0-9]+', value))


VERSION_WORDS = {'remix', 'extended', 'live', 'acoustic', 'instrumental', 'cover', 'edit', 'radio', 'sped', 'slowed', 'nightcore', 'karaoke', 'bootleg', 'remaster', 'remastered', 'tour', 'version'}
NOISE = {'official', 'audio', 'video', 'lyrics', 'lyric', 'hd', 'hq', 'visualizer', 'feat', 'ft', 'the', 'a', 'and'}


def rank_candidate(track: Track, candidate: Candidate) -> Candidate:
    expected = _words(track.title) - NOISE
    title = _words(candidate.title) - NOISE
    context = title | _words(candidate.artist)
    artist = _words(track.artist) - NOISE
    coverage = len(expected & title) / max(1, len(expected))
    artist_coverage = len(artist & context) / max(1, len(artist))
    version_ok = (expected & VERSION_WORDS) == (title & VERSION_WORDS)
    # Named versions (e.g. Pearly Drops, MILITIA TOUR) must match all their words.
    title_ok = expected <= title
    duration_ok = bool(track.duration and candidate.duration and abs(track.duration - candidate.duration) <= max(6, track.duration * .04))
    candidate.score = round(coverage * 55 + artist_coverage * 25 + (20 if duration_ok else 0))
    candidate.safe = title_ok and artist_coverage >= .8 and version_ok and duration_ok
    candidate.preview = bool(track.duration > 60 and 0 < candidate.duration <= 40 and candidate.duration < track.duration * .45)
    if candidate.preview:
        candidate.safe = False
        candidate.reason = f'Prévia de {int(candidate.duration)}s · não é a faixa completa'
    elif candidate.safe:
        candidate.reason = 'Título, artista, versão e duração compatíveis'
    elif not version_ok or not title_ok:
        candidate.reason = 'O título ou a versão diferem da faixa pedida'
    elif artist_coverage < .8:
        candidate.reason = 'Não foi possível confirmar o artista'
    elif not track.duration or not candidate.duration:
        candidate.reason = 'Duração indisponível para comparação'
    else:
        candidate.reason = 'A duração difere da faixa pedida'
    return candidate


def search_source(track: Track, provider: str, cancel: threading.Event, report: Callable) -> list[Candidate]:
    from yt_dlp import YoutubeDL
    query = f'{track.artist} {track.title}'.strip()
    prefix = 'ytsearch6' if provider == 'YouTube' else 'scsearch6'
    def search():
        report(f'Buscando a mesma versão no {provider}…')
        with YoutubeDL({**_options(), 'extract_flat': True, 'skip_download': True}) as ydl:
            result = ydl.extract_info(f'{prefix}:{query}', download=False)
        check_cancel(cancel)
        found = []
        for row in (result or {}).get('entries') or []:
            if not row:
                continue
            url = row.get('webpage_url') or row.get('url') or ''
            if provider == 'YouTube' and not url.startswith('http'):
                url = 'https://www.youtube.com/watch?v=' + str(row.get('id') or url)
            if not url.startswith('http'):
                continue
            found.append(rank_candidate(track, Candidate(url, row.get('title') or '', row.get('artist') or row.get('uploader') or row.get('channel') or '', float(row.get('duration') or 0), provider)))
        return sorted(found, key=lambda c: (c.safe, c.score), reverse=True)
    return retry(search, cancel, report, attempts=2)


def resolve_spotify_source(track: Track, cancel: threading.Event, report: Callable) -> str:
    """Ask spotDL for its best source before falling back to broad searches.

    Spotify metadata can be perfectly readable while the generic YouTube query
    misses an obscure release. spotDL already resolves the same track against
    its supported providers, so use that result first and still validate the
    downloaded duration before publishing anything.
    """
    report('Procurando uma fonte correspondente pelo Spotify…')
    output = _run_helper([
        'url', track.source_url,
        '--audio', 'youtube-music', 'youtube', 'soundcloud', 'bandcamp',
        '--headless', '--threads', '1', '--print-errors',
        '--ffmpeg', _bundled_ffmpeg(),
    ], cancel, timeout=180)
    urls = [line.strip() for line in output.splitlines() if line.strip().startswith(('http://', 'https://'))]
    urls = [url for url in urls if 'spotify.com/' not in url.lower()]
    if not urls:
        raise DownloadProblem('source', 'O Spotify encontrou os dados da track, mas nenhuma fonte de áudio correspondente.', output)
    return urls[-1]


def _target_path(track: Track, destination: Path, url: str) -> Path:
    name = re.sub(r'[/\\:\x00-\x1f]', '-', f'{track.artist} - {track.title}'.strip(' -'))[:160].strip(' .') or 'Faixa'
    # Source ID keeps different tracks with identical names separate.
    identity = hashlib.sha256((track.source_url or url).encode()).hexdigest()[:8]
    return destination / f'{name} [{identity}].mp3'


def fetch_audio(track: Track, url: str, destination: Path, cancel: threading.Event, report: Callable, progress: Callable, verify_duration: bool = False, embed_metadata: bool = True, embed_artwork: bool = True) -> Path:
    from yt_dlp import YoutubeDL
    from mutagen import File
    from mutagen.id3 import ID3, TIT2, TPE1, TALB, ID3NoHeaderError
    destination.mkdir(parents=True, exist_ok=True)
    target = _target_path(track, destination, url)
    if target.is_file():
        audio = File(target)
        if audio and audio.info.length > 0:
            report('Já está na pasta · arquivo preservado')
            return target
        raise DownloadProblem('existing', 'Já existe um arquivo inválido com esse nome. Renomeie-o antes de tentar novamente.', str(target))
    def download():
        with tempfile.TemporaryDirectory(prefix='.crivo-', dir=destination) as folder:
            temporary = Path(folder)
            def hook(data):
                check_cancel(cancel)
                if data.get('status') == 'downloading':
                    total = data.get('total_bytes') or data.get('total_bytes_estimate') or 0
                    progress(min(90, int(data.get('downloaded_bytes', 0) * 90 / total)) if total else 0)
                elif data.get('status') == 'finished':
                    report('Convertendo e verificando o áudio…')
                    progress(92)
            options = {**_options(), 'format': 'bestaudio/best', 'outtmpl': str(temporary / 'audio.%(ext)s'), 'noplaylist': True, 'ffmpeg_location': _bundled_ffmpeg(), 'progress_hooks': [hook], 'postprocessor_hooks': [lambda _: check_cancel(cancel)], 'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '320'}]}
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=True)
            check_cancel(cancel)
            path = temporary / 'audio.mp3'
            audio = File(path) if path.is_file() else None
            if not audio or audio.info.length <= 0:
                raise DownloadProblem('empty', 'A fonte não entregou um áudio válido. Tentaremos outra.')
            if verify_duration and track.duration and abs(audio.info.length - track.duration) > max(6, track.duration * .04):
                raise DownloadProblem('empty', 'O áudio entregue tem duração diferente da faixa pedida. Tentaremos outra fonte.')
            # Metadata is applied only after the correct source was selected.
            try:
                tags = ID3(path)
            except ID3NoHeaderError:
                tags = ID3()
            if embed_metadata:
                tags.add(TIT2(encoding=3, text=track.title))
                if track.artist: tags.add(TPE1(encoding=3, text=track.artist))
                if track.album: tags.add(TALB(encoding=3, text=track.album))
            if embed_artwork and track.artwork_url:
                try:
                    from urllib.request import Request, urlopen
                    from mutagen.id3 import APIC
                    request = Request(track.artwork_url, headers={"User-Agent": "CRIVO DJ"})
                    with urlopen(request, timeout=15) as response:
                        image = response.read(12 * 1024 * 1024)
                        mime = response.headers.get_content_type() or "image/jpeg"
                    if image: tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=image))
                except Exception:
                    report("Capa não pôde ser incluída; o áudio foi preservado.")
            tags.save(path)
            check_cancel(cancel)
            # Atomic exclusive publication: never overwrite an existing song.
            try:
                os.link(path, target)
            except FileExistsError:
                raise DownloadProblem('existing', 'Outro download já criou este arquivo. O arquivo existente foi preservado.', str(target))
            except OSError as exc:
                # Some removable filesystems do not support hard links.
                if exc.errno not in (1, 18, 45, 95):
                    raise
                stream = target.open('xb')
                try:
                    with stream, path.open('rb') as source:
                        shutil.copyfileobj(source, stream)
                except BaseException:
                    target.unlink(missing_ok=True)
                    raise
            return target
    return retry(download, cancel, report)


def download_item(item: QueueItem, destination: Path, cancel: threading.Event, report: Callable, progress: Callable, automatic: bool = True, embed_metadata: bool = True, embed_artwork: bool = True) -> list[Path]:
    check_cancel(cancel)
    track = item.track
    errors = []
    seen = set()
    def attempt(url, provider, verify_duration=False):
        seen.add(url)
        report(f'Baixando do {provider}…')
        try:
            result = fetch_audio(track, url, destination, cancel, report, progress, verify_duration, embed_metadata, embed_artwork)
            item.actual_source = provider
            return [result]
        except Exception as exc:
            error = classify_error(exc)
            if error.code in {'permission', 'disk', 'cancelled', 'existing'}:
                raise error
            errors.append(f'{provider}: {error.detail or error}')
            return None
    if item.chosen:
        if item.chosen.preview:
            raise DownloadProblem('preview', 'Esta fonte oferece apenas uma prévia. Escolha uma versão completa.')
        files = attempt(item.chosen.url, item.chosen.source)
        if files:
            return files
        raise DownloadProblem('source', 'A fonte escolhida não pôde ser baixada. Revise outra opção.', '\n'.join(errors))
    if track.source != 'Spotify':
        files = attempt(track.source_url, track.source)
        if files:
            return files
    elif not automatic:
        raise DownloadProblem('disabled', 'Ative a busca automática para localizar o áudio desta faixa do Spotify.')
    if not automatic:
        raise DownloadProblem('source', 'Não foi possível baixar desta fonte. Ative a busca automática para tentar outras.', '\n'.join(errors))
    item.candidates = []
    search_failed = False
    if track.source == 'Spotify' and 'open.spotify.com/' in track.source_url:
        try:
            source_url = resolve_spotify_source(track, cancel, report)
            files = attempt(source_url, 'Spotify → fonte correspondente', True)
            if files:
                return files
        except Exception as exc:
            error = classify_error(exc)
            if error.code == 'cancelled':
                raise
            errors.append(f'Spotify: {error.detail or error}')
    for provider in ('YouTube', 'SoundCloud'):
        check_cancel(cancel)
        try:
            candidates = search_source(track, provider, cancel, report)
        except Exception as exc:
            error = classify_error(exc)
            if error.code == 'cancelled':
                raise
            search_failed = True
            errors.append(f'{provider}: {error.detail or error}')
            continue
        candidates = [candidate for candidate in candidates if candidate.score >= 55]
        item.candidates.extend(candidates)
        for candidate in [c for c in candidates if c.safe and c.url not in seen][:2]:
            files = attempt(candidate.url, candidate.source, True)
            if files:
                return files
    item.candidates.sort(key=lambda c: (c.safe, c.score), reverse=True)
    if item.candidates and all(candidate.preview for candidate in item.candidates):
        raise DownloadProblem('not_found', 'Encontramos apenas prévias. Nenhuma versão completa foi localizada.', '\n'.join(errors))
    if item.candidates:
        raise DownloadProblem('review', 'Nenhuma fonte compatível pôde ser baixada. Revise as alternativas encontradas.', '\n'.join(errors))
    if search_failed:
        raise DownloadProblem('network', 'Não foi possível consultar todas as fontes. Tente novamente mais tarde.', '\n'.join(errors), True)
    raise DownloadProblem('not_found', 'Não encontramos essa versão no YouTube nem no SoundCloud. Você pode tentar novamente mais tarde.', '\n'.join(errors))
