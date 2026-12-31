from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api import auth
from api.database import SessionLocal
from api.models import AuthSession, Location, Membership, User

PASSWORD = "valid-test-password-934!"


def test_login_csrf_logout_and_digest_only(account):
    user_id, _, email, public_user_id, public_location_id = account
    from api.main import app

    client = TestClient(app, base_url="https://test")
    response = client.post("/session", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201
    assert response.json()["actor"]["id"] == public_user_id
    assert response.json()["memberships"][0]["location_id"] == public_location_id
    cookie = response.cookies[auth.COOKIE_NAME]
    repeated = client.post("/session", json={"email": email, "password": PASSWORD})
    assert repeated.status_code == 201
    assert repeated.cookies[auth.COOKIE_NAME] != cookie
    cookie = repeated.cookies[auth.COOKIE_NAME]
    cookie_header = response.headers["set-cookie"].lower()
    assert (
        "httponly" in cookie_header
        and "secure" in cookie_header
        and "samesite=lax" in cookie_header
    )
    assert auth.digest(cookie) != cookie
    with SessionLocal() as db:
        record = db.get(AuthSession, auth.digest(cookie))
        assert record is not None and record.user_id == user_id
        assert record.token_digest != cookie
    current = client.get("/session")
    assert current.status_code == 200
    assert current.json()["actor"]["id"] == public_user_id
    assert current.json()["memberships"][0]["location_id"] == public_location_id
    csrf = current.json()["csrf_token"]
    assert client.delete("/session").status_code == 403
    assert (
        client.delete("/session", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    )
    assert (
        client.delete(
            "/session",
            headers={"X-CSRF-Token": csrf, "Origin": "https://attacker.invalid"},
        ).status_code
        == 403
    )
    assert client.delete("/session", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.get("/session").status_code == 401


def test_invalid_and_disabled_credentials(account):
    user_id, _, email, _, _ = account
    from api.main import app

    client = TestClient(app, base_url="https://test")
    assert (
        client.post(
            "/session", json={"email": email, "password": "wrong-password"}
        ).status_code
        == 401
    )
    with SessionLocal.begin() as db:
        user = db.get(User, user_id)
        assert user is not None
        user.disabled = True
    assert (
        client.post("/session", json={"email": email, "password": PASSWORD}).status_code
        == 401
    )


def test_cli_provisioning_and_duplicate_rejection(monkeypatch):
    import sys

    from api import provision

    email = f"cli-{uuid4().hex}@example.test"
    answers = iter([PASSWORD, PASSWORD, PASSWORD, PASSWORD])
    monkeypatch.setattr(provision, "getpass", lambda _: next(answers))
    monkeypatch.setattr(
        sys,
        "argv",
        ["provision", "--email", email, "--location", "CLI Test", "--role", "operator"],
    )
    provision.main()
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        assert user.password_hash.startswith("$argon2id$")
        assert auth.password_hash.verify(PASSWORD, user.password_hash)
    with pytest.raises(SystemExit):
        provision.main()
    with SessionLocal.begin() as db:
        db.query(Membership).filter(Membership.user_id == user.id).delete()
        db.delete(user)
        location = db.query(Location).filter(Location.name == "CLI Test").one()
        db.delete(location)


def test_cli_password_reset_requires_isolated_operator_and_secure_file(
    account, monkeypatch, tmp_path
):
    import sys

    from api import provision

    user_id, location_id, email, _, _ = account
    with SessionLocal() as db:
        location = db.get(Location, location_id)
        assert location is not None
        location_name = location.name

    password_file = tmp_path / "operator.password"
    password_file.write_text("temporary-demo-password-9482\n", encoding="utf-8")
    password_file.chmod(0o600)
    monkeypatch.setattr(provision, "require_isolated_target", lambda: "test-url")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "provision",
            "--email",
            email,
            "--location",
            location_name,
            "--reset-existing",
            "--password-file",
            str(password_file),
        ],
    )

    provision.main()

    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")
        assert auth.password_hash.verify(
            "temporary-demo-password-9482", user.password_hash
        )
        membership = db.query(Membership).filter_by(user_id=user_id).one()
        assert membership.location_id == location_id
        assert membership.role == "operator"


def test_cli_password_reset_rejects_insecure_password_file(
    account, monkeypatch, tmp_path
):
    import sys

    from api import provision

    _user_id, _location_id, email, _, _ = account
    password_file = tmp_path / "operator.password"
    password_file.write_text("temporary-demo-password-9482\n", encoding="utf-8")
    password_file.chmod(0o644)
    monkeypatch.setattr(provision, "require_isolated_target", lambda: "test-url")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "provision",
            "--email",
            email,
            "--location",
            "unused",
            "--reset-existing",
            "--password-file",
            str(password_file),
        ],
    )
    with pytest.raises(SystemExit):
        provision.main()


def test_idle_absolute_expiry_and_membership_revocation(account, monkeypatch):
    user_id, _location_id, email, _, _ = account
    from api.main import app

    client = TestClient(app, base_url="https://test")
    client.post("/session", json={"email": email, "password": PASSWORD})
    now = datetime.now(UTC)
    monkeypatch.setattr(auth, "utc_now", lambda: now + timedelta(minutes=31))
    assert client.get("/session").status_code == 401

    with SessionLocal.begin() as db:
        old = AuthSession(
            token_digest=auth.digest("fixed-old-token"),
            user_id=user_id,
            created_at=now - timedelta(hours=13),
            last_seen_at=now,
            absolute_expires_at=now + timedelta(hours=12),
        )
        db.add(old)
    monkeypatch.setattr(auth, "utc_now", lambda: now + timedelta(hours=12))
    client.cookies.set(auth.COOKIE_NAME, "fixed-old-token")
    assert client.get("/session").status_code == 401

    client.cookies.clear()
    client.post("/session", json={"email": email, "password": PASSWORD})
    with SessionLocal.begin() as db:
        db.query(Membership).filter(Membership.user_id == user_id).delete()
    assert client.get("/session").status_code == 200


def test_operator_dependency_enforces_viewer_and_location_scope(account):
    from typing import Annotated

    from fastapi import Depends, FastAPI

    user_id, _location_id, email, _, public_location_id = account
    app = FastAPI()

    @app.post("/locations/{location_id}/write")
    def write(_: Annotated[Membership, Depends(auth.require_operator)]):
        return {"ok": True}

    client = TestClient(app, base_url="https://test")
    from api.main import app as api_app

    login_client = TestClient(api_app, base_url="https://test")
    login_client.post("/session", json={"email": email, "password": PASSWORD})
    client.cookies.update(login_client.cookies)
    assert client.post(f"/locations/{public_location_id}/write").status_code == 200
    assert client.post(f"/locations/{uuid4()}/write").status_code == 404
    with SessionLocal.begin() as db:
        db.query(Membership).filter(Membership.user_id == user_id).update(
            {"role": "viewer"}
        )
    assert client.post(f"/locations/{public_location_id}/write").status_code == 403
    with SessionLocal.begin() as db:
        db.query(Membership).filter(Membership.user_id == user_id).delete()
    assert client.post(f"/locations/{public_location_id}/write").status_code == 404
