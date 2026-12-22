from pathlib import Path

from nexora.config import AppPaths, SettingsStore


def test_settings_recover_from_invalid_utf8(tmp_path: Path) -> None:
    paths = AppPaths(tmp_path, tmp_path / "settings.json", tmp_path / "nexora.db")
    paths.settings_file.write_bytes(b"\xff")
    store = SettingsStore(paths)
    assert store.read() == {}

    store.write({"theme": "dark"})
    assert store.read() == {"theme": "dark"}
