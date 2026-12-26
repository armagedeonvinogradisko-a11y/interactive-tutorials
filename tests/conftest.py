# -*- coding: utf-8 -*-
import os
os.environ["DEFAULT_DOMAIN"] = os.environ.get("DEFAULT_DOMAIN", "learnpython.org")
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
import pytest
import main

@pytest.fixture(scope="session")
def app():
    main.app.config.update(TESTING=True)
    return main.app

@pytest.fixture(scope="session")
def client(app):
    return app.test_client()

@pytest.fixture(scope="session")
def tutorial_data():
    return main.tutorial_data
