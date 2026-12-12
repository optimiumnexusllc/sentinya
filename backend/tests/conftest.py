import os
import tempfile

import pytest

_tmp = tempfile.mkdtemp()
os.environ["SENTINYA_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["SENTINYA_STORAGE_DIR"] = f"{_tmp}/storage"
os.environ["SENTINYA_SECRET_KEY"] = "test-secret-key-with-at-least-32-bytes!!"
os.environ["SENTINYA_MESSAGING_WEBHOOK_SECRET"] = "whsec-test"
os.environ["SENTINYA_BOOTSTRAP_ADMIN_EMAIL"] = "root@sentinya.io"
os.environ["SENTINYA_BOOTSTRAP_ADMIN_PASSWORD"] = "RootPass2026!"
os.environ.pop("SENTINYA_ANTHROPIC_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def auth_headers(client, email, password):
    r = client.post("/api/auth/login", data={"username": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def register(client, email, org="Labo Test", country="FR"):
    r = client.post("/api/auth/register", json={
        "organization_name": org, "country": country, "full_name": "Test", "email": email, "password": "Password123!",
    })
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
