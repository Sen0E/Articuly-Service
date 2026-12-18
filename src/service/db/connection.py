import logging
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from ..core import config

load_dotenv(Path(__file__).resolve().parents[3] / ".env")

logger = logging.getLogger(__name__)


def get_conninfo() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    return psycopg.conninfo.make_conninfo(
        host=os.environ.get("PGHOST", "8.137.71.244"),
        port=os.environ.get("PGPORT", "5432"),
        dbname=os.environ.get("PGDATABASE", "service_database"),
        user=os.environ.get("PGUSER", "service"),
        password=os.environ.get("PGPASSWORD") or None,
    )


def connect() -> psycopg.Connection:
    return psycopg.connect(get_conninfo(), connect_timeout=10)


def check_connection() -> None:
    with connect() as conn:
        conn.execute("SELECT 1")


def init_db() -> None:
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id BIGSERIAL PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS refresh_tokens (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_refresh_tokens_user_id "
            "ON refresh_tokens (user_id)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_verification_codes (
                id BIGSERIAL PRIMARY KEY,
                email TEXT NOT NULL,
                purpose TEXT NOT NULL DEFAULT 'register',
                code_hash TEXT NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL,
                used_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_email_verification_codes_email "
            "ON email_verification_codes (email, purpose, created_at DESC)"
        )

        vector_enabled = False
        installed = conn.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
        if installed is not None:
            vector_enabled = True
        else:
            try:
                with conn.transaction():
                    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
                vector_enabled = True
            except psycopg.Error:
                logger.warning(
                    "pgvector extension is unavailable; using DOUBLE PRECISION[] fallback"
                )

        embedding_type = (
            f"vector({config.LLM_EMBEDDING_DIMENSION})"
            if vector_enabled
            else "DOUBLE PRECISION[]"
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS sentences (
                id BIGSERIAL PRIMARY KEY,
                scene TEXT NOT NULL,
                level TEXT NOT NULL,
                sentence TEXT NOT NULL,
                translation TEXT NOT NULL,
                sentence_hash BYTEA NOT NULL,
                embedding {embedding_type} NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_sentences_hash "
            "ON sentences (sentence_hash)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sentences_scene_level "
            "ON sentences (scene, level) WHERE is_active = TRUE"
        )
        if vector_enabled:
            try:
                with conn.transaction():
                    row = conn.execute(
                        "SELECT udt_name FROM information_schema.columns "
                        "WHERE table_name = 'sentences' AND column_name = 'embedding'"
                    ).fetchone()
                    if row and row[0] == "vector":
                        conn.execute(
                            "CREATE INDEX IF NOT EXISTS idx_sentences_embedding "
                            "ON sentences USING hnsw (embedding vector_cosine_ops) "
                            "WITH (m = 16, ef_construction = 200)"
                        )
            except psycopg.Error:
                logger.warning("Failed to create HNSW index for sentences")
