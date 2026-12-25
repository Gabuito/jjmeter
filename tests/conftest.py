import pytest

from bench.placeholder import build


@pytest.fixture(scope="session")
def delivery(tmp_path_factory):
    return build(tmp_path_factory.mktemp("ensaio"))
