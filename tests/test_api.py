from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def client_for(tmp_path: Path) -> TestClient:
    settings = Settings(
        data_dir=tmp_path,
        admin_password="test-password",
        session_secret="test-secret",
        updater_token="test-token",
        sysfs_root=tmp_path,
    )
    return TestClient(create_app(settings))


def test_note_lifecycle_and_assistant_memory_command(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    response = client.post("/api/chat", json={"message": "remember that the spare key is in the blue drawer"})
    assert response.status_code == 200
    assert response.json()["tool"] == "memory"
    notes = client.get("/api/notes?query=blue").json()
    assert len(notes) == 1
    assert "spare key" in notes[0]["content"]
    assert client.delete(f"/api/notes/{notes[0]['id']}").status_code == 204


def test_status_is_read_only_and_available(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    response = client.get("/api/system/status")
    assert response.status_code == 200
    assert "storage" in response.json()


def test_admin_requires_password(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    assert client.get("/api/deploy/status").status_code == 401
    assert client.post("/api/admin/login", json={"password": "wrong"}).status_code == 401
    assert client.post("/api/admin/login", json={"password": "test-password"}).status_code == 200

