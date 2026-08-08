import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from nexora.models import Capability, ModelProfile  # noqa: E402
from nexora.ui import onboarding as onboarding_module  # noqa: E402


class FakeGeminiService:
    def __init__(self, api_key: str) -> None:
        assert api_key == "valid-test-key"

    def list_models(self) -> list[ModelProfile]:
        return [
            ModelProfile(
                name="models/gemini-test",
                display_name="Gemini Test",
                description="Offline lifecycle fixture",
                capabilities=frozenset({Capability.TEXT, Capability.TOOLS}),
            )
        ]


def test_connect_worker_survives_until_models_are_loaded(monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(onboarding_module, "GeminiService", FakeGeminiService)
    page = onboarding_module.OnboardingPage()
    page.key_input.setText("valid-test-key")

    page.load_models()
    assert page._worker is not None

    deadline = time.monotonic() + 2
    while (not page.models or page._thread is not None) and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)

    assert [model.name for model in page.models] == ["models/gemini-test"]
    assert page._thread is None
    assert page._worker is None
    assert page.connect_button.isEnabled()
    assert "Connected" in page.status.text()
    page.close()

