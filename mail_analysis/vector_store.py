from __future__ import annotations

import hashlib
import math
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DIMENSIONS = 256


def _embedding(text: str) -> list[float]:
    vector = [0.0] * DIMENSIONS
    for token in re.findall(r"\w+", text.lower()):
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest, "big") % DIMENSIONS
        vector[index] += 1.0
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


class LocalKnowledgeStore:
    """Small SQLite-backed hashed-vector index for reusing prior summaries locally."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS summaries ("
                "id INTEGER PRIMARY KEY, query TEXT NOT NULL, summary TEXT NOT NULL, "
                "embedding BLOB NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                connection.execute("PRAGMA journal_mode=WAL")
                yield connection
        finally:
            connection.close()

    def find_similar(self, query: str, threshold: float = 0.99999) -> str | None:
        target = _embedding(query)
        best_score = threshold
        best_summary = None
        with self._connect() as connection:
            rows = connection.execute("SELECT summary, embedding FROM summaries").fetchall()
        for summary, packed in rows:
            candidate = [float(value) for value in packed.decode("ascii").split(",")]
            score = sum(left * right for left, right in zip(target, candidate))
            if score > best_score:
                best_score, best_summary = score, summary
        return best_summary

    def add(self, query: str, summary: str) -> None:
        packed = ",".join(format(value, ".8f") for value in _embedding(query)).encode("ascii")
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO summaries (query, summary, embedding) VALUES (?, ?, ?)",
                (query, summary, packed),
            )
