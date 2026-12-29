"""Source-only Isaac extensions must not be imported by the version reporter."""

import importlib.metadata
import sys

import pytest

from scripts.diagnostics import run_windows_sim as launcher


@pytest.mark.parametrize("name,manifest,body,version", [
    ("isaaclab", "config/extension.toml", '[package]\nversion = "0.54.3"', "0.54.3"),
    ("leisaac", "pyproject.toml", '[project]\nname="leisaac"\nversion="0.4.0"', "0.4.0"),
])
def test_source_tree_reports_active_version_without_import(tmp_path, monkeypatch, name, manifest, body, version):
    (tmp_path / name).mkdir()
    (tmp_path / name / "__init__.py").write_text("raise RuntimeError('too early')")
    path = tmp_path / manifest
    path.parent.mkdir(exist_ok=True)
    path.write_text(body)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "unrelated install")
    assert launcher.dependency_version(name) == version
    assert name not in sys.modules


def test_missing_dependency_is_not_silently_accepted(monkeypatch):
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: None)

    def missing(name):
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", missing)
    with pytest.raises(importlib.metadata.PackageNotFoundError):
        launcher.dependency_version("isaaclab")


def test_other_distributions_use_installed_version(monkeypatch):
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "0.4.4")
    assert launcher.dependency_version("lerobot") == "0.4.4"
