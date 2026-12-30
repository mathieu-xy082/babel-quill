"""Confirmed, asynchronous preparation of the desktop's native tools."""

import json
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, Signal
from PySide6.QtWidgets import QFrame, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

from babel_quill.gui.bundle import worker_command
from babel_quill.installation import desktop_prerequisites, desktop_ready, translation_ready


class LocalSetup(QFrame):
    changed = Signal()

    def __init__(self, config: Path, parent: QWidget) -> None:
        super().__init__(parent)
        # Import lazily to share the window's plain-text label helper.
        from babel_quill.gui.window import label

        self.config = config
        self.ready = desktop_ready(config)
        self.busy = False
        self.stopping = False
        self.cancelled = False
        self.repair_required = False
        self.diagnostic = ""
        self.installed_config: Path | None = None
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_updates)
        self.process.started.connect(self.started)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.process_error)
        body = QVBoxLayout(self)
        body.addWidget(label("Préparer la traduction locale", role="section"))
        self.plan = label()
        body.addWidget(self.plan)
        self.message = label()
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self.message)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Progression de l’installation")
        self.progress.setRange(0, 0)
        self.progress.hide()
        body.addWidget(self.progress)
        self.action = QPushButton("Préparer les outils")
        self.action.clicked.connect(self.prepare)
        body.addWidget(self.action)
        self.cancel_action = QPushButton("Annuler l’installation")
        self.cancel_action.clicked.connect(self.cancel)
        self.cancel_action.hide()
        body.addWidget(self.cancel_action)
        self.setVisible(not self.ready)
        self.check_prerequisites()

    def check_prerequisites(self, prepare_translation: bool | None = None) -> list[str]:
        if prepare_translation is None:
            prepare_translation = self.repair_required or not translation_ready(self.config)
        self.plan.setText(
            "Préparation du profil automatique Hy‑MT3 1.8B Q4_K_M (environ 1,35 Go de "
            "poids), de llama.cpp et d’EPUBCheck si nécessaire. Les fichiers vérifiés sont "
            "réutilisés. Le profil automatique remplacera le profil actif sans modifier "
            "le fichier de configuration d’origine s’il est distinct."
            if prepare_translation
            else "Seul EPUBCheck sera installé. Le profil de traduction actuel sera conservé."
        )
        missing = desktop_prerequisites(self.config, prepare_translation=prepare_translation)
        self.message.setText(
            "\n".join(missing) if missing else "Les outils locaux ne sont pas encore prêts."
        )
        return missing

    def require_repair(self, message: str) -> None:
        self.repair_required = True
        self.ready = False
        self.check_prerequisites()
        self.message.setText(
            message + "\nRéparez les outils ou vérifiez votre profil de traduction."
        )
        self.action.setText("Réparer les outils")
        self.show()
        self.changed.emit()

    def prepare(self) -> None:
        if self.busy or not self.action.isEnabled():
            return
        prepare_translation = self.repair_required or not translation_ready(self.config)
        if self.check_prerequisites(prepare_translation):
            return
        dialog = QMessageBox(
            QMessageBox.Icon.Question,
            "Installer les outils locaux",
            self.plan.text() + "\n\nTélécharger et installer maintenant ?",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            self,
        )
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.button(QMessageBox.StandardButton.Ok).setText("Installer")
        dialog.button(QMessageBox.StandardButton.Cancel).setText("Annuler")
        dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
        confirmed = dialog.exec() == QMessageBox.StandardButton.Ok
        dialog.deleteLater()
        if not confirmed:
            return
        self.busy = True
        self.cancelled = False
        self.diagnostic = ""
        self.installed_config = None
        self.message.setText("Démarrage de l’installation…")
        self.progress.show()
        self.action.setEnabled(False)
        self.cancel_action.setEnabled(True)
        self.cancel_action.show()
        self.changed.emit()
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        self.process.setProcessEnvironment(env)
        program, *arguments = worker_command()
        mode = "--prepare-translation" if prepare_translation else "--validator-only"
        self.process.start(
            program, [*arguments, "--prepare-local", "--config", str(self.config), mode]
        )

    def started(self) -> None:
        if self.stopping:
            self.process.closeWriteChannel()

    def cancel(self) -> None:
        if not self.busy or self.stopping:
            return
        self.stopping = True
        self.cancel_action.setEnabled(False)
        self.message.setText("Annulation en cours… Le téléchargement partiel sera conservé.")
        if self.process.state() == QProcess.ProcessState.Running:
            self.process.closeWriteChannel()

    def read_updates(self) -> None:
        while self.process.canReadLine():
            data = bytes(self.process.readLine().data()).decode("utf-8", errors="replace")
            try:
                update = json.loads(data)
            except ValueError:
                if data.strip():
                    self.diagnostic = data.strip()[-2000:]
                continue
            if not isinstance(update, dict):
                continue
            if isinstance(message := update.get("installation_message"), str) and not self.stopping:
                self.message.setText(message)
            if isinstance(config := update.get("installation_config"), str):
                self.installed_config = Path(config)
            if update.get("installation_cancelled") is True:
                self.cancelled = True

    def process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self.end(self.process.errorString())

    def finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self.read_updates()
        if self.cancelled and not exit_code and exit_status == QProcess.ExitStatus.NormalExit:
            self.end("", cancelled=True)
        elif exit_code or exit_status != QProcess.ExitStatus.NormalExit:
            self.end(self.diagnostic or self.message.text() or "Processus interrompu.")
        elif self.installed_config is None or not desktop_ready(self.installed_config):
            self.end("Les outils installés ou le profil de traduction sont absents.")
        else:
            self.config = self.installed_config
            self.repair_required = False
            self.end("")

    def end(self, error: str, *, cancelled: bool = False) -> None:
        self.busy = False
        self.stopping = False
        self.ready = not self.repair_required and desktop_ready(self.config)
        self.progress.hide()
        self.cancel_action.hide()
        self.action.setEnabled(True)
        self.setVisible(cancelled or bool(error) or not self.ready)
        if cancelled:
            self.message.setText(
                "Installation annulée. Les téléchargements partiels sont conservés."
            )
            self.action.setText("Reprendre l’installation")
        elif error:
            self.message.setText(
                error + "\nVérifiez la connexion Internet, l’espace disque, Java et curl "
                "dans le PATH, puis réessayez. Les fichiers vérifiés et les téléchargements "
                "partiels sont conservés pour la reprise."
            )
            self.action.setText("Réessayer l’installation")
        self.changed.emit()
