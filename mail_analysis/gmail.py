from __future__ import annotations

import base64
import hashlib
import logging
import re
import threading
import time
from email.header import decode_header, make_header
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import SCOPES

LOGGER = logging.getLogger(__name__)


class GmailOAuthSession:
    """Runs the loopback OAuth callback without persisting credentials."""

    def __init__(self, client_id: str, client_secret: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.authorization_url: str | None = None
        self.credentials: Any = None
        self.error: str | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def complete(self) -> bool:
        return self.credentials is not None or self.error is not None

    def start(self) -> str:
        if self._thread and self._thread.is_alive():
            if self.authorization_url is None:
                raise RuntimeError("OAuth authorization is still initializing.")
            return self.authorization_url
        server_instance = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        port = server_instance.server_address[1]
        redirect_uri = f"http://127.0.0.1:{port}/"
        flow = Flow.from_client_config(
            {
                "installed": {
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [redirect_uri],
                }
            },
            scopes=SCOPES,
            autogenerate_code_verifier=True,
        )
        flow.redirect_uri = redirect_uri
        authorization_url, state = flow.authorization_url(
            access_type="offline",
            prompt="consent",
        )
        self.authorization_url = authorization_url

        session = self

        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                query = parse_qs(urlparse(self.path).query)
                if query.get("state", [None])[0] != state:
                    session.error = "OAuth state validation failed. Start authentication again."
                    self.send_error(400, "OAuth state validation failed")
                    threading.Thread(target=server_instance.shutdown, daemon=True).start()
                    return
                code = query.get("code", [None])[0]
                if not code:
                    session.error = "Google did not return an authorization code."
                    self.send_error(400, "Authorization was not completed")
                    threading.Thread(target=server_instance.shutdown, daemon=True).start()
                    return
                try:
                    flow.fetch_token(code=code)
                    with session._lock:
                        session.credentials = flow.credentials
                except Exception:
                    LOGGER.exception("Gmail OAuth token exchange failed")
                    session.error = (
                        "Google sign-in failed while exchanging the authorization code. "
                        "See the application log for details."
                    )
                    self.send_error(500, "Google OAuth token exchange failed")
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(
                        b"<html><body><h2>Gmail connected</h2>"
                        b"<p>You can return to the Mail Analysis Agent tab.</p></body></html>"
                    )
                finally:
                    threading.Thread(target=server_instance.shutdown, daemon=True).start()

            def log_message(self, format: str, *args: object) -> None:
                return

        server_instance.RequestHandlerClass = CallbackHandler

        def serve() -> None:
            try:
                server_instance.serve_forever()
            except OSError:
                LOGGER.exception("Gmail OAuth callback server failed")
                session.error = "Could not start the local OAuth callback. Check local firewall settings."
            finally:
                server_instance.server_close()

        self._thread = threading.Thread(target=serve, daemon=True)
        self._thread.start()
        return authorization_url

    def gmail_service(self) -> Any:
        with self._lock:
            credentials = self.credentials
        if credentials is None:
            raise RuntimeError("Authenticate Gmail before requesting messages.")
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        return build("gmail", "v1", credentials=credentials, cache_discovery=False)


def gmail_account_email(service: Any) -> str:
    profile = _retry_api_call(service.users().getProfile(userId="me"))
    address = profile.get("emailAddress")
    if not isinstance(address, str) or not address:
        raise RuntimeError("Google did not return the authenticated Gmail address.")
    return address


def _decode_header(value: str) -> str:
    try:
        return str(make_header(decode_header(value)))
    except (LookupError, UnicodeDecodeError, TypeError):
        return value


def _extract_body(payload: dict[str, Any]) -> str:
    chunks: list[str] = []
    if payload.get("mimeType", "").startswith("text/") and payload.get("body", {}).get("data"):
        raw = base64.urlsafe_b64decode(payload["body"]["data"] + "===")
        text = raw.decode("utf-8", errors="replace")
        if payload.get("mimeType") == "text/plain":
            chunks.append(text)
        else:
            from html import unescape
            from html.parser import HTMLParser

            class TextExtractor(HTMLParser):
                def __init__(self) -> None:
                    super().__init__()
                    self.parts: list[str] = []

                def handle_data(self, data: str) -> None:
                    self.parts.append(data)

            parser = TextExtractor()
            parser.feed(text)
            chunks.append(unescape(" ".join(parser.parts)))
    for part in payload.get("parts", []):
        chunks.append(_extract_body(part))
    return "\n".join(chunk for chunk in chunks if chunk).strip()


def _retry_api_call(call: Any, attempts: int = 5) -> Any:
    for attempt in range(attempts):
        try:
            return call.execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", 0)
            if status not in {429, 500, 502, 503, 504} or attempt == attempts - 1:
                raise
            delay = min(2**attempt, 16)
            LOGGER.warning("Gmail API rate limit/transient error; retrying in %s seconds", delay)
            time.sleep(delay)
    raise RuntimeError("Gmail request exhausted its retry attempts.")


def _attachment_metadata(payload: dict[str, Any]) -> list[dict[str, Any]]:
    attachments: list[dict[str, Any]] = []
    filename = payload.get("filename")
    body = payload.get("body", {})
    if filename and isinstance(body, dict) and (body.get("attachmentId") or body.get("data")):
        attachments.append(
            {
                "attachment_id": body.get("attachmentId"),
                "filename": str(filename),
                "mime_type": payload.get("mimeType", "application/octet-stream"),
                "size": body.get("size", 0),
            }
        )
    for part in payload.get("parts", []):
        attachments.extend(_attachment_metadata(part))
    return attachments


def fetch_emails(
    service: Any,
    query: str,
    limit: int,
    progress: Any = None,
    attachment_directory: Path | None = None,
) -> list[dict[str, Any]]:
    response = _retry_api_call(service.users().messages().list(userId="me", q=query, maxResults=limit))
    messages = response.get("messages", [])
    emails: list[dict[str, Any]] = []
    for index, message in enumerate(messages, 1):
        full = _retry_api_call(
            service.users().messages().get(userId="me", id=message["id"], format="full")
        )
        headers = {
            header["name"].lower(): _decode_header(header.get("value", ""))
            for header in full.get("payload", {}).get("headers", [])
        }
        email = {
            "id": full["id"],
            "to": headers.get("to", ""),
            "subject": headers.get("subject", "(no subject)"),
            "from": headers.get("from", ""),
            "date": headers.get("date", ""),
            "body": _extract_body(full.get("payload", {}))[:50000],
            "attachments": _attachment_metadata(full.get("payload", {})),
        }
        if attachment_directory:
            email["attachment_paths"] = [
                str(path) for path in _save_message_attachments(service, full, attachment_directory)
            ]
        else:
            email["attachment_paths"] = []
        emails.append(email)
        if progress:
            progress(index, len(messages), "Retrieving")
    return emails


def list_gmail_drafts(service: Any, limit: int = 50) -> list[dict[str, Any]]:
    response = _retry_api_call(
        service.users().drafts().list(userId="me", maxResults=limit)
    )
    drafts: list[dict[str, Any]] = []
    for item in response.get("drafts", []):
        draft = _retry_api_call(
            service.users().drafts().get(userId="me", id=item["id"], format="full")
        )
        message = draft.get("message", {})
        payload = message.get("payload", {})
        headers = {
            header["name"].lower(): _decode_header(header.get("value", ""))
            for header in payload.get("headers", [])
        }
        drafts.append(
            {
                "id": draft["id"],
                "to": headers.get("to", ""),
                "subject": headers.get("subject", "(no subject)"),
                "body": _extract_body(payload),
                "attachments": _attachment_metadata(payload),
            }
        )
    return drafts


def _safe_filename(filename: str) -> str:
    cleaned = Path(filename.replace("\\", "/")).name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", cleaned).strip(" .")
    return cleaned or "attachment"


def download_message_attachments(
    service: Any,
    messages: list[dict[str, Any]],
    destination: Path,
) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for message in messages:
        message_id = message.get("id")
        if not isinstance(message_id, str):
            raise TypeError("A selected cached message has no Gmail message ID.")
        details = _retry_api_call(
            service.users().messages().get(userId="me", id=message_id, format="full")
        )
        saved.extend(_save_message_attachments(service, details, destination))
    return saved


def _save_message_attachments(
    service: Any,
    message: dict[str, Any],
    destination: Path,
    filename: str | None = None,
) -> list[Path]:
    destination.mkdir(parents=True, exist_ok=True)
    message_id = message.get("id")
    if not isinstance(message_id, str):
        raise TypeError("A Gmail message has no ID.")
    saved: list[Path] = []
    items = _attachment_metadata(message.get("payload", {}))
    if filename is not None:
        items = [item for item in items if item["filename"] == filename]
        if not items:
            raise ValueError(f"No attachment named {filename!r} exists on this Gmail message.")
    for item in items:
        attachment_id = item.get("attachment_id")
        if attachment_id:
            attachment = _retry_api_call(
                service.users()
                .messages()
                .attachments()
                .get(userId="me", messageId=message_id, id=attachment_id)
            )
            encoded = attachment.get("data", "")
        else:
            encoded = _find_attachment_data(message.get("payload", {}), item["filename"])
        if not encoded:
            raise RuntimeError(f"Could not retrieve attachment {item['filename']!r}.")
        content = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        digest = hashlib.sha256(
            message_id.encode("utf-8") + str(attachment_id or item["filename"]).encode("utf-8") + content
        ).hexdigest()
        suffix = Path(_safe_filename(item["filename"])).suffix
        path = destination / f"attachment_{digest}{suffix}"
        if not path.exists():
            path.write_bytes(content)
        saved.append(path)
    return saved


def download_attachment(
    service: Any, message_id: str, filename: str, destination: Path
) -> Path:
    if not message_id.strip() or not filename.strip():
        raise ValueError("A Gmail message ID and attachment filename are required.")
    message = _retry_api_call(
        service.users().messages().get(userId="me", id=message_id, format="full")
    )
    saved = _save_message_attachments(service, message, destination, filename)
    if len(saved) != 1:
        raise RuntimeError("The attachment download did not produce exactly one file.")
    return saved[0]


def download_attachment_by_index(
    service: Any,
    message_id: str,
    attachment_index: int,
    destination: Path,
) -> Path:
    if attachment_index < 1:
        raise ValueError("Attachment indexes start at 1.")
    message = _retry_api_call(
        service.users().messages().get(userId="me", id=message_id, format="full")
    )
    attachments = _attachment_metadata(message.get("payload", {}))
    if attachment_index > len(attachments):
        raise ValueError(
            f"Message has {len(attachments)} attachment(s); index {attachment_index} is invalid."
        )
    saved = _save_message_attachments(
        service,
        message,
        destination,
        filename=attachments[attachment_index - 1]["filename"],
    )
    if len(saved) != 1:
        raise RuntimeError("The attachment download did not produce exactly one file.")
    return saved[0]


def _find_attachment_data(payload: dict[str, Any], filename: str) -> str | None:
    if payload.get("filename") == filename:
        return payload.get("body", {}).get("data")
    for part in payload.get("parts", []):
        found = _find_attachment_data(part, filename)
        if found:
            return found
    return None


def trash_messages(service: Any, message_ids: list[str]) -> None:
    for message_id in message_ids:
        _retry_api_call(
            service.users().messages().trash(userId="me", id=message_id)
        )


def archive_message(service: Any, message_id: str) -> None:
    if not message_id.strip():
        raise ValueError("A Gmail message ID is required.")
    _retry_api_call(
        service.users()
        .messages()
        .modify(
            userId="me",
            id=message_id,
            body={"removeLabelIds": ["INBOX"]},
        )
    )


def create_gmail_draft(service: Any, to: str, subject: str, body: str) -> str:
    if not to.strip() or not subject.strip() or not body.strip():
        raise ValueError("Enter a recipient, subject, and message body before saving the draft.")
    message = EmailMessage()
    message["To"] = to.strip()
    message["Subject"] = subject.strip()
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    response = _retry_api_call(
        service.users().drafts().create(
            userId="me",
            body={"message": {"raw": raw}},
        )
    )
    draft_id = response.get("id")
    if not isinstance(draft_id, str):
        raise TypeError("Gmail did not return an ID for the saved draft.")
    return draft_id


def update_gmail_draft(service: Any, draft_id: str, to: str, subject: str, body: str) -> None:
    if not draft_id:
        raise ValueError("Select an existing Gmail draft to update.")
    if not to.strip() or not subject.strip() or not body.strip():
        raise ValueError("Enter a recipient, subject, and message body before updating the draft.")
    message = EmailMessage()
    message["To"] = to.strip()
    message["Subject"] = subject.strip()
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    _retry_api_call(
        service.users().drafts().update(
            userId="me",
            id=draft_id,
            body={"message": {"raw": raw}},
        )
    )
