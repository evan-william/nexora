from pathlib import Path

from PySide6.QtWidgets import QApplication

from nexora.config import AppPaths, SettingsStore
from nexora.models import Capability, Message, ModelProfile
from nexora.services.storage import Storage
from nexora.ui.main_window import WorkspacePage
from nexora.ui.onboarding import OnboardingPage
from nexora.ui.theme import app_stylesheet, dark_palette, install_fonts
from nexora.ui.widgets import RunningTaskCard

root = Path(__file__).resolve().parents[1]
artifacts = root / ".artifacts"
artifacts.mkdir(exist_ok=True)
app = QApplication([])
app.setStyle("Fusion")
install_fonts(app, root / "assets")
app.setPalette(dark_palette())
app.setStyleSheet(app_stylesheet())

onboarding = OnboardingPage()
onboarding.resize(1280, 800)
onboarding.show()
app.processEvents()
onboarding.grab().save(str(artifacts / "onboarding.png"))
onboarding.close()

project_folder = artifacts / "sample-project"
project_folder.mkdir(exist_ok=True)
(project_folder / "README.md").write_text("# Sample project\n", encoding="utf-8")
for state_file in (
    artifacts / "smoke.db",
    artifacts / "smoke.db-shm",
    artifacts / "smoke.db-wal",
):
    state_file.unlink(missing_ok=True)
paths = AppPaths(
    data_dir=artifacts,
    settings_file=artifacts / "settings.json",
    database_file=artifacts / "smoke.db",
)
storage = Storage(paths.database_file)
storage.add_project(project_folder)
model = ModelProfile(
    name="models/gemini-2.5-flash",
    display_name="Gemini 2.5 Flash",
    description="Fast multimodal coding model",
    capabilities=frozenset(
        {Capability.TEXT, Capability.VISION, Capability.TOOLS, Capability.THINKING}
    ),
)
workspace = WorkspacePage(
    service=object(),
    models=[model],
    selected_model=model,
    storage=storage,
    settings=SettingsStore(paths),
)
workspace.resize(1440, 900)
workspace.show()
app.processEvents()
workspace.grab().save(str(artifacts / "workspace.png"))

workspace._append_message(
    Message(role="user", content="Inspect the selected project and improve the task workflow."),
    persist=False,
)
workspace._running_card = RunningTaskCard(model.display_name, workspace.project.name)
workspace._running_card.set_status("Reviewing project files")
workspace.conversation_layout.insertWidget(
    max(0, workspace.conversation_layout.count() - 1), workspace._running_card
)
workspace._pending_prompts.extend(
    ["Run the test suite after the current task", "Summarize every changed file"]
)
workspace._refresh_queue()
workspace.task_status.setText("Reviewing project files")
workspace.send_button.setText("Queue")
workspace.cancel_button.show()
app.processEvents()
workspace.grab().save(str(artifacts / "workspace-running.png"))
workspace.resize(1060, 680)
app.processEvents()
workspace.grab().save(str(artifacts / "workspace-compact.png"))
workspace.close()

saved_task = storage.create_conversation(storage.list_projects()[0].id, "Improve task workflow")
storage.save_message(
    saved_task,
    Message(role="user", content="Inspect this project and improve its task workflow."),
)
storage.save_message(
    saved_task,
    Message(
        role="assistant",
        content=(
            "I inspected the project, updated the workflow, and verified the local test suite. "
            "Continue this task whenever you want to refine the result."
        ),
    ),
)
history_workspace = WorkspacePage(
    service=object(),
    models=[model],
    selected_model=model,
    storage=storage,
    settings=SettingsStore(paths),
)
history_workspace.resize(1440, 900)
history_workspace.show()
for _ in range(3):
    app.processEvents()
history_workspace.grab().save(str(artifacts / "workspace-history.png"))
history_workspace.close()

error_workspace = WorkspacePage(
    service=object(),
    models=[model],
    selected_model=model,
    storage=storage,
    settings=SettingsStore(paths),
)
error_workspace._append_message(
    Message(role="user", content="Read and understand everything first."), persist=False
)
error_workspace._append_message(
    Message(
        role="assistant",
        content=(
            "**Task stopped safely.**\n\n"
            "**Gemini quota exhausted (HTTP 429).**\n\n"
            "This Google Cloud project reached a request, token, or daily limit. Check the "
            "active limits, wait for reset, or enable billing.\n\n"
            "Your prompt is preserved above so you can retry."
        ),
    ),
    persist=False,
)
error_workspace._append_message(
    Message(role="user", content="Retry with a current coding model."), persist=False
)
error_workspace._append_message(
    Message(
        role="assistant",
        content=(
            "**Task stopped safely.**\n\n"
            "**Gemini model `gemini-2.0-flash` is unavailable (HTTP 404).**\n\n"
            "Reconnect Nexora to refresh the model list and choose a current recommended model.\n\n"
            "Your prompt is preserved above so you can retry."
        ),
    ),
    persist=False,
)
error_workspace.resize(1200, 760)
error_workspace.show()
for _ in range(4):
    app.processEvents()
error_workspace.grab().save(str(artifacts / "workspace-errors.png"))
error_workspace.close()
print(artifacts / "onboarding.png")
print(artifacts / "workspace.png")
print(artifacts / "workspace-running.png")
print(artifacts / "workspace-compact.png")
print(artifacts / "workspace-history.png")
print(artifacts / "workspace-errors.png")
