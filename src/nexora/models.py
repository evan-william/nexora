from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

RETIRED_MODEL_PREFIXES = ("gemini-2.0-",)
RETIRED_MODEL_IDS = frozenset(
    {
        "gemini-2.0-flash",
        "gemini-3-pro-preview",
        "gemini-3.1-flash-lite-preview",
        "gemini-2.5-flash-preview-05-20",
        "gemini-2.5-flash-preview-09-25",
        "gemini-2.5-flash-image-preview",
        "gemini-3.1-flash-image-preview",
        "gemini-3-pro-image-preview",
    }
)
PREFERRED_MODEL_ORDER = {
    "gemini-3.6-flash": 0,
    "gemini-3.5-flash": 1,
    "gemini-3.5-flash-lite": 2,
    "gemini-3.1-pro-preview-customtools": 3,
    "gemini-3.1-pro-preview": 4,
    "gemini-3.1-flash-lite": 5,
    "gemini-2.5-flash": 10,
    "gemini-2.5-pro": 11,
    "gemini-2.5-flash-lite": 12,
}


def is_retired_model(model_name: str) -> bool:
    short_name = model_name.removeprefix("models/").casefold()
    return short_name in RETIRED_MODEL_IDS or short_name.startswith(RETIRED_MODEL_PREFIXES)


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

    @property
    def is_recommended(self) -> bool:
        return self.short_name in {"gemini-3.6-flash", "gemini-3.5-flash"}

    @property
    def choice_label(self) -> str:
        return f"{self.display_name} · Recommended" if self.is_recommended else self.display_name

    @property
    def preference_rank(self) -> int:
        explicit = PREFERRED_MODEL_ORDER.get(self.short_name)
        if explicit is not None:
            return explicit
        lowered = self.short_name.casefold()
        if "preview" in lowered or "exp" in lowered:
            return 80
        return 40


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
class Conversation:
    id: int
    project_id: int
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0
    last_message: str = ""


@dataclass(slots=True)
class Message:
    role: str
    content: str
    created_at: str = ""
    attachment_path: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)
