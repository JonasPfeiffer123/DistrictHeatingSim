"""License texts next to the Windows exe (``build_common.collect_licenses``)."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def build_common():
    spec = importlib.util.spec_from_file_location("build_common", ROOT / "build_common.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_collects_the_licenses_of_bundled_packages_only(build_common, tmp_path):
    for module in ("numpy", "PySide6", "pytest.py"):
        (tmp_path / "_internal" / module).mkdir(parents=True)

    assert build_common.collect_licenses(tmp_path) == []

    assert (tmp_path / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    assert (tmp_path / "THIRD_PARTY_NOTICES.md").is_file()
    for name in ("LGPL-3.0.txt", "GPL-3.0.txt"):
        assert "GENERAL PUBLIC LICENSE" in (tmp_path / "licenses" / name).read_text(encoding="utf-8")
    packages = (tmp_path / "licenses" / "PACKAGES.txt").read_text(encoding="utf-8")
    assert "\nnumpy " in packages and "\nPySide6_Essentials " in packages
    assert "\npandas " not in packages
    assert list((tmp_path / "licenses").glob("numpy-*/**/LICENSE*"))
    assert not list((tmp_path / "licenses").rglob("*Commercial*"))


def test_warns_about_gpl_only_packages(build_common, tmp_path, monkeypatch, capsys):
    (tmp_path / "_internal" / "numpy").mkdir(parents=True)
    monkeypatch.setattr(build_common, "_license_name", lambda meta: "GNU General Public License v2 (GPLv2)")
    build_common.collect_licenses(tmp_path)
    assert "numpy is only available under the GPL" in capsys.readouterr().out
