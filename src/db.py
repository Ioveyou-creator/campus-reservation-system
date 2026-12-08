"""TiDB Cloud database connection and initialization helpers."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import certifi
import pymysql
from pymysql.cursors import DictCursor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
SEED_PATH = PROJECT_ROOT / "sql" / "seed.sql"


def load_tidb_config() -> dict[str, Any]:
    """Load TiDB connection settings from env vars or .streamlit/secrets.toml."""
    if os.getenv("TIDB_HOST") and os.getenv("TIDB_PASSWORD"):
        return {
            "host": os.environ["TIDB_HOST"],
            "port": int(os.getenv("TIDB_PORT", "4000")),
            "user": os.environ["TIDB_USER"],
            "password": os.environ["TIDB_PASSWORD"],
            "database": os.getenv("TIDB_DATABASE", "campus_reservation"),
        }

    # Try Streamlit secrets when running inside Streamlit
    try:
        import streamlit as st

        if "tidb" in st.secrets:
            cfg = st.secrets["tidb"]
            return {
                "host": cfg["host"],
                "port": int(cfg.get("port", 4000)),
                "user": cfg["user"],
                "password": cfg["password"],
                "database": cfg.get("database", "campus_reservation"),
            }
    except Exception:
        pass

    # Fallback: parse .streamlit/secrets.toml directly for CLI scripts
    secrets_path = PROJECT_ROOT / ".streamlit" / "secrets.toml"
    if secrets_path.exists():
        import tomllib

        with secrets_path.open("rb") as f:
            data = tomllib.load(f)
        if "tidb" in data:
            cfg = data["tidb"]
            return {
                "host": cfg["host"],
                "port": int(cfg.get("port", 4000)),
                "user": cfg["user"],
                "password": cfg["password"],
                "database": cfg.get("database", "campus_reservation"),
            }

    raise RuntimeError(
        "TiDB 접속 정보가 없습니다. .streamlit/secrets.toml 또는 환경변수를 설정해 주세요."
    )


def get_connection(include_database: bool = True) -> pymysql.Connection:
    """Create a TLS-enabled PyMySQL connection to TiDB Cloud."""
    cfg = load_tidb_config()
    kwargs: dict[str, Any] = {
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "password": cfg["password"],
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "ssl": {"ca": certifi.where()},
        "autocommit": False,
        "connect_timeout": 10,
    }
    if include_database:
        kwargs["database"] = cfg["database"]
    return pymysql.connect(**kwargs)


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split SQL file text into executable statements, stripping comment lines."""
    cleaned_lines = [
        line for line in sql_text.splitlines() if not line.strip().startswith("--")
    ]
    cleaned = "\n".join(cleaned_lines)
    return [stmt.strip() for stmt in cleaned.split(";") if stmt.strip()]


def initialize_database(seed_if_empty: bool = True) -> dict[str, int]:
    """Create database, tables, and optional sample seed data in TiDB Cloud."""
    cfg = load_tidb_config()
    db_name = cfg["database"]

    conn = get_connection(include_database=False)
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            cur.execute(f"USE `{db_name}`")

            for stmt in _split_sql_statements(SCHEMA_PATH.read_text(encoding="utf-8")):
                cur.execute(stmt)

            if seed_if_empty:
                cur.execute("SELECT COUNT(*) AS cnt FROM categories")
                row = cur.fetchone()
                if row and row["cnt"] == 0:
                    for stmt in _split_sql_statements(
                        SEED_PATH.read_text(encoding="utf-8")
                    ):
                        cur.execute(stmt)
        conn.commit()

        counts: dict[str, int] = {}
        with conn.cursor() as cur:
            for table in ("categories", "resources", "members", "reservations"):
                cur.execute(f"SELECT COUNT(*) AS cnt FROM {table}")
                counts[table] = int(cur.fetchone()["cnt"])
        return counts
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
