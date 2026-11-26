from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fake_keitaro import FakeKeitaro

ROOT = Path(__file__).resolve().parent.parent


def alembic_config(database_url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture
def database_url(tmp_path) -> str:
    url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(
        _env_file=None,
        keitaro_url="https://keitaro.test",
        keitaro_api_key="test-key",
        campaign_prefix="test_kuliyev_",
        database_url=database_url,
    )


@pytest.fixture
def keitaro() -> FakeKeitaro:
    return FakeKeitaro()


@pytest.fixture
def client(settings, keitaro):
    with TestClient(create_app(settings, keitaro)) as test_client:
        yield test_client
