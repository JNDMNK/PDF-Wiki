import pytest
from authenticator import Authenticator
from conftest import PASSWORD, browser, enroll, login, token_of
from fastapi.routing import APIRoute

from app import cli, db
from app.routes import auth
from app.security import RateLimiter

# Nur diese Adressen dürfen ohne Anmeldung etwas tun.
PUBLIC = {
    "/api/health",
    "/api/auth/state",
    "/api/auth/setup/start",
    "/api/auth/link",
    "/api/auth/invite/start",
    "/api/auth/reset/start",
    "/api/auth/enroll/finish",
    "/api/auth/login/password",
    "/api/auth/login/passkey",
    "/api/auth/login/recovery",
    "/api/auth/logout",
}


def api_routes(app):
    def walk(routes):
        for route in routes:
            if isinstance(route, APIRoute):
                yield route.path, route.methods
            elif hasattr(route, "original_router"):
                yield from walk(route.original_router.routes)

    return [(path, methods) for path, methods in walk(app.routes) if path.startswith("/api/")]


def test_every_other_address_needs_a_login(app, client, admin):
    routes = api_routes(app)
    assert any(path.startswith("/api/admin/") for path, _ in routes), "Adressen nicht gefunden"
    for path, methods in routes:
        if path in PUBLIC:
            continue
        url = path.replace("{user_id}", "1").replace("{passkey_id}", "1")
        url = url.replace("{session_id}", "1").replace("{invite_id}", "1")
        for method in methods:
            status = client.request(method, url, json={}).status_code
            assert status == 401, f"{method} {path} liefert {status} ohne Anmeldung"


@pytest.mark.parametrize("role", ["reader", "editor"])
def test_admin_area_is_only_for_admins(app, make_user, role):
    user = make_user("eva", role)
    for path, methods in api_routes(app):
        if not path.startswith("/api/admin/"):
            continue
        url = path.replace("{user_id}", "1").replace("{invite_id}", "1")
        for method in methods:
            assert user.client.request(method, url, json={}).status_code == 403, path


def test_setup_needs_the_code_from_the_log(app, client):
    auth.prepare_setup(app.state.settings)
    body = {"code": "FALSCH", "username": "jan", "password": PASSWORD}
    assert client.post("/api/auth/setup/start", json=body).status_code == 400
    assert client.get("/api/auth/state").json()["setup_required"] is True


def test_setup_works_only_once(app, client, admin):
    assert auth.prepare_setup(app.state.settings) is None
    body = {"code": "egal", "username": "boese", "password": PASSWORD}
    assert client.post("/api/auth/setup/start", json=body).status_code == 400


def test_login_needs_password_and_passkey(app, admin):
    client = browser(app)
    body = {"username": "jan", "password": PASSWORD}
    assert client.post("/api/auth/login/password", json=body).status_code == 200
    # Nach dem Passwort allein ist noch nichts sichtbar.
    assert client.get("/api/app").status_code == 401
    assert login(client, admin).status_code == 200
    assert client.get("/api/app").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/app").status_code == 401


def test_passkey_without_password_is_useless(app, admin):
    client = browser(app)
    credential = admin.key.get({"challenge": "AAAA"})
    response = client.post("/api/auth/login/passkey", json={"credential": credential})
    assert response.status_code == 400


def test_foreign_passkey_and_foreign_origin_are_rejected(app, admin):
    for key in (Authenticator(), Authenticator(origin="http://boese.example")):
        if key.origin != "http://localhost:3003":
            key.key, key.credential_id = admin.key.key, admin.key.credential_id
            key.sign_count = 100
        client = browser(app)
        options = client.post(
            "/api/auth/login/password", json={"username": "jan", "password": PASSWORD}
        ).json()
        response = client.post("/api/auth/login/passkey", json={"credential": key.get(options)})
        assert response.status_code == 401


def test_recovery_code_works_exactly_once(app, admin):
    for expected in (200, 401):
        client = browser(app)
        client.post("/api/auth/login/password", json={"username": "jan", "password": PASSWORD})
        code = admin.codes[0].lower().replace("-", " ")
        assert client.post("/api/auth/login/recovery", json={"code": code}).status_code == expected


def test_too_many_wrong_passwords_block_only_for_a_while(app, admin):
    clock = [1000.0]
    app.state.limiter = RateLimiter(clock=lambda: clock[0])
    client = browser(app)
    wrong = {"username": "jan", "password": "falsch-falsch"}
    for _ in range(5):
        assert client.post("/api/auth/login/password", json=wrong).status_code == 401
    assert client.post("/api/auth/login/password", json=wrong).status_code == 429
    clock[0] += 901
    assert login(client, admin).status_code == 200


def test_changes_from_foreign_pages_are_refused(app, admin):
    invite = {"role": "admin"}
    foreign = admin.client.post(
        "/api/admin/invites", json=invite, headers={"Origin": "https://boese.example"}
    )
    assert foreign.status_code == 403
    assert "http://localhost:3003" in foreign.json()["detail"]
    del admin.client.headers["X-Requested-With"]
    assert admin.client.post("/api/admin/invites", json=invite).status_code == 403


def test_invite_works_once_and_gives_the_role(app, admin):
    link = admin.client.post("/api/admin/invites", json={"role": "editor"}).json()["link"]
    assert link.startswith("http://localhost:3003/einladung#")
    body = {"token": token_of(link), "username": "eva", "password": PASSWORD}
    first = browser(app)
    enroll(first, "/api/auth/invite/start", body)
    assert first.get("/api/auth/state").json()["user"] == {"username": "eva", "role": "editor"}
    body["username"] = "zweite"
    assert browser(app).post("/api/auth/invite/start", json=body).status_code == 400


def test_expired_invite_is_refused(app, admin):
    link = admin.client.post("/api/admin/invites", json={"role": "reader"}).json()["link"]
    with db.connect(app.state.settings.database_path) as connection:
        connection.execute("UPDATE links SET expires_at = 0")
    body = {"token": token_of(link), "username": "eva", "password": PASSWORD}
    assert browser(app).post("/api/auth/invite/start", json=body).status_code == 400


def test_last_passkey_stays(admin):
    [key] = admin.client.get("/api/account").json()["passkeys"]
    assert admin.client.delete(f"/api/account/passkeys/{key['id']}").status_code == 409


def test_second_passkey_can_be_added_named_and_removed(app, admin):
    second = Authenticator()
    wrong = admin.client.post("/api/account/passkeys/start", json={"password": "falsch"})
    assert wrong.status_code == 403
    options = admin.client.post("/api/account/passkeys/start", json={"password": PASSWORD}).json()
    body = {"credential": second.create(options), "passkey_name": "Handy"}
    assert admin.client.post("/api/account/passkeys/finish", json=body).status_code == 200

    first, added = admin.client.get("/api/account").json()["passkeys"]
    admin.client.patch(f"/api/account/passkeys/{added['id']}", json={"name": "Stick"})
    assert admin.client.get("/api/account").json()["passkeys"][1]["name"] == "Stick"
    assert admin.client.delete(f"/api/account/passkeys/{first['id']}").status_code == 200
    admin.key = second
    assert login(browser(app), admin).status_code == 200


def test_sessions_can_be_ended_one_by_one(app, admin):
    other = browser(app)
    login(other, admin)
    sessions = admin.client.get("/api/account").json()["sessions"]
    [foreign] = [s for s in sessions if not s["current"]]
    assert admin.client.delete(f"/api/account/sessions/{foreign['id']}").status_code == 200
    assert other.get("/api/app").status_code == 401
    assert admin.client.get("/api/app").status_code == 200


def test_nobody_can_end_foreign_sessions(admin, make_user):
    eva = make_user("eva")
    [session] = admin.client.get("/api/account").json()["sessions"]
    assert eva.client.delete(f"/api/account/sessions/{session['id']}").status_code == 404


def test_admin_reset_and_new_setup(app, admin, make_user):
    eva = make_user("eva")
    users = admin.client.get("/api/admin/users").json()
    eva_id = next(u["id"] for u in users if u["username"] == "eva")
    link = admin.client.post(f"/api/admin/users/{eva_id}/reset").json()["link"]
    assert eva.client.get("/api/app").status_code == 401
    client = browser(app)
    body = {"token": token_of(link), "password": "ganz-neues-passwort"}
    key, _ = enroll(client, "/api/auth/reset/start", body)
    eva.key = key
    assert login(browser(app), eva, "ganz-neues-passwort").status_code == 200


def test_disabled_user_is_out_immediately(admin, make_user):
    eva = make_user("eva")
    users = admin.client.get("/api/admin/users").json()
    eva_id = next(u["id"] for u in users if u["username"] == "eva")
    admin.client.patch(f"/api/admin/users/{eva_id}", json={"active": False})
    assert eva.client.get("/api/app").status_code == 401


def test_last_admin_cannot_be_removed(admin):
    [me] = admin.client.get("/api/admin/users").json()
    for change in ({"active": False}, {"role": "reader"}):
        assert admin.client.patch(f"/api/admin/users/{me['id']}", json=change).status_code == 409


def test_console_command_lets_a_locked_out_admin_back_in(app, admin, capsys, monkeypatch):
    monkeypatch.setattr(cli, "Settings", lambda: app.state.settings)
    monkeypatch.setattr(cli, "drop_root", lambda: None)
    assert cli.main(["reset-admin", "JAN"]) == 0
    link = next(w for w in capsys.readouterr().out.split() if "zuruecksetzen#" in w)
    client = browser(app)
    body = {"token": token_of(link), "password": "ganz-neues-passwort"}
    enroll(client, "/api/auth/reset/start", body)
    assert client.get("/api/admin/users").status_code == 200


def test_log_records_logins_and_changes_without_secrets(app, admin):
    login(browser(app), admin)
    entries = admin.client.get("/api/admin/audit").json()
    assert {"Admin-Konto eingerichtet", "Angemeldet"} <= {e["action"] for e in entries}
    assert PASSWORD not in str(entries)


def test_secrets_are_not_stored_in_clear_text(app, admin):
    with db.connect(app.state.settings.database_path) as connection:
        dump = "\n".join(connection.iterdump())
    assert PASSWORD not in dump
    assert "$argon2id$" in dump
    assert admin.codes[0] not in dump
    assert admin.client.cookies.get("session") not in dump


def test_cookies_are_locked_down_behind_https(tmp_path):
    from fastapi import Response

    from app.config import Settings
    from app.web import set_cookie

    response = Response()
    settings = Settings(app_url="https://wiki.example.de", data_dir=tmp_path)
    set_cookie(response, settings, "session", "x", 60)
    header = response.headers["set-cookie"]
    for part in ("__Host-session=x", "Secure", "HttpOnly", "SameSite=strict"):
        assert part in header
    assert settings.rp_id == "wiki.example.de"
    assert Settings(app_url="https://wiki.example.de:443").origin == "https://wiki.example.de"
