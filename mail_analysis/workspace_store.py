from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkspaceStore:
    """Persists local Gmail query caches and analysis history, but never OAuth tokens."""

    def __init__(self, path: Path):
        self.path = path.expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS saved_queries (
                    id TEXT PRIMARY KEY,
                    account_email TEXT NOT NULL,
                    query_text TEXT NOT NULL,
                    result_limit INTEGER NOT NULL,
                    prompt TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT 'Local (LM Studio)',
                    model_name TEXT NOT NULL DEFAULT '',
                    cached_emails TEXT,
                    cached_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(account_email, query_text, result_limit)
                );
                CREATE TABLE IF NOT EXISTS analysis_history (
                    id TEXT PRIMARY KEY,
                    query_id TEXT NOT NULL,
                    account_email TEXT NOT NULL,
                    query_text TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    output_dir TEXT NOT NULL,
                    output_root TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    result_content TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS retrieved_emails (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_id TEXT NOT NULL,
                    account_email TEXT NOT NULL,
                    gmail_message_id TEXT NOT NULL,
                    part1_json TEXT NOT NULL,
                    part2_paths_json TEXT NOT NULL,
                    retrieval_timestamp TEXT NOT NULL,
                    is_processed_flag INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(query_id, gmail_message_id)
                );
                CREATE INDEX IF NOT EXISTS retrieved_emails_query
                    ON retrieved_emails(query_id, retrieval_timestamp DESC);
                CREATE INDEX IF NOT EXISTS analysis_history_account_created
                    ON analysis_history(account_email, created_at DESC);
                CREATE INDEX IF NOT EXISTS analysis_history_query
                    ON analysis_history(query_id, created_at DESC);
                """
            )
            query_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(saved_queries)")
            }
            for name, declaration in (
                ("prompt", "TEXT NOT NULL DEFAULT ''"),
                ("provider", "TEXT NOT NULL DEFAULT 'Local (LM Studio)'"),
                ("model_name", "TEXT NOT NULL DEFAULT ''"),
            ):
                if name not in query_columns:
                    connection.execute(f"ALTER TABLE saved_queries ADD COLUMN {name} {declaration}")
            analysis_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(analysis_history)")
            }
            if "output_root" not in analysis_columns:
                connection.execute(
                    "ALTER TABLE analysis_history ADD COLUMN output_root TEXT NOT NULL DEFAULT ''"
                )
            with connection:
                cached_queries = connection.execute(
                    """
                    SELECT id, account_email, cached_emails, cached_at
                    FROM saved_queries WHERE cached_emails IS NOT NULL
                    """
                ).fetchall()
                for cached_query in cached_queries:
                    cached_emails = json.loads(cached_query["cached_emails"])
                    if not isinstance(cached_emails, list):
                        continue
                    for email in cached_emails:
                        if not isinstance(email, dict) or not email.get("id"):
                            continue
                        connection.execute(
                            """
                            INSERT OR IGNORE INTO retrieved_emails
                                (query_id, account_email, gmail_message_id, part1_json,
                                 part2_paths_json, retrieval_timestamp, is_processed_flag)
                            VALUES (?, ?, ?, ?, ?, ?, 0)
                            """,
                            (
                                cached_query["id"],
                                cached_query["account_email"],
                                str(email["id"]),
                                json.dumps(
                                    {
                                        key: value
                                        for key, value in email.items()
                                        if key != "attachment_paths"
                                    },
                                    ensure_ascii=False,
                                ),
                                json.dumps(email.get("attachment_paths", []), ensure_ascii=False),
                                cached_query["cached_at"] or _now(),
                            ),
                        )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def list_queries(self, account_email: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM saved_queries WHERE account_email = ? ORDER BY updated_at DESC",
                (account_email,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_query(self, query_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM saved_queries WHERE id = ?", (query_id,)
            ).fetchone()
        return dict(row) if row else None

    def find_query(self, account_email: str, query_text: str, result_limit: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT * FROM saved_queries
                WHERE account_email = ? AND query_text = ? AND result_limit = ?
                """,
                (account_email, query_text, result_limit),
            ).fetchone()
        return dict(row) if row else None

    def save_query(
        self,
        account_email: str,
        query_text: str,
        result_limit: int,
        prompt: str = "",
        provider: str = "Local (LM Studio)",
        model_name: str = "",
    ) -> str:
        existing = self.find_query(account_email, query_text, result_limit)
        now = _now()
        if existing:
            with self._connect() as connection:
                connection.execute(
                    """
                    UPDATE saved_queries
                    SET prompt = ?, provider = ?, model_name = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (prompt, provider, model_name, now, existing["id"]),
                )
            return str(existing["id"])
        query_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO saved_queries
                    (id, account_email, query_text, result_limit, prompt, provider, model_name,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (query_id, account_email, query_text, result_limit, prompt, provider, model_name, now, now),
            )
        return query_id

    def update_query(
        self,
        query_id: str,
        query_text: str,
        result_limit: int,
        prompt: str,
        provider: str,
        model_name: str,
    ) -> None:
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT account_email, query_text, result_limit FROM saved_queries WHERE id = ?",
                (query_id,),
            ).fetchone()
            if existing is None:
                raise ValueError("The selected saved query no longer exists.")
            duplicate = connection.execute(
                """
                SELECT id FROM saved_queries
                WHERE account_email = ? AND query_text = ? AND result_limit = ? AND id != ?
                """,
                (existing["account_email"], query_text, result_limit, query_id),
            ).fetchone()
            if duplicate:
                raise ValueError("A saved query with the same Gmail search and email limit already exists.")
            cache_changed = (
                existing["query_text"] != query_text or existing["result_limit"] != result_limit
            )
            cache_sql = ", cached_emails = NULL, cached_at = NULL" if cache_changed else ""
            with connection:
                connection.execute(
                    f"""
                    UPDATE saved_queries
                    SET query_text = ?, result_limit = ?, prompt = ?, provider = ?, model_name = ?,
                        updated_at = ?{cache_sql}
                    WHERE id = ?
                    """,
                    (query_text, result_limit, prompt, provider, model_name, _now(), query_id),
                )
                if cache_changed:
                    connection.execute(
                        "DELETE FROM retrieved_emails WHERE query_id = ?", (query_id,)
                    )

    def get_cached_emails(self, query_id: str) -> list[dict[str, Any]] | None:
        row = self.get_query(query_id)
        if row is None or row["cached_at"] is None:
            return None
        stored_emails = self.list_retrieved_emails(query_id)
        if stored_emails:
            return stored_emails
        emails = json.loads(row["cached_emails"])
        if not isinstance(emails, list):
            raise TypeError("The local Gmail cache is malformed. Refresh the query to replace it.")
        return emails

    def save_cached_emails(self, query_id: str, emails: list[dict[str, Any]]) -> None:
        retrieved_at = _now()
        with self._connect() as connection, connection:
            query = connection.execute(
                "SELECT account_email FROM saved_queries WHERE id = ?", (query_id,)
            ).fetchone()
            if query is None:
                raise ValueError(
                    "Cannot cache Gmail messages for a saved query that does not exist."
                )
            connection.execute("DELETE FROM retrieved_emails WHERE query_id = ?", (query_id,))
            connection.executemany(
                """
                    INSERT INTO retrieved_emails
                        (query_id, account_email, gmail_message_id, part1_json,
                         part2_paths_json, retrieval_timestamp, is_processed_flag)
                    VALUES (?, ?, ?, ?, ?, ?, 0)
                    """,
                [
                    (
                        query_id,
                        query["account_email"],
                        str(email.get("id", "")),
                        json.dumps(
                            {
                                key: value
                                for key, value in email.items()
                                if key != "attachment_paths"
                            },
                            ensure_ascii=False,
                        ),
                        json.dumps(email.get("attachment_paths", []), ensure_ascii=False),
                        retrieved_at,
                    )
                    for email in emails
                ],
            )
            connection.execute(
                """
                    UPDATE saved_queries
                    SET cached_emails = ?, cached_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                (json.dumps(emails, ensure_ascii=False), retrieved_at, retrieved_at, query_id),
            )

    def list_retrieved_emails(self, query_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT gmail_message_id, part1_json, part2_paths_json,
                       retrieval_timestamp, is_processed_flag
                FROM retrieved_emails WHERE query_id = ?
                ORDER BY retrieval_timestamp, id
                """,
                (query_id,),
            ).fetchall()
        result = []
        for row in rows:
            email = json.loads(row["part1_json"])
            email["id"] = row["gmail_message_id"]
            email["attachment_paths"] = json.loads(row["part2_paths_json"])
            email["retrieval_timestamp"] = row["retrieval_timestamp"]
            email["is_processed"] = bool(row["is_processed_flag"])
            result.append(email)
        return result

    def mark_email_processed(self, query_id: str, message_id: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE retrieved_emails SET is_processed_flag = 1
                WHERE query_id = ? AND gmail_message_id = ?
                """,
                (query_id, message_id),
            )

    def delete_query_cache(self, query_id: str) -> None:
        with self._connect() as connection, connection:
            connection.execute("DELETE FROM retrieved_emails WHERE query_id = ?", (query_id,))
            connection.execute("DELETE FROM saved_queries WHERE id = ?", (query_id,))

    def delete_query(self, query_id: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM saved_queries WHERE id = ?", (query_id,))

    def delete_emails(self, query_id: str) -> None:
        with self._connect() as connection, connection:
            connection.execute("DELETE FROM retrieved_emails WHERE query_id = ?", (query_id,))
            connection.execute(
                """
                    UPDATE saved_queries SET cached_emails = NULL, cached_at = NULL
                    WHERE id = ?
                    """,
                (query_id,),
            )

    def reset_database(self) -> None:
        with self._connect() as connection, connection:
            connection.execute("DELETE FROM retrieved_emails")
            connection.execute("DELETE FROM analysis_history")
            connection.execute("DELETE FROM saved_queries")

    def delete_all_for_query(self, query_id: str) -> list[dict[str, Any]]:
        analyses = self.list_analyses_for_query(query_id)
        with self._connect() as connection, connection:
            connection.execute("DELETE FROM retrieved_emails WHERE query_id = ?", (query_id,))
            connection.execute("DELETE FROM analysis_history WHERE query_id = ?", (query_id,))
            connection.execute("DELETE FROM saved_queries WHERE id = ?", (query_id,))
        return analyses

    def create_analysis(
        self,
        query_id: str,
        account_email: str,
        query_text: str,
        prompt: str,
        provider: str,
        model_name: str,
        output_dir: Path,
        output_root: Path,
    ) -> str:
        analysis_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO analysis_history
                    (id, query_id, account_email, query_text, prompt, provider, model_name,
                     output_dir, output_root, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'in_progress', ?)
                """,
                (
                    analysis_id,
                    query_id,
                    account_email,
                    query_text,
                    prompt,
                    provider,
                    model_name,
                    str(output_dir),
                    str(output_root),
                    _now(),
                ),
            )
        return analysis_id

    def finish_analysis(
        self,
        analysis_id: str,
        status: str,
        result_content: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if status not in {"complete", "error"}:
            raise ValueError(f"Unsupported analysis status: {status}")
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE analysis_history SET status = ?, result_content = ?, error_message = ?
                WHERE id = ?
                """,
                (status, result_content, error_message, analysis_id),
            )

    def list_analyses(self, account_email: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM analysis_history WHERE account_email = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (account_email, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM analysis_history WHERE id = ?", (analysis_id,)
            ).fetchone()
        return dict(row) if row else None

    def delete_analysis(self, analysis_id: str) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM analysis_history WHERE id = ?", (analysis_id,))

    def list_analyses_for_query(self, query_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM analysis_history WHERE query_id = ? ORDER BY created_at DESC",
                (query_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_analyses_for_query(self, query_id: str) -> list[dict[str, Any]]:
        rows = self.list_analyses_for_query(query_id)
        with self._connect() as connection:
            connection.execute("DELETE FROM analysis_history WHERE query_id = ?", (query_id,))
        return rows
