from __future__ import annotations

from pathlib import Path
import threading
import json
import inspect

from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, Signal, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox,
    QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .download_engine import QueueItem, classify_error, resolve_tracks, download_item, check_cancel
from .models import Track
from .track_state import TrackRegistry


class Signals(QObject):
    event = Signal(object)
    done = Signal(object)


class Job(QRunnable):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.signals = Signals()

    def run(self):
        try:
            result = self.action(self.signals.event.emit)
        except Exception as exc:
            result = classify_error(exc)
        self.signals.done.emit(result)


def button(label, action, primary=False):
    control = QPushButton(label)
    if primary:
        control.setObjectName('primary')
    control.clicked.connect(action)
    return control


def label(text, name=''):
    control = QLabel(text)
    control.setObjectName(name)
    control.setWordWrap(True)
    return control


def duration(seconds):
    return f'{int(seconds // 60)}:{int(seconds % 60):02d}' if seconds else '—'


class DownloadPanel(QWidget):
    downloaded = Signal(str)
    def __init__(self, pool, settings=None):
        super().__init__()
        self.pool = pool
        self.settings = settings or QSettings('MANELZ0RD', 'CRIVO DJ')
        self.items: list[QueueItem] = []
        self.is_busy = False
        self.cancel = threading.Event()
        self.job = None
        self.registry = TrackRegistry()
        self.setAcceptDrops(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(16)
        heading = QHBoxLayout()
        titles = QVBoxLayout()
        titles.addWidget(label('BAIXAR TRACKS', 'title'))
        titles.addWidget(label('Cole uma track, álbum ou playlist. O CRIVO separa a fila e mostra o resultado de cada faixa.', 'hint'))
        heading.addLayout(titles, 1)
        self.counter = label('0 FAIXAS', 'badge')
        heading.addWidget(self.counter)
        layout.addLayout(heading)

        card = QFrame(); card.setObjectName('card')
        inputs = QVBoxLayout(card); inputs.setContentsMargins(18, 16, 18, 16); inputs.setSpacing(12)
        row = QHBoxLayout()
        self.url = QLineEdit(); self.url.setPlaceholderText('Cole o link da track, álbum ou playlist')
        self.url.returnPressed.connect(self.add_link)
        self.add = button('ADICIONAR', self.add_link, True)
        row.addWidget(self.url, 1); row.addWidget(self.add)
        inputs.addLayout(row)
        destination = QHBoxLayout()
        destination.addWidget(label('SALVAR EM', 'eyebrow'))
        self.folder = QLineEdit(self.settings.value('download_folder', str(Path.home() / 'Music' / 'CRIVO DJ')))
        self.choose = button('ESCOLHER PASTA', self.choose_folder)
        destination.addWidget(self.folder, 1); destination.addWidget(self.choose)
        inputs.addLayout(destination)
        settings_row = QHBoxLayout()
        self.settings_button = button('CONFIGURAÇÕES', self.show_settings)
        settings_row.addStretch(); settings_row.addWidget(self.settings_button); inputs.addLayout(settings_row)
        self.automatic = QCheckBox('Buscar alternativas automaticamente no YouTube e SoundCloud')
        self.automatic.setChecked(str(self.settings.value('automatic_sources', 'true')).lower() == 'true')
        inputs.addWidget(self.automatic)
        inputs.addWidget(label('A escolha automática compara artista, título, versão e duração. Resultados incertos ficam para sua revisão.', 'hint'))
        layout.addWidget(card)

        self.summary = label('Adicione um link para começar. Você também pode arrastá-lo para esta janela.', 'summary')
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(['FAIXA', 'ARTISTA', 'DURAÇÃO', 'FONTE', 'ANDAMENTO', 'NO CRIVO'])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 155); self.table.setColumnWidth(2, 80); self.table.setColumnWidth(3, 110)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().hide(); self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.setShowGrid(False); self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self.show_selection)
        self.table.itemDoubleClicked.connect(lambda _: self.review_selected())
        layout.addWidget(self.table, 1)

        detail = QFrame(); detail.setObjectName('card')
        details = QHBoxLayout(detail); details.setContentsMargins(16, 12, 16, 12)
        self.selection_message = label('Selecione uma faixa para ver o resultado ou revisar fontes.', 'hint')
        details.addWidget(self.selection_message, 1)
        self.review = button('REVISAR FONTES', self.review_selected)
        self.diagnostics = button('VER DETALHES', self.show_details)
        details.addWidget(self.review); details.addWidget(self.diagnostics)
        layout.addWidget(detail)
        self.progress = QProgressBar(); self.progress.setRange(0, 100); self.progress.setValue(0); self.progress.setTextVisible(False); self.progress.setFixedHeight(6)
        layout.addWidget(self.progress)
        actions = QHBoxLayout()
        self.remove = button('REMOVER', self.remove_selected)
        self.open_folder = button('ABRIR PASTA', self.reveal_folder)
        self.retry_button = button('TENTAR PENDENTES', self.retry_pending)
        self.pause = button('PAUSAR', self.pause_downloads)
        self.start = button('INICIAR DOWNLOAD', self.start_downloads, True)
        for widget in (self.remove, self.open_folder): actions.addWidget(widget)
        actions.addStretch()
        for widget in (self.retry_button, self.pause, self.start): actions.addWidget(widget)
        layout.addLayout(actions)
        self.set_busy(False)
        self.restore_queue()

    def save_queue(self):
        rows = []
        for item in self.items:
            rows.append({'track': {key: getattr(item.track, key) for key in ('source_url', 'title', 'artist', 'album', 'duration', 'source')},
                         'files': [str(path) for path in item.files], 'done': item.state == 'done', 'source': item.actual_source})
        self.settings.setValue('queue_v2', json.dumps(rows, ensure_ascii=False))
        self.settings.sync()

    def restore_queue(self):
        try:
            records = json.loads(self.settings.value('queue_v2', '[]'))
            for record in records:
                track = Track(**record['track'])
                files = [Path(path) for path in record.get('files', [])]
                done = bool(record.get('done') and files and all(path.is_file() for path in files))
                self.items.append(QueueItem(track, state='done' if done else 'ready',
                    message='Já salva na pasta' if done else 'Pendente da sessão anterior',
                    files=files if done else [], actual_source=record.get('source', '') if done else ''))
            self.refresh()
            if self.items:
                self.summary.setText('Fila restaurada. As faixas já salvas não serão baixadas novamente.')
        except (ValueError, TypeError, KeyError, OSError):
            self.items = []

    def set_busy(self, busy):
        self.is_busy = busy
        for control in (self.url, self.add, self.folder, self.choose, self.automatic, self.remove, self.retry_button, self.start):
            control.setEnabled(not busy)
        self.pause.setEnabled(busy)
        self.show_selection()

    def choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Onde salvar suas músicas?', self.folder.text())
        if path:
            self.folder.setText(path)
            self.settings.setValue('download_folder', str(Path(path).expanduser().resolve()))
            self.settings.sync()

    def reveal_folder(self):
        path = Path(self.folder.text()).expanduser()
        if path.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.summary.setText('A pasta será criada ao iniciar o primeiro download.')

    def _submit(self, action, callback):
        self.cancel = threading.Event()
        self.set_busy(True)
        self.job = Job(action)
        self.job.signals.event.connect(self.on_event)
        self.job.signals.done.connect(callback)
        self.pool.start(self.job)

    def add_link(self):
        if self.is_busy or not self.url.text().strip():
            return
        text = self.url.text().strip()
        self.summary.setText('Lendo o link. Álbuns e playlists serão separados em faixas…')
        self.progress.setRange(0, 0)
        def action(emit):
            return resolve_tracks(text, self.cancel, lambda message: emit(('message', message)))
        self._submit(action, self.links_ready)

    def links_ready(self, result):
        self.progress.setRange(0, 100); self.progress.setValue(0)
        self.set_busy(False)
        if isinstance(result, Exception):
            self.show_problem(result)
            return
        urls = {item.track.source_url for item in self.items}
        added = 0
        for track in result:
            if track.source_url not in urls:
                self.items.append(QueueItem(track)); urls.add(track.source_url); added += 1
        self.url.clear()
        self.refresh()
        self.save_queue()
        self.summary.setText(f'{added} faixa(s) adicionada(s). Nenhum download foi iniciado.' if added else 'Essas faixas já estão na fila.')

    def refresh(self):
        selected = self.table.currentRow()
        self.table.setRowCount(len(self.items))
        for row in range(len(self.items)):
            self.paint_row(row)
        self.counter.setText(f'{len(self.items)} FAIXA' + ('S' if len(self.items) != 1 else ''))
        if selected >= 0 and selected < len(self.items): self.table.selectRow(selected)
        self.show_selection()

    def paint_row(self, row):
        item = self.items[row]
        status = item.message
        if item.state == 'running' and item.progress:
            status = f'{item.progress}% · {status}'
        known = self.registry.state(item.track)['label']
        values = [item.track.title, item.track.artist or 'Artista não informado', duration(item.track.duration), item.actual_source or item.track.source, status, known]
        for column, value in enumerate(values):
            cell = QTableWidgetItem(value)
            cell.setToolTip(value)
            if column == 4:
                cell.setForeground(QColor({'done': '#7de4bd', 'review': '#f1c57a', 'failed': '#f5a6a6', 'running': '#8fbbff'}.get(item.state, '#b2bacb')))
            self.table.setItem(row, column, cell)

    def selected(self):
        row = self.table.currentRow()
        return self.items[row] if 0 <= row < len(self.items) else None

    def show_selection(self):
        item = self.selected()
        self.selection_message.setText(item.message if item else 'Selecione uma faixa para ver o resultado ou revisar fontes.')
        self.review.setEnabled(bool(item and item.candidates and item.state != 'done' and not self.is_busy))
        self.diagnostics.setEnabled(bool(item and (item.detail or item.files)))

    def remove_selected(self):
        if self.is_busy: return
        row = self.table.currentRow()
        if 0 <= row < len(self.items):
            self.items.pop(row); self.refresh(); self.save_queue()

    def show_details(self):
        item = self.selected()
        if not item: return
        box = QMessageBox(self)
        box.setWindowTitle('Detalhes da faixa')
        box.setText(item.track.title)
        box.setInformativeText(item.message)
        box.setDetailedText(item.detail or '\n'.join(map(str, item.files)))
        box.exec()

    def show_problem(self, problem):
        problem = classify_error(problem)
        self.summary.setText(str(problem))
        if problem.code == 'cancelled': return
        box = QMessageBox(self); box.setIcon(QMessageBox.Warning)
        box.setWindowTitle('Não foi possível ler o link')
        box.setText(str(problem)); box.setInformativeText('A fila atual foi preservada. Você pode corrigir o link ou tentar novamente.')
        if problem.detail: box.setDetailedText(problem.detail)
        box.exec()

    def on_event(self, event):
        kind = event[0]
        if kind == 'message':
            self.summary.setText(event[1]); return
        _, row, state, message, percent, detail = event
        item = self.items[row]
        item.state, item.message, item.progress = state, message, percent
        if detail: item.detail = detail
        self.paint_row(row)
        if state in {'done', 'failed', 'review', 'paused'}:
            self.save_queue()
        self.show_selection()
        count = sum(item.state == 'done' for item in self.items)
        self.progress.setValue(int(count / max(1, len(self.items)) * 100))
        self.summary.setText(f'{count}/{len(self.items)} concluída(s) · {message}')

    def retry_pending(self):
        self.start_downloads(retry=True)

    def start_downloads(self, checked=False, retry=False):
        if self.is_busy: return
        eligible = {'ready', 'paused', 'failed', 'review'} if retry else {'ready', 'paused'}
        batch = [(i, item) for i, item in enumerate(self.items) if item.state in eligible]
        if not batch:
            self.summary.setText('Nenhuma faixa nova. Use “Tentar pendentes” ou adicione outro link.'); return
        if not self.folder.text().strip():
            self.summary.setText('Escolha uma pasta para salvar suas músicas.'); return
        destination = Path(self.folder.text()).expanduser().resolve()
        automatic = self.automatic.isChecked()
        self.settings.setValue('download_folder', str(destination))
        self.settings.setValue('automatic_sources', 'true' if automatic else 'false')
        self.progress.setRange(0, 100)
        def action(emit):
            for row, item in batch:
                if self.cancel.is_set(): break
                item.detail = ''; item.progress = 0
                def report(message, row=row):
                    emit(('row', row, 'running', message, 0, ''))
                last_progress = [-1]
                def progress(value, row=row):
                    if value != last_progress[0]:
                        last_progress[0] = value
                        emit(('row', row, 'running', 'Baixando e preparando o áudio', value, ''))
                try:
                    if len(inspect.signature(download_item).parameters) >= 8:
                        files = download_item(item, destination, self.cancel, report, progress, automatic,
                            str(self.settings.value('embed_metadata', 'true')).lower() == 'true',
                            str(self.settings.value('embed_artwork', 'true')).lower() == 'true')
                    else:
                        files = download_item(item, destination, self.cancel, report, progress, automatic)
                    item.files = files
                    if files:
                        item.track.path = files[0]
                        self.registry.register(item.track, 'Downloaded')
                    emit(('row', row, 'done', f'Salva · {item.actual_source}', 100, '\n'.join(map(str, files))))
                except Exception as exc:
                    error = classify_error(exc)
                    state = 'paused' if error.code == 'cancelled' else ('review' if error.code == 'review' else 'failed')
                    emit(('row', row, state, str(error), 0, error.detail))
                    if error.code == 'cancelled': break
            return str(destination)
        self._submit(action, self.batch_finished)

    def batch_finished(self, result):
        self.set_busy(False)
        if isinstance(result, Exception):
            self.summary.setText(str(classify_error(result))); return
        done = sum(item.state == 'done' for item in self.items)
        review = sum(item.state == 'review' for item in self.items)
        failed = sum(item.state == 'failed' for item in self.items)
        paused = self.cancel.is_set()
        self.summary.setText(f'{"Fila pausada" if paused else "Etapa concluída"} · {done} salva(s) · {review} para revisar · {failed} não baixada(s).')
        self.progress.setValue(int(done / max(1, len(self.items)) * 100))
        self.downloaded.emit(result)
        self.refresh()

    def pause_downloads(self):
        self.cancel.set()
        self.pause.setEnabled(False)
        self.summary.setText('Pausando… Aguardando a operação atual encerrar com segurança.')

    def show_settings(self):
        dialog = QDialog(self); dialog.setWindowTitle('CONFIGURAÇÕES DE DOWNLOAD')
        layout = QVBoxLayout(dialog)
        artwork = QCheckBox('Incluir capa no arquivo'); artwork.setChecked(str(self.settings.value('embed_artwork', 'true')).lower() == 'true')
        metadata = QCheckBox('Incluir título, artista e álbum'); metadata.setChecked(str(self.settings.value('embed_metadata', 'true')).lower() == 'true')
        layout.addWidget(artwork); layout.addWidget(metadata)
        layout.addWidget(label('A qualidade final depende da fonte encontrada. O CRIVO não transforma áudio de baixa qualidade em 320 kbps reais.', 'hint'))
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            self.settings.setValue('embed_artwork', 'true' if artwork.isChecked() else 'false')
            self.settings.setValue('embed_metadata', 'true' if metadata.isChecked() else 'false')
            self.settings.sync(); self.summary.setText('Configurações de download salvas.')

    def review_selected(self):
        item = self.selected()
        if not item or not item.candidates or item.state == 'done' or self.is_busy: return
        dialog = QDialog(self); dialog.setWindowTitle('Escolher uma fonte'); dialog.resize(960, 480)
        layout = QVBoxLayout(dialog)
        layout.addWidget(label(item.track.title, 'title'))
        layout.addWidget(label(f'{item.track.artist} · Duração esperada: {duration(item.track.duration)}\nConfira a versão antes de escolher. A seleção será usada somente para esta faixa.', 'hint'))
        table = QTableWidget(len(item.candidates), 4)
        table.setHorizontalHeaderLabels(['RESULTADO', 'FONTE', 'DURAÇÃO', 'COMPARAÇÃO'])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        table.setSelectionBehavior(QAbstractItemView.SelectRows); table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers); table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(56)
        for row, candidate in enumerate(item.candidates):
            for col, value in enumerate([candidate.title + '\n' + candidate.artist, candidate.source, duration(candidate.duration), candidate.reason]):
                cell = QTableWidgetItem(value); cell.setToolTip(value); table.setItem(row, col, cell)
        layout.addWidget(table, 1)
        row = QHBoxLayout()
        def preview():
            index = table.currentRow()
            if index >= 0: QDesktopServices.openUrl(QUrl(item.candidates[index].url))
        row.addWidget(button('Ouvir na fonte', preview)); row.addStretch()
        row.addWidget(button('Voltar', dialog.reject))
        select = button('Usar fonte selecionada', dialog.accept, True); select.setEnabled(False)
        table.itemSelectionChanged.connect(lambda: select.setEnabled(table.currentRow() >= 0 and not item.candidates[table.currentRow()].preview))
        row.addWidget(select); layout.addLayout(row)
        if dialog.exec() == QDialog.Accepted and table.currentRow() >= 0:
            item.chosen = item.candidates[table.currentRow()]
            item.state = 'ready'; item.message = f'Fonte escolhida: {item.chosen.source}. Clique em Baixar fila.'
            self.refresh()

    def dragEnterEvent(self, event):
        if not self.is_busy and (event.mimeData().hasUrls() or event.mimeData().hasText()): event.acceptProposedAction()

    def dropEvent(self, event):
        if self.is_busy: return
        urls = [url.toString() for url in event.mimeData().urls()]
        values = urls or event.mimeData().text().split()
        if values:
            self.url.setText(values[0]); self.add_link(); event.acceptProposedAction()
