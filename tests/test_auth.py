import auth


def test_account_and_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "DB_PATH", str(tmp_path / "app.db"))
    auth.init_db()
    user = auth.create_user("student@example.com", "correct horse")
    assert user["email"] == "student@example.com"
    assert auth.authenticate("student@example.com", "correct horse")["id"] == user["id"]
    assert auth.authenticate("student@example.com", "wrong") is None
    auth.mark_completed(user["id"], "learnpython.org", "en", "Hello")
    assert auth.get_progress(user["id"], "learnpython.org")[0]["chapter"] == "Hello"
