from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Any

from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFileSystemModel,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from nexora.config import SettingsStore
from nexora.models import Capability, Conversation, Message, ModelProfile, Project
from nexora.services.gemini import GeminiService, NexoraError
from nexora.services.storage import Storage
from nexora.ui.onboarding import OnboardingPage
from nexora.ui.widgets import (
    ActivityRow,
    AnimatedNexoraMark,
    Composer,
    ConversationHistoryRow,
    EmptyConversation,
    MessageBubble,
    RunningTaskCard,
)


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
        approval_mode: str = "ask",
    ) -> None:
        super().__init__()
        self.service = service
        self.prompt = prompt
        self.history = history
        self.model = model
        self.image_models = image_models
        self.project_root = project_root
        self.cancel_event = cancel_event
        self.approval_mode = approval_mode

    def _approve(self, title: str, detail: str) -> bool:
        if self.approval_mode == "full_access":
            self.status.emit("Command auto-approved for this session")
            return True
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


class WorkspaceSettingsDialog(QDialog):
    def __init__(
        self,
        *,
        project_path: str,
        approval_mode: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.change_connection = False
        self.setWindowTitle("Nexora settings")
        self.setModal(True)
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        title = QLabel("Workspace settings")
        title.setObjectName("DialogTitle")
        helper = QLabel(
            "Choose how command approvals work. This setting applies to new tasks in this app session."
        )
        helper.setObjectName("Muted")
        helper.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(helper)

        folder_label = QLabel("ACTIVE PROJECT FOLDER")
        folder_label.setObjectName("SectionLabel")
        folder_path = QLabel(project_path or "No project selected")
        folder_path.setObjectName("PathWell")
        folder_path.setWordWrap(True)
        folder_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(folder_label)
        layout.addWidget(folder_path)

        approval_label = QLabel("COMMAND APPROVALS")
        approval_label.setObjectName("SectionLabel")
        layout.addWidget(approval_label)

        self.ask_radio = QRadioButton("Ask before every shell command")
        ask_help = QLabel("Recommended. You review the exact command before it runs.")
        ask_help.setObjectName("Muted")
        ask_help.setContentsMargins(24, 0, 0, 6)
        self.full_access_radio = QRadioButton("Full access for this session")
        full_help = QLabel(
            "Commands run without another prompt. File tools stay inside the selected project, "
            "but shell commands can affect files outside it."
        )
        full_help.setObjectName("WarningText")
        full_help.setWordWrap(True)
        full_help.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(self.ask_radio)
        layout.addWidget(ask_help)
        layout.addWidget(self.full_access_radio)
        layout.addWidget(full_help)
        if approval_mode == "full_access":
            self.full_access_radio.setChecked(True)
        else:
            self.ask_radio.setChecked(True)

        connection_row = QHBoxLayout()
        connection_copy = QLabel("Gemini connection")
        connection_copy.setObjectName("Muted")
        change_key_button = QPushButton("Change API key")
        change_key_button.clicked.connect(self._request_connection_change)
        connection_row.addWidget(connection_copy)
        connection_row.addStretch(1)
        connection_row.addWidget(change_key_button)
        layout.addLayout(connection_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save_button is not None:
            save_button.setObjectName("PrimaryButton")
        layout.addWidget(buttons)

    @property
    def approval_mode(self) -> str:
        return "full_access" if self.full_access_radio.isChecked() else "ask"

    @Slot()
    def _request_connection_change(self) -> None:
        self.change_connection = True
        self.accept()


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
        self.conversations: list[Conversation] = []
        self.project: Project | None = None
        self.conversation_id: int | None = None
        self.messages: list[Message] = []
        self._worker_thread: QThread | None = None
        self._worker: AgentWorker | None = None
        self._cancel_event: Event | None = None
        self._file_model: QFileSystemModel | None = None
        self._running_card: RunningTaskCard | None = None
        self._pending_prompts: deque[str] = deque()
        self.approval_mode = "ask"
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
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(6, 1, 6, 10)
        brand_row.setSpacing(8)
        brand_row.addWidget(AnimatedNexoraMark(24))
        logo = QLabel("NEXORA")
        logo.setObjectName("BrandMark")
        brand_row.addWidget(logo)
        brand_row.addStretch(1)
        self.new_task_button = QPushButton("New task")
        self.new_task_button.clicked.connect(self.new_task)
        project_label = QLabel("PROJECTS")
        project_label.setObjectName("SectionLabel")
        project_label.setContentsMargins(8, 14, 0, 0)
        self.project_list = QListWidget()
        self.project_list.setMaximumHeight(150)
        self.project_list.currentRowChanged.connect(self._select_project)
        self.add_project_button = QPushButton("Add project folder")
        self.add_project_button.setObjectName("GhostButton")
        self.add_project_button.clicked.connect(self.add_project)
        side.addLayout(brand_row)
        side.addWidget(self.new_task_button)
        side.addWidget(project_label)
        side.addWidget(self.project_list)
        side.addWidget(self.add_project_button)

        history_label = QLabel("HISTORY")
        history_label.setObjectName("SectionLabel")
        history_label.setContentsMargins(8, 14, 0, 0)
        self.history_empty = QLabel("Select a project to see its task history.")
        self.history_empty.setObjectName("Muted")
        self.history_empty.setWordWrap(True)
        self.history_empty.setContentsMargins(8, 6, 8, 0)
        self.conversation_list = QListWidget()
        self.conversation_list.setObjectName("ConversationList")
        self.conversation_list.currentRowChanged.connect(self._select_conversation)
        self.conversation_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.conversation_list.customContextMenuRequested.connect(
            self._show_conversation_context_menu
        )
        self.rename_task_action = QAction("Rename task", self.conversation_list)
        self.rename_task_action.setShortcut(QKeySequence("F2"))
        self.rename_task_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self.rename_task_action.triggered.connect(self._rename_selected_conversation)
        self.delete_task_action = QAction("Delete task", self.conversation_list)
        self.delete_task_action.setShortcut(QKeySequence.StandardKey.Delete)
        self.delete_task_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self.delete_task_action.triggered.connect(self._confirm_delete_selected_conversation)
        self.conversation_list.addActions(
            [self.rename_task_action, self.delete_task_action]
        )
        side.addWidget(history_label)
        side.addWidget(self.history_empty)
        side.addWidget(self.conversation_list, 1)

        profile = QFrame()
        profile.setStyleSheet("QFrame { border-top: 1px solid #29312b; }")
        profile_layout = QVBoxLayout(profile)
        profile_layout.setContentsMargins(6, 12, 4, 0)
        profile_layout.setSpacing(4)
        profile_row = QHBoxLayout()
        profile_row.setSpacing(6)
        self.profile_model = QLabel(self.model.display_name)
        self.profile_model.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.profile_mode = QLabel(f"{self.model.mode_label} · Ask approval")
        self.profile_mode.setObjectName("Muted")
        self.profile_mode.setWordWrap(True)
        self.settings_button = QPushButton("Settings")
        self.settings_button.setObjectName("GhostButton")
        self.settings_button.setToolTip("Workspace, approval, and Gemini settings")
        self.settings_button.setAccessibleName("Workspace settings")
        self.settings_button.setFixedWidth(68)
        self.settings_button.clicked.connect(self.open_workspace_settings)
        profile_row.addWidget(self.profile_model, 1)
        profile_row.addWidget(self.settings_button)
        profile_layout.addLayout(profile_row)
        profile_layout.addWidget(self.profile_mode)
        side.addWidget(profile)

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(0)
        header = QWidget()
        header.setFixedHeight(72)
        header.setStyleSheet("border-bottom:1px solid #29312b")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(20, 9, 18, 9)
        project_identity = QVBoxLayout()
        project_identity.setSpacing(2)
        self.project_title = QLabel("No project selected")
        self.project_title.setObjectName("PageTitle")
        self.project_path = QLabel("Add a project folder to begin")
        self.project_path.setObjectName("ProjectPath")
        self.project_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.project_path.setMinimumWidth(0)
        self.project_path.setMaximumWidth(520)
        project_identity.addWidget(self.project_title)
        project_identity.addWidget(self.project_path)
        self.model_combo = QComboBox()
        for profile_item in self.models:
            self.model_combo.addItem(profile_item.choice_label, profile_item)
        selected_index = next(
            (index for index, item in enumerate(self.models) if item.name == self.model.name), 0
        )
        self.model_combo.setCurrentIndex(selected_index)
        self.model_combo.currentIndexChanged.connect(self._model_changed)
        self.capability_pill = QLabel(self.model.mode_label)
        self.capability_pill.setObjectName("CapabilityPill")
        self.capability_pill.setFixedHeight(30)
        self.model_combo.setFixedHeight(34)
        header_row.addLayout(project_identity, 1)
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
        composer_layout.setContentsMargins(28, 8, 28, 14)
        composer_layout.setSpacing(7)
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.task_status = QLabel("Ready")
        self.task_status.setObjectName("ComposerStatus")
        self.queue_status = QLabel("")
        self.queue_status.setObjectName("Muted")
        status_row.addWidget(self.task_status)
        status_row.addStretch(1)
        status_row.addWidget(self.queue_status)
        self.composer = Composer()
        self.composer.setPlaceholderText("Ask Nexora to inspect, change, test, or /image…")
        self.composer.setAccessibleName("Task prompt")
        self.composer.setMinimumHeight(84)
        self.composer.setMaximumHeight(170)
        self.composer.submit_requested.connect(self.send_prompt)
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        image_hint = QLabel("Enter to send  ·  Shift+Enter for newline  ·  /image for visuals")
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
        composer_layout.addLayout(status_row)
        composer_layout.addWidget(self.composer)
        composer_layout.addLayout(action_row)
        center_layout.addWidget(composer_frame)

        inspector = QWidget()
        inspector.setObjectName("Inspector")
        inspector.setMinimumWidth(250)
        inspector.setMaximumWidth(380)
        inspector_layout = QVBoxLayout(inspector)
        inspector_layout.setContentsMargins(14, 12, 14, 12)
        inspector_layout.setSpacing(8)
        self.inspector_tabs = QTabWidget()
        activity_page = QWidget()
        self.activity_layout = QVBoxLayout(activity_page)
        self.activity_layout.setContentsMargins(2, 8, 2, 2)
        self.activity_layout.setSpacing(2)
        self.activity_layout.addWidget(ActivityRow("Ready", "Tool activity appears here."))
        self.activity_layout.addStretch(1)
        self.file_tree = QTreeView()
        self.file_tree.setHeaderHidden(True)
        self.file_tree.setAnimated(True)
        queue_page = QWidget()
        queue_layout = QVBoxLayout(queue_page)
        queue_layout.setContentsMargins(2, 8, 2, 2)
        queue_layout.setSpacing(8)
        self.queue_empty = QLabel(
            "No queued tasks. Send another prompt while Nexora is working to add it here."
        )
        self.queue_empty.setObjectName("Muted")
        self.queue_empty.setWordWrap(True)
        self.queue_list = QListWidget()
        self.queue_list.setObjectName("QueueList")
        self.clear_queue_button = QPushButton("Clear queued tasks")
        self.clear_queue_button.setObjectName("GhostButton")
        self.clear_queue_button.clicked.connect(self.clear_queue)
        queue_layout.addWidget(self.queue_empty)
        queue_layout.addWidget(self.queue_list, 1)
        queue_layout.addWidget(self.clear_queue_button)

        self.inspector_tabs.addTab(activity_page, "Activity")
        self.inspector_tabs.addTab(self.file_tree, "Files")
        self.queue_tab_index = self.inspector_tabs.addTab(queue_page, "Queue")
        inspector_layout.addWidget(self.inspector_tabs)

        splitter.addWidget(sidebar)
        splitter.addWidget(center)
        splitter.addWidget(inspector)
        splitter.setSizes([238, 780, 300])
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter)
        self._refresh_queue()
        self._update_enabled_state()

    def _reload_projects(self, select_id: int | None = None) -> None:
        self.projects = self.storage.list_projects()
        self.project_list.blockSignals(True)
        self.project_list.clear()
        for project in self.projects:
            item = QListWidgetItem(project.name)
            item.setToolTip(project.path)
            item.setData(Qt.ItemDataRole.UserRole, project.path)
            self.project_list.addItem(item)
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
            self.project_path.setText("Add a project folder to begin")
            self.project_path.setToolTip("")
            self._set_file_root(None)
            self.conversation_id = None
            self.messages = []
            self._reload_conversations()
            self._clear_conversation()
            self._update_enabled_state()
            return
        self.project = self.projects[row]
        self.storage.touch_project(self.project.id)
        self.project_title.setText(self.project.name)
        self.project_path.setText(self.project.path)
        self.project_path.setToolTip(self.project.path)
        self._set_file_root(Path(self.project.path))
        self._reload_conversations(open_latest=True)
        self._update_enabled_state()

    def _reload_conversations(
        self,
        select_id: int | None = None,
        *,
        open_latest: bool = False,
    ) -> None:
        self.conversations = (
            self.storage.list_conversations(self.project.id) if self.project is not None else []
        )
        self.conversation_list.blockSignals(True)
        self.conversation_list.clear()
        for conversation in self.conversations:
            try:
                updated = datetime.fromisoformat(conversation.updated_at).astimezone()
                updated_label = updated.strftime("%b %d · %H:%M")
            except ValueError:
                updated_label = "Saved locally"
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 48))
            preview = conversation.last_message or conversation.title
            item.setToolTip(f"{preview}\n\nRight-click to rename or delete this task.")
            item.setData(Qt.ItemDataRole.UserRole, conversation.id)
            self.conversation_list.addItem(item)
            self.conversation_list.setItemWidget(
                item,
                ConversationHistoryRow(
                    conversation.title,
                    f"{conversation.message_count} messages · {updated_label}",
                ),
            )

        row = -1
        if self.conversations:
            if select_id is not None:
                row = next(
                    (
                        index
                        for index, conversation in enumerate(self.conversations)
                        if conversation.id == select_id
                    ),
                    -1,
                )
            elif open_latest:
                row = 0
        self.conversation_list.setCurrentRow(row)
        self.conversation_list.blockSignals(False)
        self.history_empty.setText(
            "No tasks in this project yet. Start one with New task."
            if self.project is not None
            else "Select a project to see its task history."
        )
        self.history_empty.setVisible(not self.conversations)
        self.conversation_list.setVisible(bool(self.conversations))
        self._update_enabled_state()

        if open_latest:
            if row >= 0:
                self._select_conversation(row)
            else:
                self.new_task()

    @Slot(int)
    def _select_conversation(self, row: int) -> None:
        if self._worker_thread is not None or row < 0 or row >= len(self.conversations):
            return
        conversation = self.conversations[row]
        self.conversation_id = conversation.id
        loaded = self.storage.load_messages(conversation.id)
        self.messages = []
        while self.conversation_layout.count():
            item = self.conversation_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()
        self.conversation_layout.addStretch(1)
        for message in loaded:
            self._append_message(message, persist=False)
        if not loaded:
            self._clear_conversation()
        self.task_status.setText(f"Ready · resumed {len(loaded)} messages")
        self.activity_layout.insertWidget(
            max(0, self.activity_layout.count() - 1),
            ActivityRow("Task resumed", f"{len(loaded)} messages loaded from this project"),
        )
        self._defer_scroll_to_bottom()

    def _current_conversation(self) -> Conversation | None:
        row = self.conversation_list.currentRow()
        if row < 0 or row >= len(self.conversations):
            return None
        return self.conversations[row]

    @Slot(object)
    def _show_conversation_context_menu(self, position: object) -> None:
        if self._worker_thread is not None:
            return
        item = self.conversation_list.itemAt(position)
        if item is None:
            return
        self.conversation_list.setCurrentItem(item)
        menu = QMenu(self)
        menu.setObjectName("HistoryContextMenu")
        menu.addAction(self.rename_task_action)
        menu.addSeparator()
        menu.addAction(self.delete_task_action)
        menu.exec(self.conversation_list.viewport().mapToGlobal(position))

    @Slot()
    def _rename_selected_conversation(self) -> None:
        conversation = self._current_conversation()
        if conversation is None or self.project is None or self._worker_thread is not None:
            return
        candidate = conversation.title
        while True:
            title, accepted = QInputDialog.getText(
                self,
                "Rename task",
                "Task name",
                text=candidate,
            )
            if not accepted:
                return
            candidate = title
            try:
                self.storage.rename_conversation(
                    conversation.id,
                    self.project.id,
                    title,
                )
            except ValueError as error:
                QMessageBox.warning(self, "Could not rename task", str(error))
                continue
            except Exception as error:
                QMessageBox.warning(self, "Could not rename task", str(error))
                return
            self._reload_conversations(select_id=conversation.id)
            self.task_status.setText("Task renamed · history saved locally")
            return

    @Slot()
    def _confirm_delete_selected_conversation(self) -> None:
        conversation = self._current_conversation()
        if conversation is None or self.project is None or self._worker_thread is not None:
            return
        box = QMessageBox(self)
        box.setWindowTitle("Delete task")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(f'Delete "{conversation.title}"?')
        box.setInformativeText(
            f"This permanently deletes {conversation.message_count} messages from Nexora history. "
            "Files and project changes stay on disk."
        )
        delete_button = box.addButton("Delete task", QMessageBox.ButtonRole.DestructiveRole)
        delete_button.setObjectName("DangerButton")
        cancel_button = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel_button)
        box.setEscapeButton(cancel_button)
        box.exec()
        if box.clickedButton() is not delete_button:
            return
        self._delete_conversation(conversation)

    def _delete_conversation(self, conversation: Conversation) -> None:
        if self.project is None:
            return
        was_active = conversation.id == self.conversation_id
        active_id = None if was_active else self.conversation_id
        try:
            self.storage.delete_conversation(conversation.id, self.project.id)
        except Exception as error:
            QMessageBox.warning(self, "Could not delete task", str(error))
            return
        if was_active:
            self.conversation_id = None
            self.messages = []
            self._reload_conversations(open_latest=True)
            outcome = (
                "Task deleted · opened the previous task"
                if self.conversations
                else "Task deleted · ready for a new task"
            )
        else:
            self._reload_conversations(select_id=active_id)
            outcome = "Task deleted"
        self.task_status.setText(outcome)
        self.activity_layout.insertWidget(
            max(0, self.activity_layout.count() - 1),
            ActivityRow("Task deleted", conversation.title),
        )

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
        self.conversation_list.blockSignals(True)
        self.conversation_list.setCurrentRow(-1)
        self.conversation_list.blockSignals(False)
        self.conversation_id = None
        self.messages = []
        self._clear_conversation()
        self.task_status.setText("Ready · new task")
        self.composer.setFocus()

    def _clear_conversation(self) -> None:
        while self.conversation_layout.count():
            item = self.conversation_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()
        self.conversation_layout.addWidget(
            EmptyConversation(self.project.name if self.project is not None else ""), 1
        )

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
        bubble.content_height_changed.connect(self._defer_scroll_to_bottom)
        self.conversation_layout.insertWidget(max(0, self.conversation_layout.count() - 1), bubble)
        if persist and self.conversation_id is not None:
            self.storage.save_message(self.conversation_id, message)
            self._reload_conversations(select_id=self.conversation_id)
        QApplication.processEvents()
        self._scroll_to_bottom()
        self._defer_scroll_to_bottom()

    @Slot()
    def _defer_scroll_to_bottom(self) -> None:
        QTimer.singleShot(0, self._scroll_to_bottom)

    @Slot()
    def _scroll_to_bottom(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    @Slot()
    def send_prompt(self) -> None:
        if self.project is None:
            return
        prompt = self.composer.toPlainText().strip()
        if not prompt:
            self.task_status.setText("Write a task first. The composer is still ready.")
            self.composer.setFocus()
            return
        self.composer.clear()
        if self._worker_thread is not None:
            self._pending_prompts.append(prompt)
            self._refresh_queue()
            self.task_status.setText(
                f"Nexora is working · {len(self._pending_prompts)} task(s) queued"
            )
            self.activity_layout.insertWidget(
                max(0, self.activity_layout.count() - 1),
                ActivityRow("Task queued", prompt.replace("\n", " ")[:120]),
            )
            self.composer.setFocus()
            return
        self._begin_prompt(prompt)

    def _begin_prompt(self, prompt: str) -> None:
        assert self.project is not None
        if self.conversation_id is None:
            title = prompt.replace("\n", " ")[:64]
            self.conversation_id = self.storage.create_conversation(self.project.id, title)
        history = list(self.messages)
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
            approval_mode=self.approval_mode,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.status.connect(self._set_task_status)
        worker.tool_event.connect(self._tool_event)
        worker.approval_requested.connect(self._request_approval)
        worker.completed.connect(self._task_completed)
        worker.failed.connect(self._task_failed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._worker_finished)
        self._worker_thread = thread
        self._worker = worker
        self._cancel_event = cancel_event
        self._running_card = RunningTaskCard(self.model.display_name, self.project.name)
        self.conversation_layout.insertWidget(
            max(0, self.conversation_layout.count() - 1), self._running_card
        )
        self._set_task_status("Sending your task to Gemini")
        self._update_enabled_state()
        thread.start()

    @Slot(str)
    def _set_task_status(self, status: str) -> None:
        safe_status = status.replace("_", " ")
        self.task_status.setText(safe_status)
        if self._running_card is not None:
            self._running_card.set_status(safe_status)

    @Slot(object)
    def _request_approval(self, request: ApprovalRequest) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(request.title)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText("Allow Nexora to run this command in the selected project?")
        box.setInformativeText(
            "Review the exact command below. Allowing it runs once; denying it keeps the task safe."
        )
        box.setDetailedText(request.detail)
        allow_button = box.addButton("Allow once", QMessageBox.ButtonRole.AcceptRole)
        deny_button = box.addButton("Deny", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(deny_button)
        box.exec()
        request.accepted = box.clickedButton() is allow_button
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
        self._remove_running_card()
        self._append_message(Message(role="assistant", content=text, attachment_path=attachment))
        self.task_status.setText("Done")

    @Slot(str)
    def _task_failed(self, message: str) -> None:
        self._remove_running_card()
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
        self._worker = None
        self._cancel_event = None
        if self._pending_prompts and self.project is not None:
            prompt = self._pending_prompts.popleft()
            self._refresh_queue()
            self._begin_prompt(prompt)
            return
        self._update_enabled_state()
        if self.task_status.text() == "Done":
            QTimer.singleShot(1800, self._set_ready_if_idle)
        self.composer.setFocus()

    def _remove_running_card(self) -> None:
        if self._running_card is None:
            return
        self._running_card.finish()
        self._running_card.setParent(None)
        self._running_card.deleteLater()
        self._running_card = None

    @Slot()
    def _set_ready_if_idle(self) -> None:
        if self._worker_thread is None:
            self.task_status.setText("Ready")

    @Slot()
    def clear_queue(self) -> None:
        self._pending_prompts.clear()
        self._refresh_queue()
        if self._worker_thread is not None:
            self.task_status.setText("Current task is still running · queue cleared")

    def _refresh_queue(self) -> None:
        self.queue_list.clear()
        for index, prompt in enumerate(self._pending_prompts, start=1):
            summary = prompt.replace("\n", " ").strip()
            item = QListWidgetItem(f"{index}. {summary[:96]}")
            item.setToolTip(prompt)
            self.queue_list.addItem(item)
        count = len(self._pending_prompts)
        self.queue_empty.setVisible(count == 0)
        self.queue_list.setVisible(count > 0)
        self.clear_queue_button.setEnabled(count > 0)
        self.inspector_tabs.setTabText(
            self.queue_tab_index, f"Queue ({count})" if count else "Queue"
        )
        self.queue_status.setText(f"{count} queued" if count else "")

    @Slot()
    def open_workspace_settings(self) -> None:
        if self._worker_thread is not None:
            return
        dialog = WorkspaceSettingsDialog(
            project_path=self.project.path if self.project else "",
            approval_mode=self.approval_mode,
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.approval_mode = dialog.approval_mode
        self.profile_mode.setText(
            f"{self.model.mode_label} · "
            f"{'Full access' if self.approval_mode == 'full_access' else 'Ask approval'}"
        )
        if dialog.change_connection:
            self.change_connection_requested.emit()

    @Slot()
    def cancel_task(self) -> None:
        if self._cancel_event:
            self._cancel_event.set()
            self._set_task_status("Stopping after the current API call…")
            self.cancel_button.setEnabled(False)

    @Slot(int)
    def _model_changed(self, index: int) -> None:
        profile = self.model_combo.itemData(index)
        if isinstance(profile, ModelProfile):
            self.model = profile
            self.capability_pill.setText(profile.mode_label)
            self.profile_model.setText(profile.display_name)
            self.profile_mode.setText(
                f"{profile.mode_label} · "
                f"{'Full access' if self.approval_mode == 'full_access' else 'Ask approval'}"
            )
            self.settings.write({"selected_model": profile.name})

    def _update_enabled_state(self) -> None:
        has_project = self.project is not None
        busy = self._worker_thread is not None
        self.composer.setEnabled(has_project)
        self.send_button.setEnabled(has_project)
        self.send_button.setText("Queue" if busy else "Send")
        self.send_button.setToolTip(
            "Add this task to the queue" if busy else "Send task to Nexora"
        )
        self.new_task_button.setEnabled(has_project and not busy)
        self.add_project_button.setEnabled(not busy)
        self.project_list.setEnabled(not busy)
        self.conversation_list.setEnabled(not busy)
        has_history_selection = has_project and self.conversation_list.currentRow() >= 0
        self.rename_task_action.setEnabled(has_history_selection and not busy)
        self.delete_task_action.setEnabled(has_history_selection and not busy)
        self.model_combo.setEnabled(not busy)
        self.settings_button.setEnabled(not busy)
        self.settings_button.setToolTip(
            "Stop the current task before changing settings"
            if busy
            else "Workspace, approval, and Gemini settings"
        )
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
