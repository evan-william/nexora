from pathlib import Path

from PySide6.QtWidgets import QApplication

from nexora.config import AppPaths, SettingsStore
from nexora.models import Capability, ModelProfile
from nexora.services.storage import Storage
from nexora.ui.main_window import WorkspacePage
from nexora.ui.onboarding import OnboardingPage
from nexora.ui.theme import app_stylesheet, dark_palette, install_fonts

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
workspace.close()
print(artifacts / "onboarding.png")
print(artifacts / "workspace.png")
