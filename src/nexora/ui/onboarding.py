from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from nexora.models import ModelProfile
from nexora.services.gemini import GeminiService


class ModelLoader(QObject):
    loaded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, api_key: str) -> None:
        super().__init__()
        self.api_key = api_key

    @Slot()
    def run(self) -> None:
        try:
            service = GeminiService(self.api_key)
            self.loaded.emit(service.list_models())
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.finished.emit()


class OnboardingPage(QWidget):
    connected = Signal(str, object)

    def __init__(self, initial_key: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.models: list[ModelProfile] = []
        self._thread: QThread | None = None
        self._worker: ModelLoader | None = None
        self._build(initial_key or "")

    def _build(self, initial_key: str) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        brand = QWidget()
        brand.setObjectName("OnboardingBrand")
        brand.setMinimumWidth(360)
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(48, 44, 48, 44)
        brand_layout.setSpacing(16)
        logo = QLabel("NEXORA")
        logo.setObjectName("BrandMark")
        statement = QLabel("A quieter way to build\nwith Gemini.")
        statement.setObjectName("DisplayTitle")
        statement.setWordWrap(True)
        detail = QLabel(
            "Your projects stay local. Nexora reads, writes, searches, runs approved commands, "
            "and creates images when the selected model supports it."
        )
        detail.setObjectName("Muted")
        detail.setWordWrap(True)
        privacy = QLabel("API keys are stored in your operating system credential manager.")
        privacy.setObjectName("Muted")
        privacy.setWordWrap(True)
        brand_layout.addWidget(logo)
        brand_layout.addSpacing(74)
        brand_layout.addWidget(statement)
        brand_layout.addWidget(detail)
        brand_layout.addStretch(1)
        brand_layout.addWidget(privacy)

        form = QWidget()
        form_layout = QVBoxLayout(form)
        form_layout.setContentsMargins(64, 48, 64, 48)
        form_layout.setSpacing(12)
        form_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        form_inner = QWidget()
        form_inner.setMaximumWidth(620)
        inner = QVBoxLayout(form_inner)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(12)
        eyebrow = QLabel("SETUP")
        eyebrow.setObjectName("SectionLabel")
        title = QLabel("Connect Gemini")
        title.setObjectName("DisplayTitle")
        description = QLabel(
            "Paste an API key from Google AI Studio. Nexora verifies it, removes retired models, "
            "then recommends current models available to your account."
        )
        description.setObjectName("Muted")
        description.setWordWrap(True)
        self.key_input = QLineEdit(initial_key)
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setPlaceholderText("AIza…")
        self.key_input.setAccessibleName("Gemini API key")
        self.connect_button = QPushButton("Connect and find models")
        self.connect_button.setObjectName("PrimaryButton")
        self.connect_button.clicked.connect(self.load_models)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.model_label = QLabel("AVAILABLE MODELS")
        self.model_label.setObjectName("SectionLabel")
        self.model_label.hide()
        self.model_list = QListWidget()
        self.model_list.setObjectName("ModelList")
        self.model_list.setMinimumHeight(240)
        self.model_list.hide()
        self.model_list.currentRowChanged.connect(self._update_model_detail)
        self.model_detail = QLabel("")
        self.model_detail.setObjectName("Muted")
        self.model_detail.setWordWrap(True)
        self.model_detail.hide()
        self.continue_button = QPushButton("Open Nexora")
        self.continue_button.setObjectName("PrimaryButton")
        self.continue_button.setEnabled(False)
        self.continue_button.hide()
        self.continue_button.clicked.connect(self._continue)

        for widget in (
            eyebrow,
            title,
            description,
            self.key_input,
            self.connect_button,
            self.status,
        ):
            inner.addWidget(widget)
        inner.addSpacing(10)
        inner.addWidget(self.model_label)
        inner.addWidget(self.model_list)
        inner.addWidget(self.model_detail)
        inner.addWidget(self.continue_button)
        form_layout.addStretch(1)
        form_layout.addWidget(form_inner)
        form_layout.addStretch(1)
        outer.addWidget(brand, 2)
        outer.addWidget(form, 3)

    @Slot()
    def load_models(self) -> None:
        api_key = self.key_input.text().strip()
        if not api_key:
            self._show_error("Enter a Gemini API key first. Your input was not cleared.")
            self.key_input.setFocus()
            return
        self.connect_button.setEnabled(False)
        self.key_input.setEnabled(False)
        self.status.setObjectName("Muted")
        self.status.setText("Connecting to Gemini and checking model capabilities (up to 20 seconds)…")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

        thread = QThread(self)
        worker = ModelLoader(api_key)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.loaded.connect(self._models_loaded)
        worker.failed.connect(self._show_error)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._loader_finished)
        self._thread = thread
        # Keep the Python wrapper alive until QThread emits finished. Without this
        # reference, PySide may collect the worker before its queued run slot starts.
        self._worker = worker
        thread.start()

    @Slot(object)
    def _models_loaded(self, models: list[ModelProfile]) -> None:
        self.models = models
        self.model_list.clear()
        for profile in models:
            item = QListWidgetItem(
                f"{profile.choice_label}\n{profile.capability_summary}  ·  {profile.mode_label}"
            )
            item.setData(Qt.ItemDataRole.UserRole, profile)
            item.setToolTip(profile.description)
            self.model_list.addItem(item)
        self.model_label.show()
        self.model_list.show()
        self.model_detail.show()
        self.continue_button.show()
        self.model_list.setCurrentRow(0)
        self.status.setObjectName("SuccessText")
        self.status.setText(f"Connected. {len(models)} compatible models found.")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    @Slot(str)
    def _show_error(self, message: str) -> None:
        self.status.setObjectName("ErrorText")
        self.status.setText(message)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    @Slot()
    def _loader_finished(self) -> None:
        self.connect_button.setEnabled(True)
        self.key_input.setEnabled(True)
        self._worker = None
        self._thread = None

    @Slot(int)
    def _update_model_detail(self, row: int) -> None:
        if row < 0 or row >= len(self.models):
            self.continue_button.setEnabled(False)
            return
        profile = self.models[row]
        limits = []
        if profile.input_token_limit:
            limits.append(f"{profile.input_token_limit:,} input tokens")
        if profile.output_token_limit:
            limits.append(f"{profile.output_token_limit:,} output tokens")
        suffix = f" Limits: {', '.join(limits)}." if limits else ""
        self.model_detail.setText(f"{profile.description}{suffix}")
        self.continue_button.setEnabled(True)

    @Slot()
    def _continue(self) -> None:
        row = self.model_list.currentRow()
        if 0 <= row < len(self.models):
            self.connected.emit(self.key_input.text().strip(), self.models[row])
