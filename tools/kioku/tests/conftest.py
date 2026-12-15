"""Shared fixtures. Each test gets its own empty store directory."""

import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))


@pytest.fixture
def root(tmp_path, monkeypatch):
    store_root = tmp_path / "store"
    store_root.mkdir()
    monkeypatch.setenv("KIOKU_DIR", str(store_root))
    monkeypatch.delenv("KIMEMORY_DIR", raising=False)
    monkeypatch.setenv("KIOKU_NO_FETCH", "1")
    monkeypatch.delenv("SIM_NO_FETCH", raising=False)
    monkeypatch.setenv("KIOKU_HOST", "test-host")
    monkeypatch.delenv("SIM_HOST", raising=False)
    return store_root
