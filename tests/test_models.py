from types import SimpleNamespace

from nexora.models import Capability, is_retired_model, profile_from_api


def test_profiles_tool_capable_gemini_model() -> None:
    model = SimpleNamespace(
        name="models/gemini-2.5-flash",
        display_name="Gemini 2.5 Flash",
        description="Fast multimodal model",
        supported_actions=["generateContent", "countTokens"],
        input_token_limit=1_000_000,
        output_token_limit=65_536,
        thinking=True,
    )
    profile = profile_from_api(model)
    assert profile.short_name == "gemini-2.5-flash"
    assert {Capability.TEXT, Capability.VISION, Capability.TOOLS, Capability.THINKING} <= set(
        profile.capabilities
    )
    assert profile.mode_label == "Write code mode"


def test_profiles_image_model() -> None:
    model = SimpleNamespace(
        name="models/gemini-3.1-flash-image",
        display_name="Gemini Flash Image",
        description="Image generation",
        supported_actions=["generateContent"],
    )
    profile = profile_from_api(model)
    assert Capability.IMAGE in profile.capabilities
    assert profile.mode_label == "Image generation mode"


def test_retired_and_recommended_model_metadata() -> None:
    assert is_retired_model("models/gemini-2.0-flash")
    assert is_retired_model("gemini-2.0-flash-lite-001")
    assert not is_retired_model("models/gemini-3.6-flash")

    model = SimpleNamespace(
        name="models/gemini-3.6-flash",
        display_name="Gemini 3.6 Flash",
        description="Current coding model",
        supported_actions=["generateContent"],
    )
    profile = profile_from_api(model)
    assert profile.is_recommended
    assert profile.choice_label == "Gemini 3.6 Flash · Recommended"
