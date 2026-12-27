import re

import pytest
from authenticator import Authenticator
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.routes import auth

PASSWORD = "ein-langes-passwort"
HEADERS = {"X-Requested-With": "pdf-wiki", "Origin": "http://localhost:3003"}


@pytest.fixture
def settings(app):
    return app.state.settings


@pytest.fixture
def app(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<!doctype html>Startseite")
    (tmp_path / "geheim.txt").write_text("geheim")
    settings = Settings(
        app_url="http://localhost:3003",
        data_dir=tmp_path / "data",
        static_dir=static,
        worker_enabled=False,  # Tests verarbeiten selbst, Schritt für Schritt.
    )
    application = create_app(settings)
    with TestClient(application):
        yield application


def browser(app) -> TestClient:
    """Ein eigener Browser mit eigenen Cookies."""
    return TestClient(app, base_url="http://localhost:3003", headers=HEADERS)


@pytest.fixture
def client(app):
    return browser(app)


def enroll(client, path: str, body: dict, key: Authenticator | None = None):
    key = key or Authenticator()
    options = client.post(path, json=body)
    assert options.status_code == 200, options.text
    done = client.post(
        "/api/auth/enroll/finish",
        json={"credential": key.create(options.json()), "passkey_name": "Testgerät"},
    )
    assert done.status_code == 200, done.text
    return key, done.json()["recovery_codes"]


def token_of(link: str) -> str:
    return re.search(r"#(.+)$", link).group(1)


class Account:
    def __init__(self, client, username, key, codes):
        self.client, self.username, self.key, self.codes = client, username, key, codes


@pytest.fixture
def admin(app):
    client = browser(app)
    code = auth.prepare_setup(app.state.settings)
    key, codes = enroll(
        client, "/api/auth/setup/start", {"code": code, "username": "jan", "password": PASSWORD}
    )
    return Account(client, "jan", key, codes)


@pytest.fixture
def make_user(app, admin):
    def make(username: str, role: str = "reader") -> Account:
        link = admin.client.post("/api/admin/invites", json={"role": role}).json()["link"]
        client = browser(app)
        key, codes = enroll(
            client,
            "/api/auth/invite/start",
            {"token": token_of(link), "username": username, "password": PASSWORD},
        )
        return Account(client, username, key, codes)

    return make


def login(client, account, password=PASSWORD):
    options = client.post(
        "/api/auth/login/password", json={"username": account.username, "password": password}
    )
    assert options.status_code == 200, options.text
    return client.post(
        "/api/auth/login/passkey", json={"credential": account.key.get(options.json())}
    )
