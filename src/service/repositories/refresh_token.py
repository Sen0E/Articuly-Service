from datetime import datetime

import psycopg
from psycopg.rows import dict_row


def create(
    conn: psycopg.Connection,
    user_id: int,
    token_hash: str,
    expires_at: datetime,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO refresh_tokens (user_id, token_hash, expires_at) "
            "VALUES (%s, %s, %s)",
            (user_id, token_hash, expires_at),
        )


def get_active_for_update(
    conn: psycopg.Connection,
    token_hash: str,
    now: datetime,
) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT id, user_id FROM refresh_tokens "
            "WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > %s "
            "FOR UPDATE",
            (token_hash, now),
        ).fetchone()


def revoke(conn: psycopg.Connection, token_id: int, now: datetime) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE refresh_tokens SET revoked_at = %s WHERE id = %s",
            (now, token_id),
        )
