import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("JRA_MODE", "mock")


@pytest.fixture
def mock_settings(tmp_path):
    from core.config import Settings
    return Settings(jra_mode="mock", local_store_path=str(tmp_path / "store.json"), search_provider="none")
