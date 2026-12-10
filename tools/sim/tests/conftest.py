"""Shared fixtures. Each test gets its own empty store directory."""

import os
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))


@pytest.fixture
def root(tmp_path, monkeypatch):
    store_root = tmp_path / "store"
    store_root.mkdir()
    monkeypatch.setenv("KIMEMORY_DIR", str(store_root))
    monkeypatch.setenv("SIM_NO_FETCH", "1")
    monkeypatch.setenv("SIM_HOST", "test-host")
    return store_root
