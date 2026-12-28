import os
import uuid
from pathlib import Path

import psycopg
import pytest

from signal_scout.matching import TitleMatcher

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def matcher():
    return TitleMatcher.from_file(ROOT / "config/match_rules.yaml")


@pytest.fixture
def connect():
    """Opens connections to a brand-new schema, which is dropped after the test."""
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("TEST_DATABASE_URL is not set")
    schema = f"test_{uuid.uuid4().hex}"

    def open_connection():
        return psycopg.connect(dsn, options=f"-c search_path={schema}")

    with psycopg.connect(dsn) as admin:
        admin.execute(f"create schema {schema}")
    try:
        with open_connection() as conn:
            conn.execute((ROOT / "sql/001_init.sql").read_text("utf-8"))
        yield open_connection
    finally:
        with psycopg.connect(dsn) as admin:
            admin.execute(f"drop schema {schema} cascade")
