"""Desktop library and translation controls."""

import os
from pathlib import Path

from pydantic import ValidationError
from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from babel_quill.gui.bundle import worker_command
from babel_quill.gui.library import REMOVABLE_PHASES, Edition, Library, Status
from babel_quill.gui.setup import LocalSetup
from babel_quill.models.document import LanguagePair
from babel_quill.translation.providers.hymt_languages import LANGUAGE_NAMES

STATE = {
    "new": "À traduire",
    "running": "Traduction en cours",
    "paused": "En pause",
    "failed": "Échec de la traduction",
    "ready": "EPUB prêt",
}
LANGUAGES = {
    **LANGUAGE_NAMES,
    "ru": "Russe",
    "fr": "Français",
    "en": "Anglais",
    "de": "Allemand",
    "es": "Espagnol",
    "ja": "Japonais",
    "zh-Hans": "Chinois simplifié",
    "zh-Hant": "Chinois traditionnel",
}
THEME = """
QWidget#desktop { background: #f7f5ef; }
QWidget#sidebar { background: #eeece4; border-right: 1px solid #d5dad4; }
QFrame#card { background: #fffefa; border: 1px solid #d2dbd4; border-radius: 12px; }
QLabel { color: #172a26; }
QLabel#title { font-size: 30px; font-weight: 700; }
QLabel#section { font-size: 20px; font-weight: 700; }
QLabel#muted { color: #445b55; }
QListWidget {
    background: transparent; border: 0; color: #172a26; outline: 0;
}
QListWidget::item { padding: 10px 12px; border-radius: 6px; }
QListWidget::item:selected { background: #cfe4dc; color: #10392e; }
QPushButton {
    background: #fffefa; color: #145549; border: 1px solid #619187;
    border-radius: 6px; padding: 8px 12px; font-weight: 600;
}
QPushButton#primary { background: #116657; border-color: #116657; color: white; }
QPushButton:focus, QPushButton#primary:focus { border: 2px solid #198c75; }
QPushButton:disabled, QPushButton#primary:disabled {
    background: #eeefe9; color: #53645d; border-color: #c7d0c8;
}
QProgressBar { background: #e2ebe6; border: 0; border-radius: 5px; }
QProgressBar::chunk { background: #197765; border-radius: 5px; }
"""


def label(text: str = "", *, role: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    widget.setObjectName(role)
    return widget


def language_picker(default: str) -> QComboBox:
    picker = QComboBox()
    for tag, name in sorted(LANGUAGES.items(), key=lambda entry: entry[1].casefold()):
        picker.addItem(name, tag)
    picker.setCurrentIndex(picker.findData(default))
    return picker


class AddBook(QDialog):
    def __init__(self, library: Library, source: Path, parent: QWidget) -> None:
        super().__init__(parent)
        self.library = library
        self.source = source
        self.edition: Edition | None = None
        self.setWindowTitle("Ajouter un ouvrage")
        self.setMinimumWidth(440)
        filename = QLabel(source.name)
        filename.setTextFormat(Qt.TextFormat.PlainText)
        filename.setWordWrap(True)
        self.title = QLineEdit(source.stem)
        self.target_title = QLineEdit()
        self.target_title.setPlaceholderText("Facultatif")
        self.author = QLineEdit()
        self.author.setPlaceholderText("Facultatif")
        self.source_language = language_picker("ru")
        self.target_language = language_picker("fr")
        self.ocr = QCheckBox("Reconnaissance de texte (OCR)")
        self.ocr.setVisible(source.suffix.lower() == ".pdf")
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Ajouter")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Annuler")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form = QFormLayout(self)
        form.addRow(filename)
        form.addRow("&Titre original", self.title)
        form.addRow("Titre traduit", self.target_title)
        form.addRow("Auteur", self.author)
        form.addRow("Langue &source", self.source_language)
        form.addRow("Langue &cible", self.target_language)
        form.addRow(self.ocr)
        form.addRow(buttons)

    def save(self) -> None:
        title = self.title.text().strip()
        try:
            self.edition = self.library.add(
                self.source,
                title,
                self.target_title.text().strip() or title,
                self.author.text().strip() or "Auteur inconnu",
                LanguagePair(
                    source_language=self.source_language.currentData(),
                    target_language=self.target_language.currentData(),
                ),
                self.ocr.isChecked(),
            )
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Impossible d’ajouter l’ouvrage", str(error))
            return
        self.accept()


class Window(QMainWindow):
    def __init__(self, library: Library, config: Path) -> None:
        super().__init__()
        self.library = library
        self.config = config
        self.editions: dict[str, Edition] = {}
        self.statuses: dict[str, Status] = {}
        self.active_id: str | None = None
        self.stopping = False
        self.closing = False
        self.setWindowTitle("Babel Quill")
        self.resize(930, 565)
        self.setMinimumSize(720, 435)

        self.worker = QProcess(self)
        self.worker.readyReadStandardOutput.connect(self.read_updates)
        self.worker.started.connect(self.started)
        self.worker.finished.connect(self.finished)
        self.worker.errorOccurred.connect(self.process_error)

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setCentralWidget(root)
        root.setObjectName("desktop")
        root.setStyleSheet(THEME)

        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(260)
        shelf = QVBoxLayout(sidebar)
        shelf.setContentsMargins(16, 22, 16, 18)
        header = QHBoxLayout()
        header.addWidget(label("Ouvrages", role="section"), 1)
        add = QPushButton("+")
        add.setAccessibleName("Ajouter un ouvrage")
        add.setToolTip("Ajouter un ouvrage")
        add.clicked.connect(self.add_book)
        header.addWidget(add)
        shelf.addLayout(header)
        self.items = QListWidget()
        self.items.setAccessibleName("Ouvrages")
        self.items.setSpacing(4)
        self.items.currentItemChanged.connect(self.render_details)
        shelf.addWidget(self.items, 1)
        layout.addWidget(sidebar)

        detail = QVBoxLayout()
        detail.setContentsMargins(28, 24, 28, 24)
        detail.setSpacing(10)
        self.title = label(role="title")
        self.source = label(role="muted")
        self.languages = label()
        for widget in (self.title, self.source, self.languages):
            detail.addWidget(widget)
        self.setup = LocalSetup(config, self)
        self.setup.changed.connect(self.setup_changed)
        detail.addWidget(self.setup)
        self.card = QFrame()
        self.card.setObjectName("card")
        body = QVBoxLayout(self.card)
        body.setContentsMargins(20, 17, 20, 17)
        body.setSpacing(9)
        self.state = label(role="section")
        self.profile = label(role="muted")
        self.message = label()
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Progression de la traduction")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(10)
        self.count = label()
        for widget in (self.state, self.profile, self.message, self.count):
            body.addWidget(widget)
        body.addWidget(self.progress)
        buttons = QHBoxLayout()
        self.action = QPushButton()
        self.action.setObjectName("primary")
        self.action.clicked.connect(self.translate_or_stop)
        self.open_epub = QPushButton("Ouvrir l’EPUB")
        self.open_epub.clicked.connect(lambda: self.open_output(folder=False))
        self.open_folder = QPushButton("Afficher dans le dossier")
        self.open_folder.clicked.connect(lambda: self.open_output(folder=True))
        self.remove = QPushButton("Supprimer la traduction")
        self.remove.clicked.connect(self.remove_translation)
        for button in (self.action, self.open_epub, self.open_folder):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(self.remove)
        body.addLayout(buttons)
        detail.addWidget(self.card)
        detail.addStretch()
        layout.addLayout(detail, 1)
        self.refresh()

    def setup_changed(self) -> None:
        self.config = self.setup.config
        self.render_details()
        if self.closing and not self.setup.busy:
            self.close()

    def selected_id(self) -> str | None:
        item = self.items.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None

    def refresh(self, selected: str | None = None) -> None:
        selected = selected or self.selected_id()
        editions = self.library.editions()
        statuses = {
            edition.id: self.statuses[edition.id]
            if edition.id == self.active_id
            else self.library.status(edition.id)
            for edition in editions
        }
        self.editions = {edition.id: edition for edition in editions}
        self.statuses = statuses
        self.items.blockSignals(True)
        self.items.clear()
        for index, edition in enumerate(editions):
            item = QListWidgetItem(self.item_text(edition.id))
            item.setData(Qt.ItemDataRole.UserRole, edition.id)
            self.items.addItem(item)
            if edition.id == selected:
                self.items.setCurrentRow(index)
        if self.items.currentRow() < 0 and editions:
            self.items.setCurrentRow(0)
        self.items.blockSignals(False)
        self.render_details()

    def item_text(self, edition_id: str) -> str:
        title = self.editions[edition_id].metadata.source_title
        return f"{title}\n{STATE[self.statuses[edition_id].phase]}"

    def update_status(self, edition_id: str, status: Status) -> None:
        self.statuses[edition_id] = status
        for index in range(self.items.count()):
            item = self.items.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == edition_id:
                item.setText(self.item_text(edition_id))
                break
        if edition_id == self.selected_id():
            self.render_details()

    def render_details(self) -> None:
        self.setup.action.setEnabled(self.active_id is None and not self.setup.busy)
        edition_id = self.selected_id()
        self.card.setVisible(edition_id is not None)
        self.languages.setVisible(edition_id is not None)
        if edition_id is None:
            self.title.setText("Votre bibliothèque")
            self.source.setText("Ajoutez un fichier EPUB, PDF ou TXT pour commencer.")
            return
        edition = self.editions[edition_id]
        status = self.statuses[edition_id]
        active = edition_id == self.active_id
        ready = status.phase == "ready" and not active
        pair = edition.metadata.pair
        self.title.setText(edition.metadata.source_title)
        self.source.setText(edition.source.name)
        self.source.setToolTip(str(edition.source))
        self.languages.setText(
            f"{LANGUAGES[pair.source_language]} → {LANGUAGES[pair.target_language]}"
        )
        self.state.setText("Arrêt demandé" if active and self.stopping else STATE[status.phase])
        self.profile.setText(status.profile or "Traduction locale · Hy‑MT3")
        busy = self.active_id is not None and not active
        self.message.setText(
            "Arrêt après l’opération en cours."
            if active and self.stopping
            else "Une autre traduction est en cours."
            if busy and not ready
            else status.message
        )
        self.message.setVisible(bool(self.message.text()))
        self.count.setVisible(status.total > 0)
        self.count.setText(f"{status.done} / {status.total} passages")
        self.progress.setVisible(active or status.total > 0)
        self.progress.setRange(0, status.total if active else max(1, status.total))
        self.progress.setValue(status.done)
        self.action.setVisible(not ready)
        self.action.setText(
            "Arrêter" if active else "Traduire" if status.phase == "new" else "Reprendre"
        )
        self.action.setEnabled(
            not self.setup.busy
            and (self.setup.ready or active)
            and not busy
            and not (active and self.stopping)
        )
        self.open_epub.setVisible(ready)
        self.open_folder.setVisible(ready)
        self.remove.setVisible(status.phase in REMOVABLE_PHASES)
        self.remove.setEnabled(self.active_id is None and not self.setup.busy)

    def add_book(self) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self, "Choisir un livre", "", "Livres (*.epub *.pdf *.txt)"
        )
        if source:
            dialog = AddBook(self.library, Path(source), self)
            dialog.exec()
            if dialog.edition is not None:
                self.refresh(dialog.edition.id)
            dialog.deleteLater()

    def remove_translation(self) -> None:
        edition_id = self.selected_id()
        if edition_id is None or self.active_id is not None or self.setup.busy:
            return
        title = self.editions[edition_id].metadata.source_title
        dialog = QMessageBox(
            QMessageBox.Icon.Warning,
            "Supprimer la traduction",
            f"Supprimer la traduction de « {title} » ?\n\n"
            "La progression et les fichiers de travail seront effacés. "
            "Le fichier source sera conservé.",
            QMessageBox.StandardButton.Cancel,
            self,
        )
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.button(QMessageBox.StandardButton.Cancel).setText("Annuler")
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
        remove = dialog.addButton("Supprimer", QMessageBox.ButtonRole.DestructiveRole)
        dialog.exec()
        confirmed = dialog.clickedButton() == remove
        dialog.deleteLater()
        if confirmed:
            try:
                self.library.remove(edition_id)
            except (OSError, ValueError) as error:
                QMessageBox.warning(self, "Impossible de supprimer la traduction", str(error))
            self.refresh()

    def translate_or_stop(self) -> None:
        edition_id = self.selected_id()
        if edition_id is None:
            return
        if edition_id == self.active_id:
            self.stop()
            return
        if self.active_id is not None or self.setup.busy or not self.setup.ready:
            return
        self.active_id = edition_id
        self.update_status(
            edition_id,
            self.statuses[edition_id].model_copy(
                update={"phase": "running", "message": "", "model_integrity_failed": False}
            ),
        )
        env = QProcessEnvironment.systemEnvironment()
        tools = Path.cwd() / ".babel-quill-work" / "tools" / "bin"
        if tools.is_dir():
            env.insert("PATH", str(tools) + os.pathsep + env.value("PATH"))
        env.insert("PYTHONIOENCODING", "utf-8")
        self.worker.setProcessEnvironment(env)
        program, *arguments = worker_command()
        self.worker.start(
            program, [*arguments, str(self.library.workspace.root), edition_id, str(self.config)]
        )

    def started(self) -> None:
        if self.stopping:
            self.worker.write(b"s")

    def stop(self) -> None:
        self.stopping = True
        if self.worker.state() == QProcess.ProcessState.Running:
            self.worker.write(b"s")
        self.render_details()

    def read_updates(self) -> None:
        while self.worker.canReadLine():
            data = bytes(self.worker.readLine().data())
            if self.active_id is not None:
                try:
                    status = Status.model_validate_json(data)
                except ValidationError:
                    continue
                self.update_status(self.active_id, status)

    def process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self.end_run(self.worker.errorString())

    def finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self.read_updates()
        stderr = bytes(self.worker.readAllStandardError().data()).decode("utf-8", errors="replace")
        failed = exit_code != 0 or exit_status != QProcess.ExitStatus.NormalExit
        self.end_run(
            (stderr.strip() or "Le processus de traduction s’est interrompu.") if failed else ""
        )

    def end_run(self, error: str) -> None:
        edition_id = self.active_id
        self.active_id = None
        self.stopping = False
        if edition_id is not None:
            status = self.statuses[edition_id]
            if status.phase == "running":
                status = status.model_copy(
                    update={"phase": "failed", "message": error or "Résultat du processus absent."}
                )
            self.update_status(edition_id, status)
            if status.phase == "failed" and status.model_integrity_failed:
                self.setup.require_repair(status.message)
            self.render_details()
        if self.closing:
            self.close()

    def open_output(self, *, folder: bool) -> None:
        edition_id = self.selected_id()
        if edition_id is None:
            return
        path = self.library.output(edition_id)
        if not path.is_file():
            self.update_status(edition_id, self.library.status(edition_id))
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent if folder else path))):
            QMessageBox.warning(self, "Ouverture impossible", str(path))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.active_id is None and not self.setup.busy:
            event.accept()
        else:
            event.ignore()
            self.closing = True
            if self.setup.busy:
                self.setup.cancel()
            else:
                self.stop()
