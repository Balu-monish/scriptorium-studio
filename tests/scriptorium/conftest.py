"""Keep Studio tests away from the real studio-settings.yaml."""

import pytest


@pytest.fixture(autouse=True)
def studioSettings(tmp_path, monkeypatch):
    path = tmp_path / "studio-settings.yaml"
    monkeypatch.setenv("SCRIPTORIUM_SETTINGS", str(path))
    return path
