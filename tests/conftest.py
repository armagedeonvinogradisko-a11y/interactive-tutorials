# -*- coding: utf-8 -*-
import os
import sys

# Deterministic host for tests.
os.environ["DEFAULT_DOMAIN"] = os.environ.get("DEFAULT_DOMAIN", "learnpython.org")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
import main


@pytest.fixture(scope="session")
def app():
    return main.app


@pytest.fixture(scope="session")
def client(app):
    return app.test_client()


@pytest.fixture(scope="session")
def tutorial_data():
    return main.tutorial_data
