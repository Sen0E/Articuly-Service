import math

import psycopg
from psycopg.rows import dict_row


def _embedding_column_type(conn: psycopg.Connection) -> str | None:
    row = conn.execute(
        "SELECT udt_name FROM information_schema.columns "
        "WHERE table_name = 'sentences' AND column_name = 'embedding'"
    ).fetchone()
    return row[0] if row else None


def _vector_literal(embedding: list[float]) -> str:
    return "[" + ",".join(f"{value:.9g}" for value in embedding) + "]"


def _cosine_distance(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 1.0
    dot = math.fsum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(math.fsum(x * x for x in a))
    norm_b = math.sqrt(math.fsum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 1.0
    return 1.0 - dot / (norm_a * norm_b)


def get_recent(
    conn: psycopg.Connection,
    scene: str,
    level: str,
    limit: int = 30,
) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT id, sentence, translation FROM sentences "
            "WHERE scene = %s AND level = %s AND is_active = TRUE "
            "ORDER BY created_at DESC LIMIT %s",
            (scene, level, limit),
        ).fetchall()


def get_existing_hashes(
    conn: psycopg.Connection,
    hashes: list[bytes],
) -> set[bytes]:
    if not hashes:
        return set()
    rows = conn.execute(
        "SELECT sentence_hash FROM sentences "
        "WHERE is_active = TRUE AND sentence_hash = ANY(%s)",
        (hashes,),
    ).fetchall()
    return {row[0] for row in rows}


def get_by_hash(
    conn: psycopg.Connection,
    sentence_hash: bytes,
) -> dict | None:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(
            "SELECT id, sentence, translation FROM sentences "
            "WHERE sentence_hash = %s AND is_active = TRUE LIMIT 1",
            (sentence_hash,),
        ).fetchone()


def find_nearest(
    conn: psycopg.Connection,
    scene: str,
    level: str,
    embedding: list[float],
    limit: int = 5,
) -> list[dict]:
    if _embedding_column_type(conn) == "vector":
        literal = _vector_literal(embedding)
        with conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "SELECT id, sentence, translation, "
                "embedding <=> %s::vector AS distance "
                "FROM sentences "
                "WHERE scene = %s AND level = %s AND is_active = TRUE "
                "ORDER BY embedding <=> %s::vector LIMIT %s",
                (literal, scene, level, literal, limit),
            ).fetchall()

    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            "SELECT id, sentence, translation, embedding FROM sentences "
            "WHERE scene = %s AND level = %s AND is_active = TRUE",
            (scene, level),
        ).fetchall()
    results = []
    for row in rows:
        row_dict = dict(row)
        row_dict["distance"] = _cosine_distance(embedding, row_dict["embedding"])
        results.append(row_dict)
    results.sort(key=lambda row: row["distance"])
    return results[:limit]


def insert(
    conn: psycopg.Connection,
    scene: str,
    level: str,
    sentence: str,
    translation: str,
    sentence_hash: bytes,
    embedding: list[float],
) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        if _embedding_column_type(conn) == "vector":
            literal = _vector_literal(embedding)
            return cur.execute(
                "INSERT INTO sentences "
                "(scene, level, sentence, translation, sentence_hash, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s::vector) "
                "RETURNING id, sentence, translation",
                (scene, level, sentence, translation, sentence_hash, literal),
            ).fetchone()
        return cur.execute(
            "INSERT INTO sentences "
            "(scene, level, sentence, translation, sentence_hash, embedding) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "RETURNING id, sentence, translation",
            (scene, level, sentence, translation, sentence_hash, embedding),
        ).fetchone()


def get_random_existing(
    conn: psycopg.Connection,
    scene: str,
    level: str,
    exclude_hashes: list[bytes],
    limit: int,
) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        if exclude_hashes:
            return cur.execute(
                "SELECT sentence, translation FROM sentences "
                "WHERE scene = %s AND level = %s AND is_active = TRUE "
                "AND NOT (sentence_hash = ANY(%s)) "
                "ORDER BY random() LIMIT %s",
                (scene, level, exclude_hashes, limit),
            ).fetchall()
        return cur.execute(
            "SELECT sentence, translation FROM sentences "
            "WHERE scene = %s AND level = %s AND is_active = TRUE "
            "ORDER BY random() LIMIT %s",
            (scene, level, limit),
        ).fetchall()


def retrieve(
    conn: psycopg.Connection,
    topic: str | None,
    difficulty: str | None,
    embedding: list[float] | None,
    limit: int,
) -> list[dict]:
    conditions = ["is_active = TRUE"]
    params: list = []
    if topic:
        conditions.append("scene = %s")
        params.append(topic)
    if difficulty:
        conditions.append("level = %s")
        params.append(difficulty)
    where = " AND ".join(conditions)

    if embedding is None:
        with conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "SELECT id, scene AS topic, level AS difficulty, sentence, translation "
                f"FROM sentences WHERE {where} ORDER BY random() LIMIT %s",
                (*params, limit),
            ).fetchall()

    if _embedding_column_type(conn) == "vector":
        literal = _vector_literal(embedding)
        with conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "SELECT id, scene AS topic, level AS difficulty, sentence, translation, "
                "embedding <=> %s::vector AS distance "
                f"FROM sentences WHERE {where} "
                "ORDER BY embedding <=> %s::vector LIMIT %s",
                (literal, *params, literal, limit),
            ).fetchall()

    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(
            "SELECT id, scene AS topic, level AS difficulty, sentence, translation, embedding "
            f"FROM sentences WHERE {where}",
            tuple(params),
        ).fetchall()
    results = []
    for row in rows:
        row_dict = dict(row)
        row_dict["distance"] = _cosine_distance(embedding, row_dict.pop("embedding"))
        results.append(row_dict)
    results.sort(key=lambda row: row["distance"])
    return results[:limit]
