from pathlib import Path
import subprocess

import pytest
import crivo_dj.downloads as downloads
from crivo_dj.models import Track


def test_frozen_spotdl_uses_its_own_runtime(tmp_path, monkeypatch):
    helper = tmp_path / 'spotdl-runtime' / 'crivo-spotdl-helper'
    helper.parent.mkdir()
    helper.touch()
    monkeypatch.setattr(downloads.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(downloads.sys, '_MEIPASS', str(tmp_path), raising=False)
    assert downloads._spotdl_command() == [str(helper)]


def test_spotdl_error_includes_diagnostic_and_resets_bootloader(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, '_bundled_ffmpeg', lambda: '/test/ffmpeg')
    monkeypatch.setattr(downloads, '_spotdl_command', lambda: ['/test/helper'])
    def failed(command, **kwargs):
        assert kwargs['capture_output']
        assert kwargs['env']['PYINSTALLER_RESET_ENVIRONMENT'] == '1'
        return subprocess.CompletedProcess(command, 1, 'Processing album', 'Missing runtime dependency')
    monkeypatch.setattr(downloads.subprocess, 'run', failed)
    with pytest.raises(RuntimeError, match='Missing runtime dependency'):
        downloads.download_track(Track(source_url='https://open.spotify.com/album/test'), tmp_path)


def test_spotify_album_label():
    track = downloads.resolve_url('https://open.spotify.com/intl-pt/album/test')[0]
    assert track.title == 'Álbum do Spotify'


def test_spotdl_zero_exit_without_audio_is_not_success(tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, '_bundled_ffmpeg', lambda: '/test/ffmpeg')
    monkeypatch.setattr(downloads, '_spotdl_command', lambda: ['/test/helper'])
    monkeypatch.setattr(downloads.subprocess, 'run', lambda command, **kwargs: subprocess.CompletedProcess(command, 0, 'No results found', ''))
    with pytest.raises(RuntimeError, match='No results found'):
        downloads.download_track(Track(source_url='https://open.spotify.com/album/test'), tmp_path)


@pytest.mark.parametrize('diagnostic', ['', 'LookupError: No results found for song'])
def test_download_reports_partial_failure(tmp_path, monkeypatch, diagnostic):
    monkeypatch.setattr(downloads, '_bundled_ffmpeg', lambda: '/test/ffmpeg')
    monkeypatch.setattr(downloads, '_spotdl_command', lambda: ['/test/helper'])
    def completed(command, **kwargs):
        (tmp_path / 'track.mp3').write_bytes(b'audio')
        return subprocess.CompletedProcess(command, 0, diagnostic, '')
    monkeypatch.setattr(downloads.subprocess, 'run', completed)
    track = Track(source_url='https://open.spotify.com/album/test')
    if diagnostic:
        with pytest.raises(RuntimeError, match='Foram salvos 1 arquivo'):
            downloads.download_track(track, tmp_path)
    else:
        assert downloads.download_track(track, tmp_path) == [tmp_path / 'track.mp3']
