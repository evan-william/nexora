from google import genai

from nexora.services.gemini import GeminiService


def test_client_has_bounded_network_timeout(monkeypatch) -> None:
    captured = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(genai, "Client", fake_client)
    GeminiService("valid-test-key")

    assert captured["api_key"] == "valid-test-key"
    assert captured["http_options"].timeout == 20_000
