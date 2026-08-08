from types import SimpleNamespace

from nexora.models import Capability, profile_from_api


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
