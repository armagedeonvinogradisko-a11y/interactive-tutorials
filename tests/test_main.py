# -*- coding: utf-8 -*-
import json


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
