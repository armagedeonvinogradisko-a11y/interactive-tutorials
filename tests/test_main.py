# -*- coding: utf-8 -*-
import json


def test_index_renders_welcome(client):
    r = client.get("/", headers={"Host": "localhost"})
    assert r.status_code == 200
    assert "Learn" in r.text


def test_signin_returns_501(client):
    r = client.get("/signin?email=a@b.com", headers={"Host": "localhost"})
    assert r.status_code == 501
    assert json.loads(r.data)["status"] == "error"


def test_signup_returns_501(client):
    r = client.get("/signup", headers={"Host": "localhost"})
    assert r.status_code == 501
    assert json.loads(r.data)["status"] == "error"


def test_code_execution_rejects_invalid_payload(client):
    r = client.post("/", data="not-json", content_type="application/json",
                    headers={"Host": "localhost"})
    assert r.status_code == 400
    assert json.loads(r.data)["error"] == "invalid_request"


def test_code_execution_rejects_empty_code(client):
    r = client.post("/", json={"code": "   "}, headers={"Host": "localhost"})
    assert r.status_code == 400
    assert json.loads(r.data)["error"] == "empty_code"


def test_code_execution_rejects_oversized_code(client):
    r = client.post("/", json={"code": "x" * 20001}, headers={"Host": "localhost"})
    assert r.status_code == 413
    assert json.loads(r.data)["error"] == "code_too_large"
