import psycopg
from psycopg.rows import dict_row


def get_by_email(conn: psycopg.Connection, email: str) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT id, email, password_hash, created_at FROM users WHERE email = %s",
            (email,),
        ).fetchone()


def get_by_id(conn: psycopg.Connection, user_id: int) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT id, email, created_at FROM users WHERE id = %s",
            (user_id,),
        ).fetchone()


def create(conn: psycopg.Connection, email: str, password_hash: str) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "INSERT INTO users (email, password_hash) VALUES (%s, %s) "
            "RETURNING id, email, created_at",
            (email, password_hash),
        ).fetchone()
