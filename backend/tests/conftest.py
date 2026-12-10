import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_demo_state(tmp_path_factory, monkeypatch):
    """Every test gets its own empty demo state, so tests never write into the
    running app's state folder and live answers never leak between tests."""
    from app import likelihood, state
    monkeypatch.setattr(state, "STATE_DIR", tmp_path_factory.mktemp("state"))
    likelihood._models.clear()
    yield
    likelihood._models.clear()
