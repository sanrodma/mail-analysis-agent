from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .gmail import (
    archive_message,
    create_gmail_draft,
    download_attachment_by_index,
    fetch_emails,
    trash_messages,
)
from .security import sanitize_for_cloud


class GmailMCPTools:
    """Create a session-bound MCP server for Gmail actions."""

    def __init__(
        self,
        service: Any,
        output_root: Path,
        allow_gmail_changes: bool,
        redact_for_cloud: bool,
    ):
        self._service = service
        self._output_root = output_root
        self._allow_gmail_changes = allow_gmail_changes
        self._redact_for_cloud = redact_for_cloud
        self.server = FastMCP("Mail Analysis Agent Gmail")
        self._register_tools()

    def _require_write_approval(self) -> None:
        if not self._allow_gmail_changes:
            raise PermissionError(
                "Gmail changes are disabled. The user must explicitly authorize changes in the UI."
            )

    def _attachment_directory(self) -> Path:
        directory = self._output_root / datetime.now().strftime("%Y-%m-%d")
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _register_tools(self) -> None:
        def gmail_search(query: str, max_results: int = 10) -> str:
            """Search Gmail and return message IDs, headers, and body text."""
            if not query.strip():
                raise ValueError("A Gmail search query is required.")
            if not 1 <= max_results <= 10:
                raise ValueError("max_results must be between 1 and 10.")
            messages = fetch_emails(self._service, query, max_results)
            for message in messages:
                message["attachments"] = [
                    {
                        "attachment_index": index,
                        "mime_type": item.get("mime_type", "application/octet-stream"),
                        "size": item.get("size", 0),
                    }
                    for index, item in enumerate(message.get("attachments", []), 1)
                ]
                message.pop("attachment_paths", None)
                message["body"] = str(message.get("body", ""))[:2000]
                if self._redact_for_cloud:
                    message["body"] = sanitize_for_cloud(str(message.get("body", "")))
                    message["from"] = sanitize_for_cloud(str(message.get("from", "")))
                    message["to"] = sanitize_for_cloud(str(message.get("to", "")))
                    message["subject"] = sanitize_for_cloud(str(message.get("subject", "")))
            return json.dumps(messages, ensure_ascii=False)

        def gmail_draft(to: str, subject: str, body: str) -> str:
            """Create a Gmail draft; this tool never sends email."""
            self._require_write_approval()
            draft_id = create_gmail_draft(self._service, to, subject, body)
            return json.dumps({"draft_id": draft_id, "status": "saved_not_sent"})

        def gmail_archive(message_id: str) -> str:
            """Archive a Gmail message by removing its INBOX label."""
            self._require_write_approval()
            archive_message(self._service, message_id)
            return json.dumps({"message_id": message_id, "status": "archived"})

        def gmail_trash(message_id: str) -> str:
            """Move a Gmail message to Trash; it is not permanently deleted."""
            self._require_write_approval()
            trash_messages(self._service, [message_id])
            return json.dumps({"message_id": message_id, "status": "moved_to_trash"})

        def download_attachment(message_id: str, attachment_index: int) -> str:
            """Download an attachment by its 1-based index from gmail_search results."""
            path = download_attachment_by_index(
                self._service, message_id, attachment_index, self._attachment_directory()
            )
            return json.dumps({"path": str(path), "filename": path.name})

        registrations: list[tuple[str, Callable[..., str]]] = [
            ("gmail_search", gmail_search),
            ("gmail_draft", gmail_draft),
            ("gmail_archive", gmail_archive),
            ("gmail_trash", gmail_trash),
            ("download_attachment", download_attachment),
        ]
        for name, function in registrations:
            self.server.tool(name=name)(function)
