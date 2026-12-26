"""Credential-free Python runner for local development.

Production deployments should use an isolated runner container.
"""
from __future__ import annotations

import ast
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_CODE_BYTES = 32_000
MAX_OUTPUT_BYTES = 32_000
TIMEOUT_SECONDS = 4
SAFE_MODULES = {"math", "random", "statistics", "decimal", "fractions"}
BLOCKED_NAMES = {
    "__builtins__", "__import__", "breakpoint", "compile", "eval", "exec",
    "getattr", "globals", "help", "locals", "open", "setattr", "vars",
}
BLOCKED_MODULES = {
    "os", "sys", "subprocess", "socket", "pathlib", "shutil", "ctypes",
    "importlib", "pickle", "marshal", "resource",
}


class RunnerError(ValueError):
    pass


def _validate(source: str) -> None:
    if len(source.encode("utf-8")) > MAX_CODE_BYTES:
        raise RunnerError("Код слишком длинный. Максимальный размер — 32 КБ.")
    try:
        tree = ast.parse(source, mode="exec")
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name.split(".")[0] for alias in node.names]
            if any(module in BLOCKED_MODULES or module not in SAFE_MODULES for module in modules):
                raise RunnerError("Импорт этого модуля отключён в учебном режиме.")
        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "").split(".")[0]
            if module not in SAFE_MODULES:
                raise RunnerError("Импорт этого модуля отключён в учебном режиме.")
        elif isinstance(node, ast.Name) and node.id in BLOCKED_NAMES:
            raise RunnerError("Эта функция отключена в учебном режиме.")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise RunnerError("Доступ к системным атрибутам отключён.")


def _kill_process(process: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _limit_process_resources() -> None:
    if os.name == "nt":
        return
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (1 * 1024 * 1024, 1 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
    except (ImportError, OSError, ValueError):
        pass


def run_python(source: str, stdin: str = "") -> dict[str, str]:
    try:
        _validate(source)
        if len(stdin.encode("utf-8")) > 8_000:
            raise RunnerError("Ввод слишком длинный.")
    except RunnerError as error:
        return {"output": "exception", "text": str(error)}
    with tempfile.TemporaryDirectory(prefix="interactive-tutorial-") as directory:
        script = Path(directory) / "main.py"
        script.write_text(source, encoding="utf-8")
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
        }
        process = subprocess.Popen(
            [sys.executable, "-I", "-S", str(script)],
            cwd=directory,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=(os.name != "nt"),
            preexec_fn=_limit_process_resources if os.name != "nt" else None,
        )
        try:
            stdout, stderr = process.communicate(stdin, timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            _kill_process(process)
            process.communicate()
            return {
                "output": "exception",
                "text": "Выполнение остановлено: превышен лимит времени (4 секунды).",
            }
    text = (stdout + stderr)[:MAX_OUTPUT_BYTES]
    if process.returncode:
        return {"output": "exception", "text": text or "Программа завершилась с ошибкой."}
    return {"output": "text", "text": text}
