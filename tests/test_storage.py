from pathlib import Path

from nexora.models import Message
from nexora.services.storage import Storage


def test_storage_round_trip(tmp_path: Path) -> None:
    project_folder = tmp_path / "demo-project"
    project_folder.mkdir()
    storage = Storage(tmp_path / "state" / "nexora.db")
    project = storage.add_project(project_folder)
    conversation = storage.create_conversation(project.id, "Inspect project")
    storage.save_message(conversation, Message(role="user", content="List the files"))
    messages = storage.load_messages(conversation)
    assert len(messages) == 1
    assert messages[0].content == "List the files"
