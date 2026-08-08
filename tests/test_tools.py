from pathlib import Path

import pytest

from nexora.agent.tools import ToolRunner, WorkspaceGuard, WorkspaceViolation


def test_guard_rejects_path_escape(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    guard = WorkspaceGuard(project)
    with pytest.raises(WorkspaceViolation):
        guard.resolve("../outside.txt")


def test_write_read_and_exact_edit(tmp_path: Path) -> None:
    runner = ToolRunner(tmp_path)
    assert runner.execute("write_file", {"path": "src/app.py", "content": "print('old')\n"})["ok"]
    assert runner.read_file("src/app.py") == "print('old')\n"
    runner.edit_file("src/app.py", "old", "new")
    assert runner.read_file("src/app.py") == "print('new')\n"


def test_command_is_declined_by_default(tmp_path: Path) -> None:
    runner = ToolRunner(tmp_path)
    result = runner.execute("run_command", {"command": "echo should-not-run"})
    assert result["ok"] is False
    assert "declined" in result["error"].lower()
