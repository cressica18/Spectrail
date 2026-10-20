import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture
def broken_db_session():
    """Fixture that deliberately raises an error during setup to test UNV_TEST_ERROR."""
    raise RuntimeError("Database connection failed during fixture initialization")
