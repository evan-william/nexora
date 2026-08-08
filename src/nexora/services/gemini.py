from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

from nexora.agent.tools import ToolRunner, tool_declarations
from nexora.models import Capability, Message, ModelProfile, profile_from_api


class NexoraError(RuntimeError):
    pass


def friendly_api_error(error: Exception) -> str:
    text = str(error).lower()
    if "api key" in text or "401" in text or "403" in text or "unauth" in text:
        return "Gemini rejected this API key. Check it in Google AI Studio and try again."
    if "429" in text or "quota" in text or "rate limit" in text or "resource_exhausted" in text:
        return "The Gemini free-tier limit is busy or exhausted. Wait a moment or select another model."
    if "timeout" in text or "timed out" in text:
        return "Gemini took too long to respond. Your prompt is preserved—retry when ready."
    if "network" in text or "connection" in text or "dns" in text:
        return "Nexora could not reach Gemini. Check your connection and retry."
    if "not found" in text or "404" in text or "unsupported" in text:
        return "That model cannot perform this request. Select a compatible model and retry."
    return "Gemini could not complete the request. Details: " + str(error)[:280]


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
            temperature=0.2,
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
                raise NexoraError(friendly_api_error(error)) from error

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
                response_parts.append(
                    types.Part.from_function_response(name=str(call.name), response=result)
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
            raise NexoraError(friendly_api_error(error)) from error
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
