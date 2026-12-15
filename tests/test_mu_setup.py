"""Tests for the per-user portable installer (package/mu_setup.py)."""
import importlib.util
import os
import zipfile

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_PATH = os.path.join(_HERE, "..", "package", "mu_setup.py")
_spec = importlib.util.spec_from_file_location("mu_setup", _PATH)
mu_setup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mu_setup)


def test_target_dir_uses_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert mu_setup.target_dir() == os.path.join(str(tmp_path), "MuFork")


def test_already_installed_checks_marker_and_exe(tmp_path):
    target = tmp_path / "MuFork"
    target.mkdir()
    assert mu_setup.already_installed(str(target)) is False
    (target / "Mu.exe").touch()
    assert mu_setup.already_installed(str(target)) is False
    (target / mu_setup.MARKER_NAME).write_text(mu_setup.BUNDLE_VERSION + "\n")
    assert mu_setup.already_installed(str(target)) is True
    (target / mu_setup.MARKER_NAME).write_text("older-version\n")
    assert mu_setup.already_installed(str(target)) is False


def test_install_bundle_extracts_and_writes_marker(tmp_path):
    zip_path = tmp_path / "MuFork.zip"
    with zipfile.ZipFile(str(zip_path), "w") as zf:
        zf.writestr("MuFork/Mu.exe", "fake-launcher")
        zf.writestr("MuFork/appvenv/pyvenv.cfg", "home = X\n")
    target = tmp_path / "install" / "MuFork"
    mu_setup.install_bundle(str(zip_path), str(target))
    assert (target / "Mu.exe").read_text() == "fake-launcher"
    assert mu_setup.already_installed(str(target)) is True


@pytest.fixture
def _stub_shortcut_env(monkeypatch, tmp_path):
    # create_shortcuts must never be fatal; exercise it with no COM
    # available in the test env by ensuring it returns cleanly either way.
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


def test_create_shortcuts_never_raises(_stub_shortcut_env, tmp_path):
    target = tmp_path / "MuFork"
    target.mkdir()
    (target / "Mu.exe").touch()
    mu_setup.create_shortcuts(str(target))  # must not raise
