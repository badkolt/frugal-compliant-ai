import pytest

from frugal import data_dir


@pytest.fixture(scope="session")
def data():
    d = data_dir()
    if not (d / "manifest.json").exists():
        pytest.skip("data missing: uv run python -m frugal.data_gen --scale 1")
    return d
