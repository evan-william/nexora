from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Capability(StrEnum):
    TEXT = "Text"
    VISION = "Vision"
    TOOLS = "Tools"
    IMAGE = "Image"
    THINKING = "Thinking"


@dataclass(frozen=True, slots=True)
class ModelProfile:
    name: str
    display_name: str
    description: str
    capabilities: frozenset[Capability]
    input_token_limit: int = 0
    output_token_limit: int = 0
    supported_actions: tuple[str, ...] = ()

    @property
    def short_name(self) -> str:
        return self.name.removeprefix("models/")

    @property
    def mode_label(self) -> str:
        if Capability.IMAGE in self.capabilities and Capability.TOOLS in self.capabilities:
            return "Code + image mode"
        if Capability.IMAGE in self.capabilities:
            return "Image generation mode"
        if Capability.TOOLS in self.capabilities:
            return "Write code mode"
        return "Text-only mode"

    @property
    def capability_summary(self) -> str:
        ordered = [capability.value for capability in Capability if capability in self.capabilities]
        return " · ".join(ordered) or "Unknown"


def profile_from_api(model: object) -> ModelProfile:
    name = str(getattr(model, "name", "unknown-model"))
    display_name = str(getattr(model, "display_name", None) or name.removeprefix("models/"))
    description = str(getattr(model, "description", None) or "No description provided.")
    actions = tuple(str(action) for action in (getattr(model, "supported_actions", None) or ()))
    lowered = f"{name} {display_name} {description}".lower()
    action_text = " ".join(actions).lower()
    capabilities: set[Capability] = set()

    can_generate_content = "generatecontent" in action_text
    is_embedding = "embed" in lowered
    is_image_model = "image" in lowered or "imagen" in lowered

    if can_generate_content and not is_embedding:
        capabilities.add(Capability.TEXT)
    if can_generate_content and "gemini" in lowered and not is_image_model:
        capabilities.update({Capability.VISION, Capability.TOOLS})
    if is_image_model or "generateimages" in action_text:
        capabilities.add(Capability.IMAGE)
    if bool(getattr(model, "thinking", False)) or "thinking" in lowered:
        capabilities.add(Capability.THINKING)

    return ModelProfile(
        name=name,
        display_name=display_name,
        description=description,
        capabilities=frozenset(capabilities),
        input_token_limit=int(getattr(model, "input_token_limit", 0) or 0),
        output_token_limit=int(getattr(model, "output_token_limit", 0) or 0),
        supported_actions=actions,
    )


@dataclass(slots=True)
class Project:
    id: int
    name: str
    path: str
    added_at: str
    last_opened_at: str


@dataclass(slots=True)
class Message:
    role: str
    content: str
    created_at: str = ""
    attachment_path: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)
