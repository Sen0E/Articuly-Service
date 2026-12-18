from datetime import datetime

import psycopg
from psycopg.rows import dict_row


def get_latest(
    conn: psycopg.Connection,
    email: str,
    purpose: str,
) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT created_at FROM email_verification_codes "
            "WHERE email = %s AND purpose = %s "
            "ORDER BY created_at DESC LIMIT 1",
            (email, purpose),
        ).fetchone()


def get_active_for_update(
    conn: psycopg.Connection,
    email: str,
    purpose: str,
    now: datetime,
) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT id, code_hash FROM email_verification_codes "
            "WHERE email = %s AND purpose = %s "
            "AND used_at IS NULL AND expires_at > %s "
            "ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
            (email, purpose, now),
        ).fetchone()


def invalidate_active(
    conn: psycopg.Connection,
    email: str,
    purpose: str,
    now: datetime,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE email_verification_codes SET used_at = %s "
            "WHERE email = %s AND purpose = %s AND used_at IS NULL",
            (now, email, purpose),
        )


def create(
    conn: psycopg.Connection,
    email: str,
    purpose: str,
    code_hash: str,
    expires_at: datetime,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO email_verification_codes "
            "(email, purpose, code_hash, expires_at) VALUES (%s, %s, %s, %s)",
            (email, purpose, code_hash, expires_at),
        )


def mark_used(conn: psycopg.Connection, code_id: int, now: datetime) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE email_verification_codes SET used_at = %s WHERE id = %s",
            (now, code_id),
        )
