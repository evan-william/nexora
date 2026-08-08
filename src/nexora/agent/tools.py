from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

MAX_READ_BYTES = 1_000_000
MAX_OUTPUT_CHARS = 24_000


class WorkspaceViolation(ValueError):
    pass


class WorkspaceGuard:
    def __init__(self, root: Path) -> None:
        self.root = root.expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Workspace root must be a directory.")

    def resolve(self, value: str, *, must_exist: bool = False) -> Path:
        requested = Path(value).expanduser()
        candidate = requested if requested.is_absolute() else self.root / requested
        resolved = candidate.resolve(strict=must_exist)
        try:
            resolved.relative_to(self.root)
        except ValueError as error:
            raise WorkspaceViolation(f"Path escapes the project: {value}") from error
        return resolved


def tool_declarations() -> list[dict[str, Any]]:
    return [
        {
            "name": "list_files",
            "description": "List project files below a directory. Paths are project-relative.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory, defaults to project root",
                    },
                    "limit": {"type": "integer", "description": "Maximum entries, up to 500"},
                },
            },
        },
        {
            "name": "read_file",
            "description": "Read a UTF-8 text file inside the selected project.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
        {
            "name": "search_text",
            "description": "Search text recursively in project files.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "path": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
        {
            "name": "write_file",
            "description": "Create or replace a UTF-8 text file inside the project.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
        {
            "name": "edit_file",
            "description": "Replace one exact text fragment in a project file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_text": {"type": "string"},
                    "new_text": {"type": "string"},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
        {
            "name": "run_command",
            "description": "Run a shell command in the project after explicit user approval.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout_seconds": {"type": "integer"},
                },
                "required": ["command"],
            },
        },
    ]


class ToolRunner:
    def __init__(
        self,
        root: Path,
        approve: Callable[[str, str], bool] | None = None,
    ) -> None:
        self.guard = WorkspaceGuard(root)
        self.approve = approve or (lambda _title, _detail: False)

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        handlers = {
            "list_files": self.list_files,
            "read_file": self.read_file,
            "search_text": self.search_text,
            "write_file": self.write_file,
            "edit_file": self.edit_file,
            "run_command": self.run_command,
        }
        handler = handlers.get(name)
        if handler is None:
            return {"ok": False, "error": f"Unknown tool: {name}"}
        try:
            return {"ok": True, "result": handler(**arguments)}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    def list_files(self, path: str = ".", limit: int = 200) -> str:
        folder = self.guard.resolve(path, must_exist=True)
        if not folder.is_dir():
            raise ValueError(f"Not a directory: {path}")
        capped = max(1, min(int(limit), 500))
        entries: list[str] = []
        ignored = {".git", ".venv", "node_modules", "dist", "build", "__pycache__"}
        for candidate in sorted(folder.rglob("*")):
            if any(part in ignored for part in candidate.parts):
                continue
            relative = candidate.relative_to(self.guard.root)
            entries.append(f"{relative.as_posix()}{'/' if candidate.is_dir() else ''}")
            if len(entries) >= capped:
                entries.append(f"… truncated at {capped} entries")
                break
        return "\n".join(entries) or "Project is empty."

    def read_file(self, path: str) -> str:
        target = self.guard.resolve(path, must_exist=True)
        if not target.is_file():
            raise ValueError(f"Not a file: {path}")
        if target.stat().st_size > MAX_READ_BYTES:
            raise ValueError("File is larger than the 1 MB safety limit.")
        try:
            return target.read_text(encoding="utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("Binary or non-UTF-8 files cannot be read as text.") from error

    def search_text(self, query: str, path: str = ".", limit: int = 100) -> str:
        if not query:
            raise ValueError("Search query cannot be empty.")
        folder = self.guard.resolve(path, must_exist=True)
        capped = max(1, min(int(limit), 300))
        matches: list[str] = []
        candidates = [folder] if folder.is_file() else folder.rglob("*")
        for candidate in candidates:
            if not candidate.is_file() or candidate.stat().st_size > MAX_READ_BYTES:
                continue
            if any(part in {".git", ".venv", "node_modules"} for part in candidate.parts):
                continue
            try:
                for line_number, line in enumerate(
                    candidate.read_text(encoding="utf-8").splitlines(), start=1
                ):
                    if query.casefold() in line.casefold():
                        relative = candidate.relative_to(self.guard.root).as_posix()
                        matches.append(f"{relative}:{line_number}: {line.strip()}")
                        if len(matches) >= capped:
                            return "\n".join(matches) + f"\n… truncated at {capped} matches"
            except (OSError, UnicodeDecodeError):
                continue
        return "\n".join(matches) or f'No matches for "{query}".'

    def write_file(self, path: str, content: str) -> str:
        target = self.guard.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.nexora-tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(target)
        relative = target.relative_to(self.guard.root).as_posix()
        return f"Wrote {len(content)} characters to {relative}."

    def edit_file(self, path: str, old_text: str, new_text: str) -> str:
        if not old_text:
            raise ValueError("old_text cannot be empty.")
        self.guard.resolve(path, must_exist=True)
        content = self.read_file(path)
        occurrences = content.count(old_text)
        if occurrences != 1:
            raise ValueError(f"Expected exactly one match, found {occurrences}.")
        return self.write_file(path, content.replace(old_text, new_text, 1))

    def run_command(self, command: str, timeout_seconds: int = 90) -> str:
        if not command.strip():
            raise ValueError("Command cannot be empty.")
        if not self.approve("Run command", command):
            raise PermissionError("User declined command execution.")
        timeout = max(1, min(int(timeout_seconds), 300))
        completed = subprocess.run(
            command,
            cwd=self.guard.root,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        output = (completed.stdout or "") + (completed.stderr or "")
        output = output[-MAX_OUTPUT_CHARS:]
        return f"Exit code: {completed.returncode}\n{output}".strip()
