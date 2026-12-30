import json
import threading
from pathlib import Path
import pytest

import crivo_dj.download_engine as e
from crivo_dj.models import Track
from crivo_dj.downloads import validate_url


class FastCancel:
    def is_set(self): return False
    def wait(self, delay): return False


def track(title='GHOST', duration=111):
    return Track(title=title, artist='KROY', duration=duration, source='Spotify', source_url='https://open.spotify.com/track/test')


@pytest.mark.parametrize('title,artist,seconds,safe', [
    ('KROY - GHOST (Official Audio)', 'KROY', 112, True),
    ('GHOST', 'Other Artist', 111, False),
    ('KROY - GHOST live', 'KROY', 111, False),
    ('KROY - GHOST', 'KROY', 200, False),
    ('KROY - GHOST', 'KROY', 0, False),
    ('KROY - GHOST REMIX', 'KROY', 111, False),
])
def test_matching_does_not_silently_substitute_versions(title, artist, seconds, safe):
    candidate = e.Candidate('https://youtube.com/watch?v=test', title, artist, seconds, 'YouTube')
    assert e.rank_candidate(track(), candidate).safe is safe


def test_named_version_requires_named_version():
    t = track('GHOST - MILITIA TOUR EXTENDED VERSION', 172)
    other = e.Candidate('url', 'KROY GHOST Extended Version', 'KROY', 172, 'YouTube')
    exact = e.Candidate('url', 'KROY GHOST MILITIA TOUR EXTENDED VERSION', 'KROY', 172, 'YouTube')
    assert not e.rank_candidate(t, other).safe
    assert e.rank_candidate(t, exact).safe


def test_transient_errors_retry_and_return_success():
    calls=[]; messages=[]
    def operation():
        calls.append(1)
        if len(calls)<3: raise TimeoutError('timeout')
        return 42
    assert e.retry(operation, FastCancel(), messages.append)==42
    assert len(calls)==3 and len(messages)==2


def test_permanent_error_does_not_retry():
    calls=[]
    def operation(): calls.append(1); raise PermissionError('permission denied')
    with pytest.raises(e.DownloadProblem) as error: e.retry(operation, FastCancel(), lambda _: None)
    assert error.value.code=='permission' and len(calls)==1


def test_cancel_prevents_new_request():
    cancel=threading.Event(); cancel.set()
    with pytest.raises(e.DownloadProblem) as error:
        e.retry(lambda: pytest.fail('should not call'), cancel, lambda _: None)
    assert error.value.code=='cancelled'


def test_soundcloud_fallback_after_youtube_failure(monkeypatch,tmp_path):
    searches=[]; downloads=[]
    def search(t, provider, *_):
        searches.append(provider)
        return [e.Candidate(provider,'KROY GHOST','KROY',111,provider,100,True)]
    def fetch(t,url,*_):
        downloads.append(url)
        if url=='YouTube': raise RuntimeError('Video unavailable')
        return tmp_path/'song.mp3'
    monkeypatch.setattr(e,'search_source',search); monkeypatch.setattr(e,'fetch_audio',fetch)
    item=e.QueueItem(track())
    assert e.download_item(item,tmp_path,threading.Event(),lambda _:None,lambda _:None)==[tmp_path/'song.mp3']
    assert searches==['YouTube','SoundCloud'] and downloads==['YouTube','SoundCloud']
    assert item.actual_source=='SoundCloud'


def test_uncertain_matches_require_review(monkeypatch,tmp_path):
    monkeypatch.setattr(e,'search_source',lambda t,p,*_: [e.Candidate('url','GHOST remix','Other',222,p,60,False)])
    monkeypatch.setattr(e,'fetch_audio',lambda *_: pytest.fail('uncertain result must not download'))
    item=e.QueueItem(track())
    with pytest.raises(e.DownloadProblem) as error: e.download_item(item,tmp_path,threading.Event(),lambda _:None,lambda _:None)
    assert error.value.code=='review' and len(item.candidates)==2


def test_explicit_review_choice_is_used(monkeypatch,tmp_path):
    item=e.QueueItem(track(),chosen=e.Candidate('chosen','Alternative','Other',222,'SoundCloud'))
    monkeypatch.setattr(e,'fetch_audio',lambda t,url,*_: tmp_path/url)
    monkeypatch.setattr(e,'search_source',lambda *_:pytest.fail('user choice should be honored'))
    assert e.download_item(item,tmp_path,threading.Event(),lambda _:None,lambda _:None)==[tmp_path/'chosen']


def test_spotify_album_expands_before_download(monkeypatch):
    def helper(args,*_):
        assert args[args.index('--ffmpeg') + 1]
        Path(args[args.index('--save-file')+1]).write_text(json.dumps([{'url':'https://open.spotify.com/track/1','name':'One','artist':'Artist','duration':120},{'url':'https://open.spotify.com/track/2','name':'Two','artist':'Artist','duration':150}]))
        return ''
    monkeypatch.setattr(e,'_run_helper',helper)
    items=e.resolve_tracks('https://open.spotify.com/album/test',threading.Event(),lambda _:None)
    assert [t.title for t in items]==['One','Two']
    assert [t.duration for t in items]==[120,150]


def test_spotify_uses_spotdl_resolved_source_before_broad_search(monkeypatch,tmp_path):
    source = 'https://open.spotify.com/track/5Mbm3BiMZSdXmcIZJaJc4V'
    t = Track(title='Eyvah Eyvah', artist='BIENSÜRE', duration=231, source='Spotify', source_url=source)
    monkeypatch.setattr(e, '_run_helper', lambda args, *_: 'Processing query\nhttps://music.youtube.com/watch?v=resolved\n')
    monkeypatch.setattr(e, 'fetch_audio', lambda *_: tmp_path / 'eyvah.mp3')
    monkeypatch.setattr(e, 'search_source', lambda *_: pytest.fail('spotDL source should be attempted first'))
    item = e.QueueItem(t)
    files = e.download_item(item, tmp_path, threading.Event(), lambda _: None, lambda _: None)
    assert files == [tmp_path / 'eyvah.mp3']
    assert item.actual_source == 'Spotify → fonte correspondente'


def test_reject_lookalike_host():
    with pytest.raises(ValueError): validate_url('https://youtube.com.attacker.test/watch?v=1')


def test_preview_is_not_automatic():
    candidate=e.rank_candidate(track(duration=172),e.Candidate('url','KROY GHOST','KROY',30,'SoundCloud'))
    assert candidate.preview and not candidate.safe
    assert 'Prévia' in candidate.reason


def test_download_rejects_short_stream_even_if_search_said_full(monkeypatch,tmp_path):
    from types import SimpleNamespace
    import yt_dlp, mutagen
    class FakeYDL:
        def __init__(self,options): self.options=options
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def extract_info(self,*args,**kwargs):
            Path(self.options['outtmpl'].replace('%(ext)s','mp3')).write_bytes(b'fake')
            return {}
    monkeypatch.setattr(yt_dlp,'YoutubeDL',FakeYDL)
    monkeypatch.setattr(mutagen,'File',lambda _:SimpleNamespace(info=SimpleNamespace(length=30)))
    monkeypatch.setattr(e,'_options',lambda:{})
    monkeypatch.setattr(e,'_bundled_ffmpeg',lambda:'/test/ffmpeg')
    with pytest.raises(e.DownloadProblem,match='duração diferente'):
        e.fetch_audio(track(), 'url', tmp_path,threading.Event(),lambda _:None,lambda _:None,True)
    assert not list(tmp_path.glob('*.mp3'))
    assert not list(tmp_path.glob('.crivo-*'))
