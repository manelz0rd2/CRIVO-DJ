from __future__ import annotations

import sys
import traceback
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, QSettings, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QStatusBar,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .downloads import download_track, resolve_url
from .audit import audit_tracks, prepare_set
from .metadata import missing_fields, read_track, scan_audio
from .models import Track
from .organizer import organize_tracks
from .paths import find_rekordbox_database
from .rekordbox import audit_database, write_playlist
from .rekordbox_organizer import create_grouped_playlists, load_library
from .track_state import TrackRegistry
from .usb_backup import create_plan as create_usb_backup_plan, execute as execute_usb_backup
from .usb_health import diagnose as diagnose_usb
from .usb_recovery import analyze as analyze_usb_recovery, recover as recover_usb
from .equipment import catalog as equipment_catalog, compare as compare_equipment
from .history import operations as operation_history, undo as undo_operation
from .organizer import organization_parts


STYLE = """
QWidget { background: #bbb7af; color: #11110f; font-family: Arial; font-size: 12px; }
QMainWindow { background: #bbb7af; }
QFrame#brandBar { background: #aaa69e; border-bottom: 1px solid #716e68; }
QFrame#brandBar QLabel { background: transparent; }
QLabel#brand { font-size: 15px; font-weight: 800; }
QLabel#brandMeta { color: #403e3a; font-size: 10px; font-weight: 700; }
QMenuBar { background: #aaa69e; border-bottom: 1px solid #716e68; }
QMenuBar::item:selected, QMenu { background: #f3f1eb; color: #11110f; }
QTabWidget::pane { border: 1px solid #77736d; top: -1px; }
QTabBar::tab { min-width: 122px; background: #34322f; color: #ffffff; padding: 12px 20px; border-right: 2px solid #a6a29a; font-weight: 800; }
QTabBar::tab:selected { background: #11110f; }
QTabBar::tab:hover { background: #242320; }
QFrame#card { background: #d2cec6; border: 1px solid #77736d; }
QFrame#card QLabel, QFrame#card QCheckBox { background: transparent; }
QPushButton { min-height: 34px; padding: 0 16px; border: 1px solid #77736d; background: #d8d4cc; color: #11110f; font-weight: 700; }
QPushButton:hover { background: #f2f0e9; border-color: #11110f; }
QPushButton:pressed { background: #aaa69e; }
QPushButton:disabled { color: #8b8881; background: #c4c0b8; border-color: #aaa69e; }
QPushButton#primary { background: #11110f; color: #ffffff; border: 1px solid #11110f; }
QPushButton#primary:hover { background: #34322f; }
QPushButton#primary:disabled { background: #77736d; color: #d2cec6; border-color: #77736d; }
QLineEdit { min-height: 36px; background: #f3f1eb; color: #11110f; border: 1px solid #8b8881; padding: 0 10px; selection-background-color: #34322f; selection-color: #ffffff; }
QLineEdit:focus { border: 2px solid #11110f; }
QTableWidget { background: #e3e0d9; alternate-background-color: #d2cec6; color: #11110f; border: 1px solid #77736d; gridline-color: #aaa69e; selection-background-color: #34322f; selection-color: #ffffff; }
QTableWidget::item { padding: 7px; border: 0; }
QHeaderView::section { background: #aaa69e; color: #11110f; padding: 10px 7px; border: 0; border-right: 1px solid #8b8881; font-size: 10px; font-weight: 800; }
QLabel#title { font-size: 22px; font-weight: 800; }
QLabel#hint { color: #4f4c47; font-size: 11px; font-weight: 600; }
QLabel#eyebrow { color: #34322f; font-size: 9px; font-weight: 800; }
QLabel#badge { color: #ffffff; background: #11110f; padding: 8px 13px; font-size: 10px; font-weight: 800; }
QLabel#summary { color: #34322f; font-weight: 700; }
QProgressBar { border: 1px solid #8b8881; background: #d2cec6; }
QProgressBar::chunk { background: #11110f; }
QCheckBox { spacing: 8px; }
QComboBox { min-height: 34px; background: #f3f1eb; color: #11110f; border: 1px solid #8b8881; padding: 0 10px; min-width: 210px; }
QComboBox QAbstractItemView { background: #f3f1eb; color: #11110f; selection-background-color: #34322f; selection-color: #ffffff; }
QStatusBar { background: #aaa69e; color: #34322f; border-top: 1px solid #77736d; font-size: 10px; }
QToolTip { background: #11110f; color: #ffffff; border: 1px solid #11110f; padding: 6px; }
QMessageBox { background: #d2cec6; }
"""


class WorkerSignals(QObject):
    success = Signal(object)
    failure = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable, *args):
        super().__init__()
        self.fn = fn
        self.args = args
        self.signals = WorkerSignals()

    def run(self):
        try:
            self.signals.success.emit(self.fn(*self.args))
        except Exception as exc:
            traceback.print_exc()
            self.signals.failure.emit(str(exc))


class Page(QWidget):
    def __init__(self, title: str, hint: str):
        super().__init__()
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(28, 24, 28, 24)
        self.layout.setSpacing(16)
        title_label = QLabel(title)
        title_label.setObjectName("title")
        self.layout.addWidget(title_label)
        hint_label = QLabel(hint)
        hint_label.setObjectName("hint")
        hint_label.setWordWrap(True)
        self.layout.addWidget(hint_label)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CRIVO DJ por MANELZ0RD")
        self.resize(1280, 860)
        self.setMinimumSize(1040, 720)
        self.pool = QThreadPool.globalInstance()
        self.settings = QSettings('MANELZ0RD', 'CRIVO DJ')
        self.download_tracks: list[Track] = []
        self.organize_tracks: list[Track] = []
        self.track_registry = TrackRegistry()
        self.setStatusBar(QStatusBar())
        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        brand_bar = QFrame()
        brand_bar.setObjectName("brandBar")
        brand_layout = QHBoxLayout(brand_bar)
        brand_layout.setContentsMargins(12, 8, 12, 8)
        brand = QLabel("CRIVO DJ por MANELZ0RD")
        brand.setObjectName("brand")
        brand_meta = QLabel("macOS  •  VERSÃO EM DESENVOLVIMENTO")
        brand_meta.setObjectName("brandMeta")
        brand_layout.addWidget(brand)
        brand_layout.addStretch()
        brand_layout.addWidget(brand_meta)
        central_layout.addWidget(brand_bar)
        self.tabs = QTabWidget()
        central_layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self._build_download_page()
        self._build_organize_page()
        self._build_audit_page()
        self._build_usb_page()
        quit_action = QAction("Sair", self)
        quit_action.triggered.connect(self.close)
        self.menuBar().addMenu("CRIVO DJ").addAction(quit_action)
        self._detect_database()

    def error(self, message: str):
        self.statusBar().showMessage("A operação encontrou um erro.")
        from .download_engine import classify_error
        problem = classify_error(RuntimeError(message))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Não foi possível concluir")
        box.setText(message if message.startswith(("Feche ", "Escolha ", "Leia ", "Adicione ", "Pasta não ", "Arquivo não ", "O master.db")) else str(problem))
        box.setDetailedText(message)
        box.exec()

    def info(self, message: str):
        QMessageBox.information(self, "CRIVO DJ", message)

    def run(self, fn: Callable, args: tuple, success: Callable, busy: str):
        self.statusBar().showMessage(busy)
        worker = Worker(fn, *args)
        worker.signals.success.connect(success)
        worker.signals.failure.connect(self.error)
        self.pool.start(worker)

    @staticmethod
    def button(text: str, primary: bool = False) -> QPushButton:
        button = QPushButton(text)
        if primary:
            button.setObjectName("primary")
        return button

    def _build_download_page(self):
        from .download_panel import DownloadPanel
        self.download_panel = DownloadPanel(self.pool, self.settings)
        self.download_panel.downloaded.connect(lambda path: self.organize_source.setText(path))
        self.tabs.addTab(self.download_panel, "BAIXAR")

    def closeEvent(self, event):
        if self.download_panel.is_busy:
            self.download_panel.pause_downloads()
            self.statusBar().showMessage("Aguardando a pausa. Feche a janela novamente quando a operação encerrar.")
            event.ignore()
        else:
            event.accept()

    def _build_organize_page(self):
        page = Page("ORGANIZAR TRACKS", "Organize os downloads atuais ou escolha uma pasta que já contenha sua pesquisa musical.")
        for label, attribute in (("ORIGEM", "organize_source"), ("DESTINO", "organize_destination")):
            row = QHBoxLayout()
            key = 'organizer_source' if attribute == 'organize_source' else 'organizer_destination'
            edit = QLineEdit(self.settings.value(key, ''))
            edit.textChanged.connect(lambda value, key=key: self.settings.setValue(key, value))
            setattr(self, attribute, edit)
            choose = self.button("ESCOLHER PASTA")
            choose.clicked.connect(lambda checked=False, target=edit: self._choose_directory(target))
            row.addWidget(QLabel(label))
            row.addWidget(edit, 1)
            row.addWidget(choose)
            page.layout.addLayout(row)
        scan = self.button("LER TRACKS")
        scan.clicked.connect(self._scan_organize)
        controls = QHBoxLayout()
        controls.addWidget(scan)
        controls.addStretch()
        controls.addWidget(QLabel("ORGANIZAR POR"))
        self.organize_mode = QComboBox()
        for text, value in (
            ("Data", "date"), ("Gênero", "genre"), ("Data + gênero", "date_genre"),
            ("BPM disponível no arquivo", "bpm"), ("Gênero + BPM", "genre_bpm"),
            ("Data + BPM", "date_bpm"), ("Data + gênero + BPM", "date_genre_bpm"),
        ):
            self.organize_mode.addItem(text, value)
        self.organize_mode.setCurrentIndex(2)
        from PySide6.QtCore import QSettings
        saved_mode = QSettings("MANELZ0RD", "CRIVO DJ").value("organizer_profile_mode", "date_genre")
        saved_index = self.organize_mode.findData(saved_mode)
        if saved_index >= 0: self.organize_mode.setCurrentIndex(saved_index)
        controls.addWidget(self.organize_mode)
        preview = self.button("ANÁLISE PRÉVIA"); preview.clicked.connect(self._preview_organization); controls.addWidget(preview)
        save_profile = self.button("SALVAR PERFIL"); save_profile.clicked.connect(self._save_organizer_profile); controls.addWidget(save_profile)
        undo = self.button("DESFAZER ÚLTIMA ORGANIZAÇÃO"); undo.clicked.connect(self._undo_last_organization); controls.addWidget(undo)
        page.layout.addLayout(controls)
        self.organize_table = QTableWidget(0, 7)
        self.organize_table.setHorizontalHeaderLabels(["FAIXA", "ARTISTA", "ÁLBUM", "GÊNERO", "ANO", "DADOS FALTANTES", "ARQUIVO"])
        self.organize_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.organize_table.setAlternatingRowColors(True)
        page.layout.addWidget(self.organize_table, 1)
        rb_row = QHBoxLayout()
        self.send_rekordbox = QCheckBox("Gravar playlist diretamente no Rekordbox")
        self.playlist_name = QLineEdit("CRIVO DJ — Organizado")
        self.copy_files = QCheckBox("Copiar e preservar os originais")
        self.copy_files.setChecked(True)
        rb_row.addWidget(self.copy_files)
        rb_row.addWidget(self.send_rekordbox)
        rb_row.addWidget(QLabel("PLAYLIST"))
        rb_row.addWidget(self.playlist_name, 1)
        page.layout.addLayout(rb_row)
        execute = self.button("ORGANIZAR", True)
        execute.clicked.connect(self._execute_organize)
        page.layout.addWidget(execute, alignment=Qt.AlignRight)
        organizer_tabs = QTabWidget()
        organizer_tabs.addTab(page, "ARQUIVOS DO COMPUTADOR / DOWNLOADS ATUAIS")
        rb_page = Page("ORGANIZAR BIBLIOTECA DO REKORDBOX", "Crie playlists por data, gênero e BPM já analisado sem mover os arquivos da coleção.")
        rb_source = QHBoxLayout()
        self.rb_organizer_database = QLineEdit()
        self.rb_organizer_database.setPlaceholderText("Localizar master.db automaticamente")
        choose_rb = self.button("ESCOLHER")
        choose_rb.clicked.connect(lambda: self._choose_database_for(self.rb_organizer_database))
        read_rb = self.button("LER BIBLIOTECA", True)
        read_rb.clicked.connect(self._load_rekordbox_organizer)
        rb_source.addWidget(self.rb_organizer_database, 1); rb_source.addWidget(choose_rb); rb_source.addWidget(read_rb)
        rb_page.layout.addLayout(rb_source)
        options = QHBoxLayout()
        self.rb_mode = QComboBox()
        for text, value in (("Data", "date"), ("Gênero", "genre"), ("Data + gênero", "date_genre"), ("BPM já analisado", "bpm"), ("Gênero + BPM", "genre_bpm"), ("Data + BPM", "date_bpm"), ("Data + gênero + BPM", "date_genre_bpm")):
            self.rb_mode.addItem(text, value)
        self.rb_prefix = QLineEdit("CRIVO DJ")
        self.rb_include_unanalyzed = QCheckBox("Criar também BPM não analisado")
        self.rb_include_unanalyzed.setChecked(True)
        options.addWidget(QLabel("ORGANIZAR POR")); options.addWidget(self.rb_mode); options.addWidget(QLabel("NOME INICIAL")); options.addWidget(self.rb_prefix, 1); options.addWidget(self.rb_include_unanalyzed)
        rb_page.layout.addLayout(options)
        self.rb_organizer_table = QTableWidget(0, 6)
        self.rb_organizer_table.setHorizontalHeaderLabels(["TRACK", "ARTISTA", "GÊNERO", "BPM", "PLAYLIST(S)", "ANÁLISE"])
        self.rb_organizer_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        rb_page.layout.addWidget(self.rb_organizer_table, 1)
        self.rb_create = self.button("CRIAR PLAYLISTS", True); self.rb_create.setEnabled(False); self.rb_create.clicked.connect(self._create_rekordbox_groups)
        rb_page.layout.addWidget(self.rb_create, alignment=Qt.AlignRight)
        organizer_tabs.addTab(rb_page, "BIBLIOTECA DO REKORDBOX")
        self.tabs.addTab(organizer_tabs, "ORGANIZAR")

    def _build_audit_page(self):
        page = Page("AUDITORIA", "Confira a biblioteca do Rekordbox sem alterar nada. Revise arquivos ausentes, dados incompletos, análises e playlists.")
        row = QHBoxLayout()
        self.database_path = QLineEdit()
        choose = self.button("ESCOLHER BASE")
        choose.clicked.connect(self._choose_database)
        scan = self.button("ESCANEAR BIBLIOTECA", True)
        scan.clicked.connect(self._scan_database)
        row.addWidget(QLabel("MASTER.DB"))
        row.addWidget(self.database_path, 1)
        row.addWidget(choose)
        row.addWidget(scan)
        page.layout.addLayout(row)
        self.audit_summary = QLabel("Base ainda não escaneada.")
        page.layout.addWidget(self.audit_summary)
        self.audit_filter = QLineEdit()
        self.audit_filter.setPlaceholderText("Pesquisar track, artista, problema, playlist ou local")
        self.audit_filter.textChanged.connect(self._filter_audit)
        page.layout.addWidget(self.audit_filter)
        self.audit_table = QTableWidget(0, 10)
        self.audit_table.setHorizontalHeaderLabels(["TRACK", "ARTISTA", "PROBLEMA", "DIAGNÓSTICO", "PRIORIDADE", "IMPACTO", "PLAYLISTS", "FORMATO", "BITRATE", "LOCAL"])
        self.audit_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.audit_table.setAlternatingRowColors(True)
        page.layout.addWidget(self.audit_table, 1)
        self.prepare_set_button = self.button("PREPARAR SET")
        self.prepare_set_button.setEnabled(False)
        self.prepare_set_button.clicked.connect(self._prepare_set)
        page.layout.addWidget(self.prepare_set_button, alignment=Qt.AlignRight)
        self.tabs.addTab(page, "AUDITORIA")

    def _build_usb_page(self):
        page = Page("KIT DE FERRAMENTAS USB", "Diagnóstico, cópia segura, recuperação em outro local e compatibilidade. O dispositivo original nunca é formatado.")
        source_row = QHBoxLayout(); self.usb_source = QLineEdit(); self.usb_source.setPlaceholderText("Escolha o pendrive ou dispositivo exportado")
        choose = self.button("ESCOLHER DISPOSITIVO"); choose.clicked.connect(lambda: self._choose_directory(self.usb_source))
        source_row.addWidget(self.usb_source, 1); source_row.addWidget(choose); page.layout.addLayout(source_row)
        tools = QTabWidget()
        diagnostic = QWidget(); dl = QVBoxLayout(diagnostic); self.usb_full_read = QCheckBox("Ler completamente todos os arquivos (somente leitura)"); dl.addWidget(self.usb_full_read)
        run_diagnostic = self.button("VERIFICAR DISPOSITIVO", True); run_diagnostic.clicked.connect(self._run_usb_diagnostic); dl.addWidget(run_diagnostic, alignment=Qt.AlignLeft)
        copy = QWidget(); cl = QVBoxLayout(copy); self.usb_copy_destination = QLineEdit(); self.usb_copy_destination.setPlaceholderText("Escolha onde salvar a cópia segura"); cl.addWidget(self.usb_copy_destination)
        choose_copy = self.button("ESCOLHER ONDE SALVAR"); choose_copy.clicked.connect(lambda: self._choose_directory(self.usb_copy_destination)); cl.addWidget(choose_copy, alignment=Qt.AlignLeft)
        run_copy = self.button("CRIAR CÓPIA SEGURA", True); run_copy.clicked.connect(self._run_usb_copy); cl.addWidget(run_copy, alignment=Qt.AlignLeft)
        recovery = QWidget(); rl = QVBoxLayout(recovery); self.usb_recovery_destination = QLineEdit(); self.usb_recovery_destination.setPlaceholderText("Escolha onde criar a cópia recuperada"); rl.addWidget(self.usb_recovery_destination)
        choose_recovery = self.button("ESCOLHER ONDE SALVAR"); choose_recovery.clicked.connect(lambda: self._choose_directory(self.usb_recovery_destination)); rl.addWidget(choose_recovery, alignment=Qt.AlignLeft)
        review_recovery = self.button("REVISAR RECUPERAÇÃO", True); review_recovery.clicked.connect(self._run_usb_recovery); rl.addWidget(review_recovery, alignment=Qt.AlignLeft)
        compatibility = QWidget(); xl = QVBoxLayout(compatibility); self.equipment_combo = QComboBox()
        for profile in equipment_catalog(): self.equipment_combo.addItem(profile["Name"], profile)
        xl.addWidget(self.equipment_combo); compare = self.button("VERIFICAR COMPATIBILIDADE", True); compare.clicked.connect(self._run_equipment_compare); xl.addWidget(compare, alignment=Qt.AlignLeft)
        tools.addTab(diagnostic, "DIAGNÓSTICO"); tools.addTab(copy, "CÓPIA SEGURA"); tools.addTab(recovery, "RECUPERAÇÃO"); tools.addTab(compatibility, "COMPATIBILIDADE")
        page.layout.addWidget(tools)
        self.usb_result = QPlainTextEdit(); self.usb_result.setReadOnly(True); page.layout.addWidget(self.usb_result, 1)
        self.tabs.addTab(page, "KIT DE FERRAMENTAS USB")

    def _run_usb_diagnostic(self):
        self.run(diagnose_usb, (Path(self.usb_source.text()), self.usb_full_read.isChecked()), lambda value: self.usb_result.setPlainText("\n".join(f"{key}: {value}" for key, value in value.items())), "Verificando sem alterar o dispositivo…")

    def _run_usb_copy(self):
        def task(): return execute_usb_backup(create_usb_backup_plan(Path(self.usb_source.text()), Path(self.usb_copy_destination.text())))
        self.run(task, (), lambda path: self.usb_result.setPlainText(f"Cópia criada e validada:\n{path}\n\nO dispositivo original não foi alterado."), "Copiando e verificando cada arquivo…")

    def _run_usb_recovery(self):
        def task():
            plan = analyze_usb_recovery(Path(self.usb_source.text()))
            return plan, recover_usb(plan, Path(self.usb_recovery_destination.text()))
        self.run(task, (), lambda value: self.usb_result.setPlainText(f"Cópia recuperada criada em:\n{value[1]}\n\nRecuperáveis: {value[0]['recoverable']} · Parciais: {value[0]['partial']} · Não confirmadas: {value[0]['unconfirmed']}"), "Lendo a biblioteca e criando a cópia em outro local…")

    def _run_equipment_compare(self):
        profile = self.equipment_combo.currentData()
        self.run(compare_equipment, (Path(self.usb_source.text()), profile, ""), lambda value: self.usb_result.setPlainText(value["overall"] + "\n\n" + "\n".join(f"{item['name']}: {item['level']} — {item['detail']}" for item in value["checks"]) + "\n\n" + value["limitation"]), "Comparando com a documentação do equipamento…")

    def _choose_directory(self, target: QLineEdit):
        selected = QFileDialog.getExistingDirectory(self, "Escolher pasta", target.text() or str(Path.home()))
        if selected:
            target.setText(selected)
            self.settings.sync()

    def _choose_database(self):
        selected, _ = QFileDialog.getOpenFileName(self, "Escolher master.db", str(Path.home()), "Banco do Rekordbox (master.db)")
        if selected:
            self.database_path.setText(selected)

    def _choose_database_for(self, target: QLineEdit):
        selected, _ = QFileDialog.getOpenFileName(self, "Escolher master.db", str(Path.home()), "Banco do Rekordbox (master.db)")
        if selected:
            target.setText(selected)

    def _detect_database(self):
        try:
            detected = str(find_rekordbox_database())
            self.database_path.setText(detected)
            self.rb_organizer_database.setText(detected)
            self.statusBar().showMessage("Base do Rekordbox detectada.")
        except FileNotFoundError:
            self.database_path.setPlaceholderText("master.db não localizado — escolha manualmente")

    def _load_rekordbox_organizer(self):
        path = Path(self.rb_organizer_database.text()).expanduser()
        self.run(load_library, (path,), self._rekordbox_organizer_loaded, "Lendo a biblioteca sem alterar nada…")

    def _rekordbox_organizer_loaded(self, tracks):
        self.rb_organizer_tracks = tracks
        self.rb_organizer_table.setRowCount(len(tracks))
        for row, track in enumerate(tracks):
            for column, value in enumerate((track.title, track.artist, track.genre, str(track.bpm or "Não analisado"), "; ".join(track.playlists), track.analysis)):
                self.rb_organizer_table.setItem(row, column, QTableWidgetItem(value))
        self.rb_create.setEnabled(bool(tracks))
        self.statusBar().showMessage(f"{len(tracks)} track(s) lidas. Nenhum arquivo foi movido.")

    def _create_rekordbox_groups(self):
        if not getattr(self, "rb_organizer_tracks", None):
            return
        database = Path(self.rb_organizer_database.text()).expanduser()
        args = (database, self.rb_organizer_tracks, self.rb_mode.currentData(), self.rb_prefix.text().strip(), self.rb_include_unanalyzed.isChecked())
        self.run(create_grouped_playlists, args, self._rekordbox_groups_created, "Criando playlists com backup e verificação…")

    def _rekordbox_groups_created(self, results):
        for result in results:
            for track in self.rb_organizer_tracks:
                self.track_registry.register(track, "RekordboxExported", playlist=result["playlistName"])
        self.info(f"{len(results)} playlist(s) criadas e verificadas no Rekordbox.")

    def _scan_organize(self):
        source = Path(self.organize_source.text()).expanduser()
        self.run(scan_audio, (source,), self._organize_scanned, "Lendo arquivos e metadados…")

    def _organize_scanned(self, tracks: list[Track]):
        self.organize_tracks = tracks
        self.organize_table.setRowCount(len(tracks))
        for row, track in enumerate(tracks):
            values = [track.title, track.artist, track.album, track.genre, track.year or "", ", ".join(missing_fields(track)), str(track.path or "")]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column < 5:
                    item.setFlags(item.flags() | Qt.ItemIsEditable)
                else:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.organize_table.setItem(row, column, item)
        self.statusBar().showMessage(f"{len(tracks)} track(s) prontas para organização.")

    def _tracks_from_organize_table(self) -> list[Track]:
        for row, track in enumerate(self.organize_tracks):
            track.title = self.organize_table.item(row, 0).text().strip()
            track.artist = self.organize_table.item(row, 1).text().strip()
            track.album = self.organize_table.item(row, 2).text().strip()
            track.genre = self.organize_table.item(row, 3).text().strip()
            year = self.organize_table.item(row, 4).text().strip()
            track.year = int(year) if year.isdigit() else None
        return self.organize_tracks

    def _preview_organization(self):
        if not self.organize_tracks: self.error("Leia uma pasta com tracks antes da análise prévia."); return
        mode = self.organize_mode.currentData(); groups = {}
        for track in self._tracks_from_organize_table():
            name = " / ".join(organization_parts(track, mode)); groups[name] = groups.get(name, 0) + 1
        self.info("ANÁLISE PRÉVIA\n\n" + "\n".join(f"{name}: {count} track(s)" for name, count in sorted(groups.items())) + "\n\nNenhuma alteração foi aplicada.")

    def _save_organizer_profile(self):
        from PySide6.QtCore import QSettings
        settings = QSettings("MANELZ0RD", "CRIVO DJ"); settings.setValue("organizer_profile_mode", self.organize_mode.currentData()); settings.sync()
        self.info("Perfil salvo. Caminhos pessoais não foram armazenados.")

    def _undo_last_organization(self):
        available = [item for item in operation_history() if not item.get("undone")]
        if not available: self.info("Não há uma organização reversível no histórico."); return
        results = undo_operation(available[0]); conflicts = sum(item["status"] == "Conflito" for item in results)
        self.info(f"Desfazer concluído.\n\nItens revisados: {len(results)}\nConflitos preservados: {conflicts}")

    def _execute_organize(self):
        if not self.organize_tracks:
            self.error("Leia uma pasta com tracks antes de organizar.")
            return
        destination_text = self.organize_destination.text().strip()
        if not destination_text:
            self.error("Escolha a pasta de destino.")
            return
        destination = Path(destination_text).expanduser()
        tracks = self._tracks_from_organize_table()
        database = Path(self.database_path.text()).expanduser() if self.database_path.text() else None
        send = self.send_rekordbox.isChecked()
        name = self.playlist_name.text()
        copy_files = self.copy_files.isChecked()
        organize_mode = self.organize_mode.currentData()

        def task():
            organized = organize_tracks(tracks, destination, copy_files, organize_mode)
            result = None
            if send:
                if database is None:
                    raise FileNotFoundError("Escolha o master.db do Rekordbox.")
                result = write_playlist(database, name, organized)
            return organized, result

        self.run(task, (), self._organize_finished, "Organizando e validando…")

    def _organize_finished(self, result):
        tracks, rekordbox_result = result
        for track in tracks:
            self.track_registry.register(track, "Organized")
            if rekordbox_result:
                self.track_registry.register(track, "RekordboxExported", playlist=rekordbox_result["playlistName"])
        message = f"{len(tracks)} track(s) organizadas."
        if rekordbox_result:
            message += f"\n\nPlaylist '{rekordbox_result['playlistName']}' confirmada com {rekordbox_result['tracksInPlaylist']} track(s).\nBackup: {rekordbox_result['backup']}"
        self.statusBar().showMessage("Organização concluída.")
        self.info(message)

    def _scan_database(self):
        path = Path(self.database_path.text()).expanduser()
        self.run(audit_database, (path,), self._audit_finished, "Pyrekordbox está lendo o master.db…")

    def _audit_finished(self, result: dict):
        summary = result["summary"]
        self.audit_summary.setText(
            f"{summary['total']} tracks  •  {summary['healthy']} saudáveis  •  {summary['attention']} precisam de atenção  •  {summary['missingFiles']} sem arquivo físico"
        )
        tracks = [Track(path=Path(item["location"]), title=item["title"], artist=item["artist"], album=item["album"], genre=item["genre"], year=item["year"] or None, bpm=item["bpm"] or None, key=item["key"], bitrate=item["bitrate"], sample_rate=item["sampleRate"], playlists=item["playlists"], analysis=item["analysis"]) for item in result["tracks"]]
        self.audit_rows = audit_tracks(tracks)
        self.audit_table.setRowCount(len(self.audit_rows))
        for row, track in enumerate(self.audit_rows):
            values = [track.title, track.artist, track.problem, track.diagnosis, track.priority, track.impact, track.playlists, track.format, str(track.bitrate or "—"), track.path]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.audit_table.setItem(row, column, item)
        self.statusBar().showMessage("Auditoria concluída sem alterar a biblioteca.")
        self.prepare_set_button.setEnabled(bool(self.audit_rows))

    def _prepare_set(self):
        result = prepare_set(self.audit_rows)
        self.info(f"PREPARAR SET\n\nBloqueios confirmados: {len(result['blocked'])}\nPontos para revisar: {len(result['review'])}\nInformações: {len(result['information'])}\n\n{result['limitation']}")

    def _filter_audit(self, text: str):
        query = text.casefold().strip()
        for row in range(self.audit_table.rowCount()):
            haystack = " ".join(self.audit_table.item(row, column).text() for column in range(self.audit_table.columnCount()) if self.audit_table.item(row, column)).casefold()
            self.audit_table.setRowHidden(row, bool(query and query not in haystack))


def main() -> int:
    smoke_test = "--smoke-test" in sys.argv
    application = QApplication(sys.argv)
    application.setApplicationName("CRIVO DJ")
    application.setOrganizationName("MANELZ0RD")
    application.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    if smoke_test:
        import subprocess
        import threading
        from .download_engine import _options, _run_helper, _bundled_ffmpeg
        options = _options()
        subprocess.run([_bundled_ffmpeg(), '-version'], check=True, capture_output=True, timeout=15)
        deno = options.get('js_runtimes', {}).get('deno', {}).get('path')
        if not deno:
            raise RuntimeError('O runtime Deno não foi encontrado no pacote.')
        subprocess.run([deno, '--version'], check=True, capture_output=True, timeout=15)
        _run_helper(['--help'], threading.Event(), timeout=30)
        print('CRIVO 0.2: interface, FFmpeg, Deno e auxiliar Spotify OK', flush=True)
        QTimer.singleShot(1000, application.quit)
    return application.exec()

