import pytest
from pydantic import ValidationError

from app import project
from app.config import Settings


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_version_comes_from_version_file(admin):
    assert admin.client.get("/api/app").json()["version"] == project.version()


def test_changelog_has_entry_for_current_version(admin):
    assert f"## {project.version()}" in admin.client.get("/api/changelog").json()["markdown"]


def test_security_headers(client):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"


def test_frontend_routes_return_index(client):
    assert "Startseite" in client.get("/einstellungen").text


@pytest.mark.parametrize("path", ["/api/gibt-es-nicht", "/api"])
def test_unknown_api_address_is_404(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/%2e%2e/geheim.txt", "/..%2fgeheim.txt"])
def test_cannot_read_files_outside_the_frontend(client, path):
    assert "geheim" != client.get(path).text


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_no_public_api_documentation(client, path):
    assert "openapi" not in client.get(path).text


@pytest.mark.parametrize(
    "values",
    [
        {"app_url": "wiki.example.de"},
        {"app_url": "https://example.de/wiki"},
        {"trusted_proxies": "npm"},
        {"max_upload_mb": 0},
    ],
)
def test_wrong_settings_are_rejected(values):
    with pytest.raises(ValidationError):
        Settings(**values)


def test_trusted_proxies_accept_addresses_and_networks():
    settings = Settings(trusted_proxies=" 192.168.1.10 , 172.18.0.0/16 ")
    assert settings.trusted_proxies == "192.168.1.10,172.18.0.0/16"
