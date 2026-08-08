from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Any

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFileSystemModel,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from nexora.config import SettingsStore
from nexora.models import Capability, Message, ModelProfile, Project
from nexora.services.gemini import GeminiService, NexoraError
from nexora.services.storage import Storage
from nexora.ui.onboarding import OnboardingPage
from nexora.ui.widgets import ActivityRow, Composer, EmptyConversation, MessageBubble


@dataclass(slots=True)
class ApprovalRequest:
    title: str
    detail: str
    ready: Event
    accepted: bool = False


class AgentWorker(QObject):
    status = Signal(str)
    tool_event = Signal(str, object, object)
    approval_requested = Signal(object)
    completed = Signal(str, object)
    failed = Signal(str)
    finished = Signal()

    def __init__(
        self,
        *,
        service: GeminiService,
        prompt: str,
        history: list[Message],
        model: ModelProfile,
        image_models: list[ModelProfile],
        project_root: Path,
        cancel_event: Event,
    ) -> None:
        super().__init__()
        self.service = service
        self.prompt = prompt
        self.history = history
        self.model = model
        self.image_models = image_models
        self.project_root = project_root
        self.cancel_event = cancel_event

    def _approve(self, title: str, detail: str) -> bool:
        request = ApprovalRequest(title=title, detail=detail, ready=Event())
        self.approval_requested.emit(request)
        while not request.ready.wait(0.1):
            if self.cancel_event.is_set():
                return False
        return request.accepted

    @Slot()
    def run(self) -> None:
        try:
            if self.prompt.casefold().startswith("/image "):
                image_prompt = self.prompt[7:].strip()
                if not image_prompt:
                    raise NexoraError("Add a description after /image.")
                generated_dir = self.project_root / "nexora-generated"
                chosen = (
                    self.model
                    if Capability.IMAGE in self.model.capabilities
                    else (self.image_models[0] if self.image_models else None)
                )
                if chosen is None:
                    self.status.emit("Creating a safe placeholder")
                    path = self.service.create_image_placeholder(image_prompt, generated_dir)
                    text = (
                        "This account did not expose an image-capable model, so I preserved the task "
                        "as a placeholder instead of failing. Select an Image model and retry when one "
                        "becomes available."
                    )
                else:
                    self.status.emit(f"Generating with {chosen.display_name}")
                    try:
                        path = self.service.generate_image(image_prompt, chosen, generated_dir)
                        text = (
                            f"Generated the image with **{chosen.display_name}** and saved it locally."
                        )
                    except NexoraError as error:
                        path = self.service.create_image_placeholder(image_prompt, generated_dir)
                        text = (
                            f"Image generation was unavailable: {error}\n\n"
                            "I preserved the task as a local placeholder so the conversation can "
                            "continue. Retry `/image` later or select another Image model."
                        )
                self.completed.emit(text, str(path))
            else:
                text = self.service.run_agent(
                    prompt=self.prompt,
                    history=self.history,
                    model=self.model,
                    project_root=self.project_root,
                    approve=self._approve,
                    on_status=self.status.emit,
                    on_tool=self.tool_event.emit,
                    cancel_event=self.cancel_event,
                )
                self.completed.emit(text, None)
        except Exception as error:
            self.failed.emit(str(error))
        finally:
            self.finished.emit()


class WorkspacePage(QWidget):
    change_connection_requested = Signal()

    def __init__(
        self,
        *,
        service: GeminiService,
        models: list[ModelProfile],
        selected_model: ModelProfile,
        storage: Storage,
        settings: SettingsStore,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.models = models
        self.model = selected_model
        self.storage = storage
        self.settings = settings
        self.projects: list[Project] = []
        self.project: Project | None = None
        self.conversation_id: int | None = None
        self.messages: list[Message] = []
        self._worker_thread: QThread | None = None
        self._cancel_event: Event | None = None
        self._file_model: QFileSystemModel | None = None
        self._build()
        self._reload_projects()

    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(210)
        sidebar.setMaximumWidth(290)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 16, 12, 12)
        side.setSpacing(8)
        logo = QLabel("NEXORA")
        logo.setObjectName("BrandMark")
        logo.setContentsMargins(8, 4, 0, 12)
        self.new_task_button = QPushButton("New task")
        self.new_task_button.clicked.connect(self.new_task)
        project_label = QLabel("PROJECTS")
        project_label.setObjectName("SectionLabel")
        project_label.setContentsMargins(8, 14, 0, 0)
        self.project_list = QListWidget()
        self.project_list.currentRowChanged.connect(self._select_project)
        self.add_project_button = QPushButton("Add project folder")
        self.add_project_button.setObjectName("GhostButton")
        self.add_project_button.clicked.connect(self.add_project)
        side.addWidget(logo)
        side.addWidget(self.new_task_button)
        side.addWidget(project_label)
        side.addWidget(self.project_list, 1)
        side.addWidget(self.add_project_button)

        profile = QFrame()
        profile.setStyleSheet("QFrame { border-top: 1px solid #29312b; }")
        profile_row = QHBoxLayout(profile)
        profile_row.setContentsMargins(6, 12, 4, 0)
        profile_text = QVBoxLayout()
        profile_text.setSpacing(1)
        self.profile_model = QLabel(self.model.display_name)
        self.profile_model.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.profile_mode = QLabel(self.model.mode_label)
        self.profile_mode.setObjectName("Muted")
        profile_text.addWidget(self.profile_model)
        profile_text.addWidget(self.profile_mode)
        settings_button = QPushButton("Edit")
        settings_button.setObjectName("GhostButton")
        settings_button.setToolTip("Connection settings")
        settings_button.setAccessibleName("Connection settings")
        settings_button.setFixedWidth(42)
        settings_button.clicked.connect(self.change_connection_requested)
        profile_row.addLayout(profile_text, 1)
        profile_row.addWidget(settings_button)
        side.addWidget(profile)

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(0)
        header = QWidget()
        header.setFixedHeight(58)
        header.setStyleSheet("border-bottom:1px solid #29312b")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(20, 0, 18, 0)
        self.project_title = QLabel("No project selected")
        self.project_title.setObjectName("PageTitle")
        self.model_combo = QComboBox()
        for profile_item in self.models:
            self.model_combo.addItem(profile_item.display_name, profile_item)
        selected_index = next(
            (index for index, item in enumerate(self.models) if item.name == self.model.name), 0
        )
        self.model_combo.setCurrentIndex(selected_index)
        self.model_combo.currentIndexChanged.connect(self._model_changed)
        self.capability_pill = QLabel(self.model.mode_label)
        self.capability_pill.setObjectName("CapabilityPill")
        self.capability_pill.setFixedHeight(30)
        self.model_combo.setFixedHeight(34)
        header_row.addWidget(self.project_title)
        header_row.addStretch(1)
        header_row.addWidget(self.model_combo)
        header_row.addWidget(self.capability_pill)
        center_layout.addWidget(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.conversation_host = QWidget()
        self.conversation_layout = QVBoxLayout(self.conversation_host)
        self.conversation_layout.setContentsMargins(32, 28, 32, 24)
        self.conversation_layout.setSpacing(16)
        self.conversation_layout.addWidget(EmptyConversation(), 1)
        self.scroll.setWidget(self.conversation_host)
        center_layout.addWidget(self.scroll, 1)

        composer_frame = QWidget()
        composer_layout = QVBoxLayout(composer_frame)
        composer_layout.setContentsMargins(28, 8, 28, 22)
        composer_layout.setSpacing(7)
        self.composer = Composer()
        self.composer.setPlaceholderText("Ask Nexora to inspect, change, test, or /image…")
        self.composer.setAccessibleName("Task prompt")
        self.composer.setMinimumHeight(84)
        self.composer.setMaximumHeight(170)
        self.composer.submit_requested.connect(self.send_prompt)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        image_hint = QLabel("Enter to send · Shift+Enter for newline · /image for visuals")
        image_hint.setObjectName("Muted")
        self.cancel_button = QPushButton("Stop")
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self.cancel_task)
        self.send_button = QPushButton("Send")
        self.send_button.setObjectName("PrimaryButton")
        self.send_button.clicked.connect(self.send_prompt)
        action_row.addWidget(image_hint)
        action_row.addStretch(1)
        action_row.addWidget(self.cancel_button)
        action_row.addWidget(self.send_button)
        self.task_status = QLabel("")
        self.task_status.setObjectName("Muted")
        composer_layout.addWidget(self.composer)
        composer_layout.addLayout(action_row)
        composer_layout.addWidget(self.task_status)
        center_layout.addWidget(composer_frame)

        inspector = QWidget()
        inspector.setObjectName("Inspector")
        inspector.setMinimumWidth(250)
        inspector.setMaximumWidth(380)
        inspector_layout = QVBoxLayout(inspector)
        inspector_layout.setContentsMargins(14, 12, 14, 12)
        inspector_layout.setSpacing(8)
        tabs = QTabWidget()
        activity_page = QWidget()
        self.activity_layout = QVBoxLayout(activity_page)
        self.activity_layout.setContentsMargins(2, 8, 2, 2)
        self.activity_layout.setSpacing(2)
        self.activity_layout.addWidget(ActivityRow("Ready", "Tool activity appears here."))
        self.activity_layout.addStretch(1)
        self.file_tree = QTreeView()
        self.file_tree.setHeaderHidden(True)
        self.file_tree.setAnimated(True)
        tabs.addTab(activity_page, "Activity")
        tabs.addTab(self.file_tree, "Files")
        inspector_layout.addWidget(tabs)

        splitter.addWidget(sidebar)
        splitter.addWidget(center)
        splitter.addWidget(inspector)
        splitter.setSizes([238, 780, 300])
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter)
        self._update_enabled_state()

    def _reload_projects(self, select_id: int | None = None) -> None:
        self.projects = self.storage.list_projects()
        self.project_list.blockSignals(True)
        self.project_list.clear()
        for project in self.projects:
            self.project_list.addItem(project.name)
        if self.projects:
            row = next(
                (index for index, project in enumerate(self.projects) if project.id == select_id), 0
            )
            self.project_list.setCurrentRow(row)
            self.project_list.blockSignals(False)
            self._select_project(row)
        else:
            self.project_list.blockSignals(False)
            self._select_project(-1)

    @Slot()
    def add_project(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Add project folder")
        if not selected:
            return
        try:
            project = self.storage.add_project(Path(selected))
        except Exception as error:
            QMessageBox.warning(self, "Could not add project", str(error))
            return
        self._reload_projects(project.id)

    @Slot(int)
    def _select_project(self, row: int) -> None:
        if row < 0 or row >= len(self.projects):
            self.project = None
            self.project_title.setText("No project selected")
            self._set_file_root(None)
            self._update_enabled_state()
            return
        self.project = self.projects[row]
        self.storage.touch_project(self.project.id)
        self.project_title.setText(self.project.name)
        self._set_file_root(Path(self.project.path))
        self.new_task()
        self._update_enabled_state()

    def _set_file_root(self, root: Path | None) -> None:
        if root is None:
            self.file_tree.setModel(None)
            self._file_model = None
            return
        model = QFileSystemModel(self.file_tree)
        model.setRootPath(str(root))
        model.setNameFilterDisables(False)
        self.file_tree.setModel(model)
        self.file_tree.setRootIndex(model.index(str(root)))
        for column in range(1, model.columnCount()):
            self.file_tree.hideColumn(column)
        self._file_model = model

    @Slot()
    def new_task(self) -> None:
        if self._worker_thread is not None:
            return
        self.conversation_id = None
        self.messages = []
        self._clear_conversation()
        self.task_status.setText("")
        self.composer.setFocus()

    def _clear_conversation(self) -> None:
        while self.conversation_layout.count():
            item = self.conversation_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()
        self.conversation_layout.addWidget(EmptyConversation(), 1)

    def _remove_empty_state(self) -> None:
        if self.messages:
            return
        while self.conversation_layout.count():
            item = self.conversation_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()
        self.conversation_layout.addStretch(1)

    def _append_message(self, message: Message, persist: bool = True) -> None:
        if not self.messages:
            self._remove_empty_state()
        self.messages.append(message)
        bubble = MessageBubble(message.role, message.content, message.attachment_path)
        self.conversation_layout.insertWidget(max(0, self.conversation_layout.count() - 1), bubble)
        if persist and self.conversation_id is not None:
            self.storage.save_message(self.conversation_id, message)
        QApplication.processEvents()
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    @Slot()
    def send_prompt(self) -> None:
        if self.project is None or self._worker_thread is not None:
            return
        prompt = self.composer.toPlainText().strip()
        if not prompt:
            self.task_status.setText("Write a task first. The composer is still ready.")
            self.composer.setFocus()
            return
        if self.conversation_id is None:
            title = prompt.replace("\n", " ")[:64]
            self.conversation_id = self.storage.create_conversation(self.project.id, title)
        history = list(self.messages)
        self.composer.clear()
        self._append_message(Message(role="user", content=prompt))
        self._start_worker(prompt, history)

    def _start_worker(self, prompt: str, history: list[Message]) -> None:
        assert self.project is not None
        cancel_event = Event()
        thread = QThread(self)
        worker = AgentWorker(
            service=self.service,
            prompt=prompt,
            history=history,
            model=self.model,
            image_models=[m for m in self.models if Capability.IMAGE in m.capabilities],
            project_root=Path(self.project.path),
            cancel_event=cancel_event,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.status.connect(self.task_status.setText)
        worker.tool_event.connect(self._tool_event)
        worker.approval_requested.connect(self._request_approval)
        worker.completed.connect(self._task_completed)
        worker.failed.connect(self._task_failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._worker_finished)
        self._worker_thread = thread
        self._cancel_event = cancel_event
        self._update_enabled_state()
        thread.start()

    @Slot(object)
    def _request_approval(self, request: ApprovalRequest) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(request.title)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("Allow Nexora to run this command in the selected project?")
        box.setDetailedText(request.detail)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        request.accepted = box.exec() == QMessageBox.StandardButton.Yes
        request.ready.set()

    @Slot(str, object, object)
    def _tool_event(self, name: str, arguments: dict[str, Any], result: dict[str, Any]) -> None:
        detail = str(arguments.get("path") or arguments.get("command") or "")[:120]
        row = ActivityRow(
            name.replace("_", " ").title(), detail or "Completed", bool(result.get("ok"))
        )
        self.activity_layout.insertWidget(max(0, self.activity_layout.count() - 1), row)
        if name in {"write_file", "edit_file"} and self.project:
            self._set_file_root(Path(self.project.path))

    @Slot(str, object)
    def _task_completed(self, text: str, attachment: str | None) -> None:
        self._append_message(Message(role="assistant", content=text, attachment_path=attachment))
        self.task_status.setText("Done")

    @Slot(str)
    def _task_failed(self, message: str) -> None:
        self._append_message(
            Message(
                role="assistant",
                content=f"**Task stopped safely.**\n\n{message}\n\nYour prompt is preserved above so you can retry.",
            )
        )
        self.task_status.setText("Needs attention")

    @Slot()
    def _worker_finished(self) -> None:
        self._worker_thread = None
        self._cancel_event = None
        self._update_enabled_state()
        self.composer.setFocus()

    @Slot()
    def cancel_task(self) -> None:
        if self._cancel_event:
            self._cancel_event.set()
            self.task_status.setText("Stopping after the current API call…")
            self.cancel_button.setEnabled(False)

    @Slot(int)
    def _model_changed(self, index: int) -> None:
        profile = self.model_combo.itemData(index)
        if isinstance(profile, ModelProfile):
            self.model = profile
            self.capability_pill.setText(profile.mode_label)
            self.profile_model.setText(profile.display_name)
            self.profile_mode.setText(profile.mode_label)
            self.settings.write({"selected_model": profile.name})

    def _update_enabled_state(self) -> None:
        has_project = self.project is not None
        busy = self._worker_thread is not None
        self.composer.setEnabled(has_project and not busy)
        self.send_button.setEnabled(has_project and not busy)
        self.new_task_button.setEnabled(has_project and not busy)
        self.add_project_button.setEnabled(not busy)
        self.model_combo.setEnabled(not busy)
        self.cancel_button.setVisible(busy)
        self.cancel_button.setEnabled(busy)


class MainWindow(QStackedWidget):
    def __init__(self, settings: SettingsStore, storage: Storage) -> None:
        super().__init__()
        self.settings = settings
        self.storage = storage
        self.onboarding: OnboardingPage | None = None
        self.workspace: WorkspacePage | None = None
        self.setWindowTitle("Nexora")
        self.setMinimumSize(1060, 680)
        self.resize(1440, 900)
        self._show_onboarding()

    def _show_onboarding(self) -> None:
        page = OnboardingPage(self.settings.get_api_key())
        page.connected.connect(self._connection_ready)
        self.addWidget(page)
        self.setCurrentWidget(page)
        old = self.onboarding
        self.onboarding = page
        if old is not None:
            self.removeWidget(old)
            old.deleteLater()

    @Slot(str, object)
    def _connection_ready(self, api_key: str, selected: ModelProfile) -> None:
        persisted = self.settings.set_api_key(api_key)
        self.settings.write(
            {
                "selected_model": selected.name,
                "key_storage": "credential-manager" if persisted else "session",
            }
        )
        assert self.onboarding is not None
        models = self.onboarding.models
        try:
            service = GeminiService(api_key)
        except Exception as error:
            QMessageBox.warning(self, "Connection failed", str(error))
            return
        workspace = WorkspacePage(
            service=service,
            models=models,
            selected_model=selected,
            storage=self.storage,
            settings=self.settings,
        )
        workspace.change_connection_requested.connect(self._show_onboarding)
        self.addWidget(workspace)
        self.setCurrentWidget(workspace)
        old = self.workspace
        self.workspace = workspace
        if old is not None:
            self.removeWidget(old)
            old.deleteLater()
