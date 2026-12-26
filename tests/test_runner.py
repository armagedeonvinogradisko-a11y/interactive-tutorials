from runner import run_python


def test_python_output():
    result = run_python("print('Hello')\n")
    assert result["output"] == "text"
    assert result["text"].strip() == "Hello"


def test_restricted_import():
    result = run_python("import os\nprint('x')\n")
    assert result["output"] == "exception"
    assert "отключён" in result["text"]


def test_timeout():
    result = run_python("while True:\n    pass\n")
    assert result["output"] == "exception"
    assert "лимит времени" in result["text"]
