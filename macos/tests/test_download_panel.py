import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import time
from pathlib import Path
import pytest
from PySide6.QtCore import QSettings, QThreadPool
from PySide6.QtWidgets import QApplication
import crivo_dj.download_panel as ui
from crivo_dj.download_engine import QueueItem, DownloadProblem
from crivo_dj.models import Track


@pytest.fixture
def panel(tmp_path):
    app=QApplication.instance() or QApplication([])
    pool=QThreadPool()
    panel=ui.DownloadPanel(pool,QSettings(str(tmp_path/'settings.ini'),QSettings.IniFormat))
    panel.folder.setText(str(tmp_path/'music'))
    yield panel,app
    panel.cancel.set(); pool.waitForDone(3000); panel.close()


def wait(panel,app):
    end=time.monotonic()+3
    while panel.is_busy and time.monotonic()<end:
        app.processEvents(); time.sleep(.005)
    app.processEvents()
    assert not panel.is_busy


def test_one_failure_does_not_stop_queue_and_retry_skips_success(panel,monkeypatch,tmp_path):
    p,app=panel; calls=[]
    p.items=[QueueItem(Track(title='Bad')),QueueItem(Track(title='Good'))]
    p.refresh()
    def download(item,destination,cancel,report,progress,automatic):
        calls.append(item.track.title)
        if item.track.title=='Bad': raise DownloadProblem('not_found','Não encontrada')
        item.actual_source='SoundCloud'; return [tmp_path/'good.mp3']
    monkeypatch.setattr(ui,'download_item',download)
    p.start_downloads(); assert not p.start.isEnabled(); wait(p,app)
    assert [i.state for i in p.items]==['failed','done']
    assert calls==['Bad','Good']
    p.retry_pending(); wait(p,app)
    assert calls==['Bad','Good','Bad']
    assert p.start.isEnabled()


def test_add_deduplicates_tracks(panel):
    p,app=panel
    songs=[Track(source_url='same',title='A'),Track(source_url='same',title='A')]
    p.links_ready(songs)
    assert len(p.items)==1


def test_pause_keeps_remaining_tracks_available(panel,monkeypatch):
    p,app=panel
    p.items=[QueueItem(Track(title='A')),QueueItem(Track(title='B'))]; p.refresh()
    def download(item,dest,cancel,*args):
        cancel.set(); raise DownloadProblem('cancelled','Pausado')
    monkeypatch.setattr(ui,'download_item',download)
    p.start_downloads(); wait(p,app)
    assert [i.state for i in p.items]==['paused','ready']


def test_queue_restores_pending_and_preserves_completed_files(panel,tmp_path):
    p,app=panel
    audio=tmp_path/'saved.mp3'; audio.write_bytes(b'audio')
    p.items=[QueueItem(Track(title='Saved'),state='done',files=[audio]),QueueItem(Track(title='Pending'),state='failed')]
    p.save_queue()
    restored=ui.DownloadPanel(p.pool,p.settings)
    assert [i.state for i in restored.items]==['done','ready']
    assert restored.items[0].files==[audio]
    restored.close()
