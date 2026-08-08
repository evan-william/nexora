import os
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from nexora.config import AppPaths, SettingsStore  # noqa: E402
from nexora.models import Capability, ModelProfile  # noqa: E402
from nexora.services.storage import Storage  # noqa: E402
from nexora.ui.main_window import (  # noqa: E402
    AgentWorker,
    WorkspacePage,
    WorkspaceSettingsDialog,
)


class FakeAgentService:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def run_agent(self, **kwargs) -> str:
        prompt = kwargs["prompt"]
        self.prompts.append(prompt)
        kwargs["on_status"]("Thinking")
        time.sleep(0.05)
        return f"Finished: {prompt}"


def _model() -> ModelProfile:
    return ModelProfile(
        name="models/gemini-test",
        display_name="Gemini Test",
        description="Offline workspace lifecycle fixture",
        capabilities=frozenset({Capability.TEXT, Capability.TOOLS}),
    )


def test_workspace_worker_survives_and_runs_queued_prompts(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    project_folder = tmp_path / "selected-project"
    project_folder.mkdir()
    paths = AppPaths(
        data_dir=tmp_path,
        settings_file=tmp_path / "settings.json",
        database_file=tmp_path / "nexora.db",
    )
    storage = Storage(paths.database_file)
    storage.add_project(project_folder)
    service = FakeAgentService()
    model = _model()
    page = WorkspacePage(
        service=service,
        models=[model],
        selected_model=model,
        storage=storage,
        settings=SettingsStore(paths),
    )

    page.composer.setPlainText("first task")
    page.send_prompt()
    assert page._worker is not None
    assert page._running_card is not None
    assert page.project_path.text() == str(project_folder.resolve())

    page.composer.setPlainText("second task")
    page.send_prompt()
    assert list(page._pending_prompts) == ["second task"]
    assert page.send_button.text() == "Queue"

    deadline = time.monotonic() + 3
    while (page._worker_thread is not None or page._pending_prompts) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)

    assert service.prompts == ["first task", "second task"]
    assert [(message.role, message.content) for message in page.messages] == [
        ("user", "first task"),
        ("assistant", "Finished: first task"),
        ("user", "second task"),
        ("assistant", "Finished: second task"),
    ]
    assert page._worker_thread is None
    assert page._worker is None
    assert page._running_card is None
    assert page.send_button.text() == "Send"
    scroll_bar = page.scroll.verticalScrollBar()
    assert scroll_bar.value() == scroll_bar.maximum()
    page.close()

    resumed = WorkspacePage(
        service=FakeAgentService(),
        models=[model],
        selected_model=model,
        storage=storage,
        settings=SettingsStore(paths),
    )
    app.processEvents()
    assert resumed.conversation_list.count() == 1
    assert resumed.conversation_id is not None
    assert [(message.role, message.content) for message in resumed.messages] == [
        ("user", "first task"),
        ("assistant", "Finished: first task"),
        ("user", "second task"),
        ("assistant", "Finished: second task"),
    ]
    assert "resumed 4 messages" in resumed.task_status.text()

    resumed.new_task()
    assert resumed.messages == []
    assert resumed.conversation_id is None
    assert resumed.conversation_list.count() == 1
    resumed.conversation_list.setCurrentRow(0)
    app.processEvents()
    assert len(resumed.messages) == 4

    with patch(
        "nexora.ui.main_window.QInputDialog.getText",
        return_value=("Renamed workflow", True),
    ):
        resumed._rename_selected_conversation()
    assert storage.list_conversations(resumed.project.id)[0].title == "Renamed workflow"
    assert resumed.conversation_list.count() == 1
    assert resumed.rename_task_action.shortcut().toString() == "F2"

    conversation = resumed._current_conversation()
    assert conversation is not None
    resumed._delete_conversation(conversation)
    assert storage.list_conversations(resumed.project.id) == []
    assert resumed.conversation_list.count() == 0
    assert resumed.conversation_id is None
    assert resumed.messages == []
    assert "ready for a new task" in resumed.task_status.text()
    resumed.close()


def test_full_access_worker_auto_approves_without_opening_dialog(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    model = _model()
    requests: list[object] = []
    statuses: list[str] = []
    worker = AgentWorker(
        service=FakeAgentService(),
        prompt="test",
        history=[],
        model=model,
        image_models=[],
        project_root=tmp_path,
        cancel_event=Event(),
        approval_mode="full_access",
    )
    worker.approval_requested.connect(requests.append)
    worker.status.connect(statuses.append)

    assert worker._approve("Run command", "pytest") is True
    app.processEvents()
    assert requests == []
    assert statuses == ["Command auto-approved for this session"]


def test_workspace_settings_exposes_project_and_session_approval(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    dialog = WorkspaceSettingsDialog(
        project_path=str(tmp_path),
        approval_mode="ask",
    )

    assert dialog.ask_radio.isChecked()
    dialog.full_access_radio.setChecked(True)
    assert dialog.approval_mode == "full_access"
    dialog.show()
    app.processEvents()
    dialog.close()
