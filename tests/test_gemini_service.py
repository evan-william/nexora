from pathlib import Path
from threading import Event
from types import SimpleNamespace

from google import genai
from google.genai import types

from nexora.models import Capability, ModelProfile
from nexora.services.gemini import GeminiService, friendly_api_error


def test_client_has_bounded_network_timeout(monkeypatch) -> None:
    captured = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(genai, "Client", fake_client)
    GeminiService("valid-test-key")

    assert captured["api_key"] == "valid-test-key"
    assert captured["http_options"].timeout == 20_000


class FakeModels:
    def __init__(self) -> None:
        self.generated = {}

    def list(self, config):
        assert config == {"page_size": 1000}
        return [
            SimpleNamespace(
                name="models/gemini-2.0-flash",
                display_name="Gemini 2.0 Flash",
                description="Retired",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-3.5-flash",
                display_name="Gemini 3.5 Flash",
                description="Current",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-3.6-flash",
                display_name="Gemini 3.6 Flash",
                description="Recommended",
                supported_actions=["generateContent"],
            ),
        ]

    def generate_content(self, **kwargs):
        self.generated = kwargs
        return SimpleNamespace(candidates=[], function_calls=[], text="Done")


def test_list_models_hides_retired_and_prefers_current_models() -> None:
    service = object.__new__(GeminiService)
    service.client = SimpleNamespace(models=FakeModels())

    profiles = service.list_models()

    assert [profile.short_name for profile in profiles] == [
        "gemini-3.6-flash",
        "gemini-3.5-flash",
    ]


def test_current_agent_request_omits_deprecated_temperature(tmp_path: Path) -> None:
    service = object.__new__(GeminiService)
    models = FakeModels()
    service.client = SimpleNamespace(models=models)
    model = ModelProfile(
        name="models/gemini-3.6-flash",
        display_name="Gemini 3.6 Flash",
        description="Current coding model",
        capabilities=frozenset({Capability.TEXT, Capability.TOOLS}),
    )

    result = service.run_agent(
        prompt="Inspect the project",
        history=[],
        model=model,
        project_root=tmp_path,
        approve=lambda _title, _detail: False,
        on_status=lambda _status: None,
        on_tool=lambda _name, _arguments, _result: None,
        cancel_event=Event(),
    )

    assert result == "Done"
    assert models.generated["config"].temperature is None


class ToolCallModels:
    def __init__(self) -> None:
        self.requests = []

    def generate_content(self, **kwargs):
        self.requests.append(kwargs)
        if len(self.requests) == 1:
            call = types.FunctionCall(id="call-123", name="list_files", args={})
            content = types.Content(
                role="model",
                parts=[types.Part(function_call=call)],
            )
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=content)],
                function_calls=[call],
                text="",
            )
        return SimpleNamespace(candidates=[], function_calls=[], text="Done after tool")


def test_function_response_preserves_gemini_call_id(tmp_path: Path) -> None:
    service = object.__new__(GeminiService)
    models = ToolCallModels()
    service.client = SimpleNamespace(models=models)
    model = ModelProfile(
        name="models/gemini-3.6-flash",
        display_name="Gemini 3.6 Flash",
        description="Current coding model",
        capabilities=frozenset({Capability.TEXT, Capability.TOOLS}),
    )

    result = service.run_agent(
        prompt="List files",
        history=[],
        model=model,
        project_root=tmp_path,
        approve=lambda _title, _detail: False,
        on_status=lambda _status: None,
        on_tool=lambda _name, _arguments, _result: None,
        cancel_event=Event(),
    )

    response_part = models.requests[1]["contents"][-1].parts[0].function_response
    assert result == "Done after tool"
    assert response_part.id == "call-123"
    assert response_part.name == "list_files"


def test_provider_errors_explain_quota_and_retired_models() -> None:
    quota = friendly_api_error(RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded"))
    unavailable = friendly_api_error(RuntimeError("404 model not found"), "gemini-2.0-flash")

    assert "same project shares" in quota
    assert "HTTP 429" in quota
    assert "gemini-2.0-flash" in unavailable
    assert "HTTP 404" in unavailable
