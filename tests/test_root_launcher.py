from __future__ import annotations

import os
import sqlite3
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="The supported launcher is a Windows PowerShell entry point.")
def test_root_start_script_reaches_launcher_in_isolated_project_root(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parent.parent
    isolated_root = tmp_path / "project"
    scripts_dir = isolated_root / "scripts"
    python_scripts_dir = isolated_root / ".venv" / "Scripts"
    scripts_dir.mkdir(parents=True)
    python_scripts_dir.mkdir(parents=True)

    for relative_path in (
        Path("start.ps1"),
        Path("scripts/start_ecobi.ps1"),
        Path("scripts/ecobi_launcher.py"),
        Path("scripts/ollama_bootstrap.ps1"),
    ):
        destination = isolated_root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project_root / relative_path, destination)

    python_executable = Path(sys.executable)
    shutil.copy2(python_executable, python_scripts_dir / "python.exe")
    venv_config = python_executable.parents[1] / "pyvenv.cfg"
    shutil.copy2(venv_config, isolated_root / ".venv" / "pyvenv.cfg")

    environment = os.environ.copy()
    site_packages = python_executable.parents[1] / "Lib" / "site-packages"
    environment["PYTHONPATH"] = os.pathsep.join((str(site_packages), str(project_root)))

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-File",
            str(isolated_root / "start.ps1"),
            "-CheckOnly",
            "-Port",
            "18086",
        ],
        cwd=isolated_root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Runtime Python detectado" in result.stdout
    assert "Modo --check-only concluído com êxito." in result.stdout
    assert (isolated_root / "data" / "logs" / "ecobi.log").is_file()
    assert not (isolated_root / "data" / "runtime" / "ecobi.db").exists()
    canary_db = isolated_root / "data" / "runtime" / "ecobi.db"
    canary_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(canary_db) as connection:
        connection.execute("CREATE TABLE canary (value TEXT NOT NULL)")
        connection.execute("INSERT INTO canary VALUES (?)", ("preserve-me",))
    original_db_bytes = canary_db.read_bytes()

    preserve_result = subprocess.run(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-File",
            str(isolated_root / "start.ps1"),
            "-CheckOnly",
            "-Port",
            "18086",
        ],
        cwd=isolated_root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert preserve_result.returncode == 0, preserve_result.stdout + preserve_result.stderr
    assert "Modo --check-only concluído com êxito." in preserve_result.stdout
    assert canary_db.read_bytes() == original_db_bytes


@pytest.mark.skipif(sys.platform != "win32", reason="The supported launcher is a Windows PowerShell entry point.")
def test_start_ecobi_accepts_python_3_11_plus_and_checks_declared_imports(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parent.parent
    start_script = project_root / "scripts" / "start_ecobi.ps1"
    content = start_script.read_text(encoding="utf-8")

    assert "Resolve-EcoBIPythonLauncher" in content
    assert "'-3', '--version'" not in content
    assert "-3 --version" in content
    assert "[version]'3.11'" in content
    assert "httpx" in content

    ast_check = subprocess.run(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-Command",
            (
                "$errors = $null; "
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{project_root / 'start.ps1'}', [ref]$null, [ref]$errors); "
                "if ($errors) { throw ($errors | Out-String) }; "
                f"[void][System.Management.Automation.Language.Parser]::ParseFile('{start_script}', [ref]$null, [ref]$errors); "
                "if ($errors) { throw ($errors | Out-String) }; "
                "Write-Output 'AST_OK'"
            ),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert ast_check.returncode == 0, ast_check.stdout + ast_check.stderr
    assert "AST_OK" in ast_check.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="The supported launcher is a Windows PowerShell entry point.")
def test_root_start_script_serves_health_and_onboarding_then_shuts_down_cleanly(tmp_path: Path) -> None:
    import socket
    import time
    import httpx

    project_root = Path(__file__).resolve().parent.parent
    isolated_root = tmp_path / "live_project"
    python_scripts_dir = isolated_root / ".venv" / "Scripts"
    python_scripts_dir.mkdir(parents=True)

    for relative_path in (
        Path("start.ps1"),
        Path("scripts/start_ecobi.ps1"),
        Path("scripts/ecobi_launcher.py"),
        Path("scripts/ollama_bootstrap.ps1"),
    ):
        destination = isolated_root / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project_root / relative_path, destination)

    for folder in ("backend", "frontend"):
        shutil.copytree(
            project_root / folder,
            isolated_root / folder,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )

    python_executable = Path(sys.executable)
    shutil.copy2(python_executable, python_scripts_dir / "python.exe")
    shutil.copy2(python_executable.parents[1] / "pyvenv.cfg", isolated_root / ".venv" / "pyvenv.cfg")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    environment = os.environ.copy()
    site_packages = python_executable.parents[1] / "Lib" / "site-packages"
    environment["PYTHONPATH"] = os.pathsep.join((str(site_packages), str(isolated_root)))
    environment["ECOBI_DATA_DIR"] = str(isolated_root / "data" / "runtime")
    environment["ECOBI_EXPORTS_DIR"] = str(isolated_root / "data" / "powerbi_exports")
    environment["ECOBI_DB_PATH"] = str(isolated_root / "data" / "runtime" / "ecobi.db")

    proc = subprocess.Popen(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-File",
            str(isolated_root / "start.ps1"),
            "-Port",
            str(port),
            "-NoBrowser",
        ],
        cwd=isolated_root,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        base_url = f"http://127.0.0.1:{port}"
        deadline = time.time() + 45
        health_data = None
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                resp = httpx.get(f"{base_url}/api/health", timeout=2.0, trust_env=False)
                if resp.status_code == 200:
                    health_data = resp.json()
                    break
            except Exception:
                time.sleep(0.4)
        if health_data is None:
            proc.terminate()
            captured_out = ""
            try:
                captured_out, _ = proc.communicate(timeout=5)
            except Exception:
                pass
            pytest.fail(f"Isolated start.ps1 server did not become healthy. Output:\n{captured_out}")
        assert health_data["block_external_ai"] is True
        onb = httpx.get(f"{base_url}/static/onboarding.js", timeout=5.0, trust_env=False)
        assert onb.status_code == 200
        assert "eco-tour-cutout-mask" in onb.text
    finally:
        import psutil

        try:
            parent = psutil.Process(proc.pid)
            children = parent.children(recursive=True)
        except Exception:
            children = []

        for child in children:
            try:
                child.terminate()
            except Exception:
                pass
        proc.terminate()
        _, alive = psutil.wait_procs(children, timeout=8)
        for p in alive:
            try:
                p.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)

        still_alive = [p for p in children if p.is_running()]
        assert not still_alive, f"Residual launcher child processes after shutdown: {still_alive}"
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as verify_sock:
            verify_sock.bind(("127.0.0.1", port))

    isolated_db = isolated_root / "data" / "runtime" / "ecobi.db"
    assert isolated_db.is_file()
    with sqlite3.connect(isolated_db) as conn:
        assert conn.execute("PRAGMA integrity_check;").fetchall() == [("ok",)]
        assert conn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []
