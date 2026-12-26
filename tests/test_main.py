# -*- coding: utf-8 -*-
import json
import uuid


def test_index_renders_welcome(client):
    r = client.get("/", headers={"Host": "localhost"})
    assert r.status_code == 200
    assert "Learn" in r.text


def test_signin_endpoint_is_available(client):
    r = client.get("/signin", headers={"Host": "localhost"})
    assert r.status_code == 200
    assert json.loads(r.data)["endpoint"] == "/api/auth/signin"


def test_signup_endpoint_is_available(client):
    r = client.get("/signup", headers={"Host": "localhost"})
    assert r.status_code == 200
    assert json.loads(r.data)["endpoint"] == "/api/auth/signup"


def test_python_code_executes(client):
    r = client.post(
        "/Welcome",
        headers={"Host": "localhost"},
        json={"code": "print('hello from test')"},
    )
    assert r.status_code == 200
    payload = r.get_json()
    assert payload["output"] == "text"
    assert payload["text"].strip() == "hello from test"


def test_signup_signin_and_signout(client):
    email = "student-" + uuid.uuid4().hex + "@example.com"
    signup = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "correct horse"},
    )
    assert signup.status_code == 201
    assert signup.get_json()["user"]["email"] == email

    assert client.get("/api/auth/me").get_json()["user"]["email"] == email
    assert client.post("/api/auth/signout").status_code == 200
    assert client.get("/api/auth/me").get_json()["user"] is None

    signin = client.post(
        "/api/auth/signin",
        json={"email": email, "password": "correct horse"},
    )
    assert signin.status_code == 200
