"""Load the protocol client without importing Home Assistant."""

import importlib.util
import sys
from pathlib import Path

import pytest

API_PATH = Path(__file__).resolve().parent.parent / "custom_components" / "komodo_fireplace" / "api.py"


@pytest.fixture(scope="session")
def api():
    spec = importlib.util.spec_from_file_location("komodo_api", API_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["komodo_api"] = module
    spec.loader.exec_module(module)
    return module
