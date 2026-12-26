# -*- coding: utf-8 -*-
import json
import pytest
from auth import db, User, CompletedLesson

@pytest.fixture(autouse=True)
def clean_users(app):
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.create_all()
        yield
        db.session.remove()
        db.drop_all()

def csrf(client):
    client.get("/signup", headers={"Host": "localhost"})
    with client.session_transaction() as session:
        return session["_csrf_token"]

def test_index_renders_welcome(client):
    r = client.get("/", headers={"Host": "localhost"})
    assert r.status_code == 200 and "Learn" in r.text

def test_signup_creates_user_and_signs_in(client, app):
    token = csrf(client)
    response = client.post("/signup", data={"csrf_token": token, "email": "Student@Example.com", "password": "a-very-long-password"}, headers={"Host": "localhost"})
    assert response.status_code == 302
    with app.app_context():
        user = User.query.filter_by(email="student@example.com").first()
        assert user and user.check_password("a-very-long-password")
        assert user.password_hash != "a-very-long-password"
    assert client.get("/account", headers={"Host": "localhost"}).status_code == 200

def test_signup_rejects_short_password(client):
    response = client.post("/signup", data={"csrf_token": csrf(client), "email": "student@example.com", "password": "short"}, headers={"Host": "localhost"})
    assert response.status_code == 200 and b"10" in response.data
    with client.application.app_context():
        assert User.query.count() == 0

def test_signup_requires_csrf(client):
    response = client.post("/signup", data={"email": "student@example.com", "password": "a-very-long-password"}, headers={"Host": "localhost"})
    assert response.status_code == 400

def test_signin_and_logout(client):
    client.post("/signup", data={"csrf_token": csrf(client), "email": "student@example.com", "password": "a-very-long-password"}, headers={"Host": "localhost"})
    client.get("/account", headers={"Host": "localhost"})
    with client.session_transaction() as session:
        token = session["_csrf_token"]
    assert client.post("/logout", data={"csrf_token": token}, headers={"Host": "localhost"}).status_code == 302
    response = client.post("/signin", data={"csrf_token": csrf(client), "email": "student@example.com", "password": "a-very-long-password"}, headers={"Host": "localhost"})
    assert response.status_code == 302
    assert client.get("/account", headers={"Host": "localhost"}).status_code == 200

def test_signin_rejects_wrong_password(client):
    response = client.post("/signin", data={"csrf_token": csrf(client), "email": "missing@example.com", "password": "wrong"}, headers={"Host": "localhost"})
    assert response.status_code == 200 and b"incorrect" in response.data

def test_progress_requires_authentication(client):
    response = client.get("/en/progress", headers={"Host": "localhost"})
    assert response.status_code == 302 and "/signin" in response.headers["Location"]


def test_completed_lesson_is_saved_once(client, app):
    client.post("/signup", data={"csrf_token": csrf(client), "email": "progress@example.com", "password": "a-very-long-password"}, headers={"Host": "localhost"})
    client.get("/account", headers={"Host": "localhost"})
    with client.session_transaction() as session:
        token = session["_csrf_token"]
    payload = {"language": "en", "tutorial": "Hello, World!"}
    first = client.post("/api/progress", json=payload, headers={"Host": "localhost", "X-CSRFToken": token})
    second = client.post("/api/progress", json=payload, headers={"Host": "localhost", "X-CSRFToken": token})
    assert first.status_code == 200 and second.status_code == 200
    with app.app_context():
        assert CompletedLesson.query.count() == 1
    page = client.get("/en/progress", headers={"Host": "localhost"})
    assert b"Hello, World!" in page.data

def test_code_execution_rejects_invalid_payload(client):
    r = client.post("/", data="not-json", content_type="application/json", headers={"Host": "localhost"})
    assert r.status_code == 400 and json.loads(r.data)["error"] == "invalid_request"

def test_code_execution_rejects_empty_code(client):
    r = client.post("/", json={"code": "   "}, headers={"Host": "localhost"})
    assert r.status_code == 400 and json.loads(r.data)["error"] == "empty_code"

def test_code_execution_rejects_oversized_code(client):
    r = client.post("/", json={"code": "x" * 20001}, headers={"Host": "localhost"})
    assert r.status_code == 413 and json.loads(r.data)["error"] == "code_too_large"
