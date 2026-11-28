import subprocess
from types import SimpleNamespace

import pytest

from app.services import release_shots


@pytest.fixture
def frontend(tmp_path, monkeypatch):
    root = tmp_path / "static"
    root.mkdir()
    (root / "package.json").write_text('{"name": "product"}')
    (root / "package-lock.json").write_text('{"lockfileVersion": 3, "v": 1}')
    npm = tmp_path / "npm"
    npm.write_text("#!/bin/sh\n")
    monkeypatch.setattr(release_shots, "node_binary", lambda: str(tmp_path / "node"))
    monkeypatch.setattr(release_shots.shutil, "which", lambda name: str(npm) if name == "npm" else None)
    monkeypatch.setattr(release_shots, "SHOTS_ROOT", SimpleNamespace(path=lambda: tmp_path / "shots"))
    calls = []

    def run(command, cwd, **kwargs):
        assert "--legacy-peer-deps" in command
        calls.append(command[1])
        (cwd / "node_modules" / "vite").mkdir(parents=True, exist_ok=True)
        return subprocess.CompletedProcess(command, 0, "", "")
    monkeypatch.setattr(release_shots.subprocess, "run", run)
    return root, calls


def test_packages_are_installed_once_then_reused(frontend):
    root, calls = frontend
    assert release_shots.ensure_frontend_dependencies(root) == ""
    assert calls == ["ci"] and release_shots.frontend_dependencies_current(root)
    assert release_shots.ensure_frontend_dependencies(root) == ""
    assert calls == ["ci"]                                  # nothing changed: no second install


def test_a_changed_lock_file_triggers_a_reinstall(frontend):
    root, calls = frontend
    release_shots.ensure_frontend_dependencies(root)
    (root / "package-lock.json").write_text('{"lockfileVersion": 3, "v": 2}')   # new release changed deps
    assert not release_shots.frontend_dependencies_current(root)
    assert release_shots.ensure_frontend_dependencies(root) == "" and calls == ["ci", "ci"]


def test_a_failed_install_reports_why_and_is_retried(frontend, monkeypatch):
    root, calls = frontend
    monkeypatch.setattr(release_shots.subprocess, "run", lambda command, cwd, **kw: subprocess.CompletedProcess(
        command, 1, "", "npm ERR! code E401\nnpm ERR! Unable to authenticate, need: Bearer abc.def"))
    reason = release_shots.ensure_frontend_dependencies(root)
    assert reason.startswith("Installing the product frontend's packages failed: npm ERR! code E401")
    assert "abc.def" not in reason                          # secrets never reach the run log or UI
    assert not release_shots.frontend_dependencies_current(root)


def test_a_manual_install_without_a_stamp_is_trusted(frontend):
    root, calls = frontend
    (root / "node_modules" / "vite").mkdir(parents=True)
    assert release_shots.ensure_frontend_dependencies(root) == "" and calls == []


def test_the_quick_readiness_check_never_installs(frontend, monkeypatch):
    root, calls = frontend
    monkeypatch.setattr(release_shots, "ui_root", lambda: root)
    monkeypatch.setattr("app.config.settings.release_shots_enabled", True)
    quick = release_shots.readiness()
    assert quick["ok"] is False and "installed automatically" in quick["reason"] and calls == []
    assert release_shots.readiness(install=True)["ok"] is True and calls == ["ci"]


def test_without_a_lock_file_package_json_changes_trigger_a_reinstall(frontend):
    root, calls = frontend
    (root / "package-lock.json").unlink()                   # as on go_services main
    assert release_shots.ensure_frontend_dependencies(root) == "" and calls == ["install"]
    assert release_shots.ensure_frontend_dependencies(root) == "" and calls == ["install"]
    (root / "package.json").write_text('{"name": "product", "dependencies": {"x": "1"}}')
    assert release_shots.ensure_frontend_dependencies(root) == "" and calls == ["install", "install"]


def test_npm_errors_are_reported_not_its_notices():
    output = ("npm notice New major version of npm available! 10.9.9 -> 12.2.0\nnpm notice To update run: npm i -g npm\n"
              "npm error Cannot read properties of null (reading 'edgesOut')\n"
              "npm error A complete log of this run can be found in: /home/app/.npm/_logs/x.log\n")
    assert release_shots._npm_failure(output) == "npm error Cannot read properties of null (reading 'edgesOut')"
