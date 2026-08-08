from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

from nexora.agent.tools import ToolRunner, tool_declarations
from nexora.models import (
    Capability,
    Message,
    ModelProfile,
    is_retired_model,
    profile_from_api,
)


class NexoraError(RuntimeError):
    pass


def friendly_api_error(error: Exception, model_name: str | None = None) -> str:
    text = str(error).lower()
    if "429" in text or "quota" in text or "rate limit" in text or "resource_exhausted" in text:
        return (
            "**Gemini quota exhausted (HTTP 429).**\n\n"
            "This API key's Google Cloud project has reached a request, token, or daily limit. "
            "Check the project's active limits in Google AI Studio, wait for the limit to reset, "
            "or enable billing for higher limits. A different key from the same project shares "
            "the same quota. [Open Gemini rate-limit help]"
            "(https://ai.google.dev/gemini-api/docs/rate-limits)."
        )
    if "401" in text or "api key" in text or "unauth" in text:
        return (
            "**Gemini rejected the API key (HTTP 401).**\n\n"
            "Create or copy a valid key from Google AI Studio, then reconnect Nexora."
        )
    if "403" in text or "permission_denied" in text:
        return (
            "**This Google Cloud project cannot use the selected Gemini model (HTTP 403).**\n\n"
            "Check that the Gemini API is available for the project and region. Some current "
            "models also require billing to be enabled."
        )
    if "timeout" in text or "timed out" in text:
        return (
            "**Gemini timed out.**\n\n"
            "The provider did not answer within 20 seconds. Check the connection and retry."
        )
    if "network" in text or "connection" in text or "dns" in text:
        return (
            "**Nexora could not reach Gemini.**\n\n"
            "Check the internet connection, VPN, or firewall, then retry the task."
        )
    if "not found" in text or "404" in text:
        model = f" `{model_name}`" if model_name else ""
        return (
            f"**Gemini model{model} is unavailable (HTTP 404).**\n\n"
            "The endpoint may be retired or unavailable to this Google Cloud project. Reconnect "
            "Nexora to refresh the model list and choose a current recommended model. "
            "[Check model deprecations](https://ai.google.dev/gemini-api/docs/deprecations)."
        )
    if "400" in text or "invalid_argument" in text or "unsupported" in text:
        return (
            "**Gemini rejected this agent request (HTTP 400).**\n\n"
            "The model may not support custom tools or one of the request options. Reconnect to "
            "refresh models, then choose a current model marked Write code mode. "
            "[See current Gemini models](https://ai.google.dev/gemini-api/docs/models)."
        )
    return (
        "**Gemini could not complete the request.**\n\n"
        "Reconnect to refresh the available models, then retry. Provider detail: "
        + str(error)[:240]
    )


class GeminiService:
    def __init__(self, api_key: str) -> None:
        if not api_key.strip():
            raise ValueError("Gemini API key is required.")
        try:
            from google import genai
            from google.genai import types

            self.client = genai.Client(
                api_key=api_key.strip(),
                http_options=types.HttpOptions(timeout=20_000),
            )
        except Exception as error:
            raise NexoraError(friendly_api_error(error)) from error

    def list_models(self) -> list[ModelProfile]:
        try:
            profiles = [
                profile_from_api(model)
                for model in self.client.models.list(config={"page_size": 1000})
                if not is_retired_model(str(getattr(model, "name", "")))
            ]
        except Exception as error:
            raise NexoraError(friendly_api_error(error)) from error
        usable = [
            profile
            for profile in profiles
            if Capability.TEXT in profile.capabilities or Capability.IMAGE in profile.capabilities
        ]
        usable.sort(
            key=lambda profile: (
                Capability.TOOLS not in profile.capabilities,
                Capability.IMAGE in profile.capabilities,
                profile.preference_rank,
                profile.display_name.casefold(),
            )
        )
        if not usable:
            raise NexoraError("The API key connected, but no usable Gemini models were returned.")
        return usable

    def run_agent(
        self,
        *,
        prompt: str,
        history: list[Message],
        model: ModelProfile,
        project_root: Path,
        approve: Callable[[str, str], bool],
        on_status: Callable[[str], None],
        on_tool: Callable[[str, dict[str, Any], dict[str, Any]], None],
        cancel_event: Event,
    ) -> str:
        if Capability.TOOLS not in model.capabilities:
            return self._text_response(prompt, history, model, cancel_event)

        from google.genai import types

        runner = ToolRunner(project_root, approve=approve)
        system_instruction = (
            "You are Nexora, a precise local coding agent. Work only inside the selected project. "
            "Inspect relevant files before editing. Prefer small, verifiable changes. Never claim a "
            "tool succeeded unless its result says ok. If a tool fails, explain and recover. Do not "
            "request secrets or expose credentials. Finish with a concise outcome and verification."
        )
        contents: list[Any] = []
        for message in history[-24:]:
            role = "model" if message.role == "assistant" else "user"
            contents.append(types.Content(role=role, parts=[types.Part(text=message.content)]))
        contents.append(types.Content(role="user", parts=[types.Part(text=prompt)]))
        declarations = [types.FunctionDeclaration(**item) for item in tool_declarations()]
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[types.Tool(function_declarations=declarations)],
        )

        for turn in range(12):
            if cancel_event.is_set():
                raise NexoraError("Task cancelled. No further tools were run.")
            on_status("Thinking" if turn == 0 else "Reviewing tool results")
            try:
                response = self.client.models.generate_content(
                    model=model.short_name,
                    contents=contents,
                    config=config,
                )
            except Exception as error:
                raise NexoraError(friendly_api_error(error, model.short_name)) from error

            candidate = response.candidates[0] if getattr(response, "candidates", None) else None
            content = getattr(candidate, "content", None)
            if content is not None:
                contents.append(content)
            calls = list(getattr(response, "function_calls", None) or [])
            if not calls:
                text = (getattr(response, "text", None) or "").strip()
                if not text:
                    raise NexoraError(
                        "Gemini returned an empty response. Retry or select another model."
                    )
                return text

            response_parts = []
            for call in calls:
                if cancel_event.is_set():
                    raise NexoraError("Task cancelled. No further tools were run.")
                arguments = dict(getattr(call, "args", None) or {})
                on_status(f"Running {call.name}")
                result = runner.execute(str(call.name), arguments)
                on_tool(str(call.name), arguments, result)
                call_id = getattr(call, "id", None)
                response_parts.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=str(call_id) if call_id else None,
                            name=str(call.name),
                            response=result,
                        )
                    )
                )
            contents.append(types.Content(role="user", parts=response_parts))

        raise NexoraError("The task reached the 12-step safety limit. Ask Nexora to continue.")

    def _text_response(
        self,
        prompt: str,
        history: list[Message],
        model: ModelProfile,
        cancel_event: Event,
    ) -> str:
        if cancel_event.is_set():
            raise NexoraError("Task cancelled.")
        transcript = "\n\n".join(
            f"{message.role.title()}: {message.content}" for message in history[-16:]
        )
        contents = f"{transcript}\n\nUser: {prompt}" if transcript else prompt
        try:
            response = self.client.models.generate_content(
                model=model.short_name, contents=contents
            )
        except Exception as error:
            raise NexoraError(friendly_api_error(error, model.short_name)) from error
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise NexoraError("Gemini returned an empty response. Retry or select another model.")
        return text

    def generate_image(self, prompt: str, model: ModelProfile, output_dir: Path) -> Path:
        from google.genai import types

        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / "nexora-image.png"
        try:
            if "imagen" in model.short_name.lower():
                response = self.client.models.generate_images(
                    model=model.short_name,
                    prompt=prompt,
                    config=types.GenerateImagesConfig(number_of_images=1),
                )
                generated = response.generated_images[0]
                data = generated.image.image_bytes
            else:
                response = self.client.models.generate_content(
                    model=model.short_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]),
                )
                data = None
                for candidate in getattr(response, "candidates", None) or []:
                    for part in getattr(candidate.content, "parts", None) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            data = inline.data
                            break
                if data is None:
                    raise NexoraError("The selected model returned no image data.")
            if isinstance(data, str):
                data = base64.b64decode(data)
            target.write_bytes(data)
            return target
        except NexoraError:
            raise
        except Exception as error:
            raise NexoraError(friendly_api_error(error)) from error

    @staticmethod
    def create_image_placeholder(prompt: str, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / "image-placeholder.svg"
        safe_prompt = (
            prompt.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )[:240]
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">
<rect width="1280" height="720" fill="#111412"/>
<rect x="48" y="48" width="1184" height="624" rx="24" fill="#171b18" stroke="#2c332e"/>
<circle cx="112" cy="112" r="18" fill="#72e6a6"/>
<text x="148" y="124" fill="#eef5f0" font-family="Segoe UI, sans-serif" font-size="34" font-weight="600">Image placeholder</text>
<text x="112" y="210" fill="#9da8a0" font-family="Segoe UI, sans-serif" font-size="24">The selected Gemini model cannot generate images.</text>
<foreignObject x="112" y="270" width="1056" height="300"><div xmlns="http://www.w3.org/1999/xhtml" style="color:#d8e1da;font:28px Segoe UI,sans-serif;line-height:1.45;overflow-wrap:anywhere">{safe_prompt}</div></foreignObject>
<text x="112" y="620" fill="#72e6a6" font-family="Cascadia Code, monospace" font-size="20">Select an Image-capable model and retry /image</text>
</svg>"""
        target.write_text(svg, encoding="utf-8")
        return target
