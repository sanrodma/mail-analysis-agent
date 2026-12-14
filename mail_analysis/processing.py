from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .gmail import fetch_emails
from .llm import analyze_emails
from .output import create_run_directory, detect_format, save_report
from .security import validate_output_directory
from .vector_store import LocalKnowledgeStore
from .workspace_store import WorkspaceStore

LOGGER = logging.getLogger(__name__)


def run_analysis(
    service: Any,
    query: str,
    prompt: str,
    destination: str,
    limit: int,
    provider: str,
    model_name: str,
    api_key: str | None,
    endpoint: str | None,
    hosted: bool,
    knowledge_db: Path | None = None,
    workspace: WorkspaceStore | None = None,
    account_email: str | None = None,
    force_refresh: bool = False,
    progress: Any = None,
    format_preference: str = "TXT",
) -> tuple[Path, int, int, int, float]:
    started_at = time.monotonic()
    if not prompt.strip():
        raise ValueError("Enter an analysis request before starting.")
    selected_format = detect_format(format_preference)
    if selected_format == "txt" and detect_format(prompt) != "txt":
        selected_format = detect_format(prompt)
    root = validate_output_directory(destination)
    normalized_query = query.strip()
    query_id = None
    emails = None
    if workspace and account_email:
        query_id = workspace.save_query(
            account_email,
            normalized_query,
            limit,
            prompt.strip(),
            provider,
            model_name,
        )
        if force_refresh:
            emails = fetch_emails(
                service,
                normalized_query,
                limit,
                progress=progress,
                attachment_directory=root / datetime.now().strftime("%Y-%m-%d"),
            )
            workspace.save_cached_emails(query_id, emails)
        else:
            emails = workspace.get_cached_emails(query_id)
            if emails is None:
                raise ValueError("Retrieve Gmail messages with Get Emails before running the analysis.")
    if emails is None:
        emails = fetch_emails(service, normalized_query, limit, progress=progress)
        if workspace and query_id:
            workspace.save_cached_emails(query_id, emails)
    else:
        LOGGER.info("Reusing %s cached Gmail messages for saved query", len(emails))
        if progress:
            progress(1, 1, "Using saved Gmail data")
    if not emails:
        raise ValueError("No matching emails were found. Adjust the Gmail search query.")
    LOGGER.info("Retrieved %s emails for analysis", len(emails))
    digest = hashlib.sha256()
    digest.update(prompt.strip().encode("utf-8"))
    digest.update(format_preference.casefold().encode("utf-8"))
    for email in emails:
        digest.update(email["date"].encode("utf-8"))
        digest.update(email["from"].encode("utf-8"))
        digest.update(email["subject"].encode("utf-8"))
        digest.update(email["body"].encode("utf-8"))
    knowledge_key = f"{prompt.strip()} {digest.hexdigest()}"
    store = LocalKnowledgeStore(knowledge_db) if knowledge_db else None
    run_dir = create_run_directory(root)
    analysis_id = (
        workspace.create_analysis(
            query_id=query_id,
            account_email=account_email,
            query_text=normalized_query,
            prompt=prompt.strip(),
            provider=provider,
            model_name=model_name,
            output_dir=run_dir,
            output_root=root,
        )
        if workspace and query_id and account_email
        else None
    )
    success_count, error_count = 0, len(emails)
    try:
        outcome = analyze_emails(
            emails=emails,
            prompt=prompt.strip(),
            provider=provider,
            model_name=model_name,
            api_key=api_key,
            endpoint=endpoint,
            hosted=hosted,
            progress=progress,
            response_dir=run_dir,
            format_preference=format_preference,
        )
        result = outcome.content
        success_count = outcome.success_count
        error_count = outcome.error_count
        report_path = save_report(
            result,
            prompt,
            root,
            file_format=selected_format,
            run_dir=run_dir,
        )
        combined_results = run_dir / "analysis_results.txt"
        if not combined_results.exists():
            combined_results.write_text(result, encoding="utf-8")
    except Exception as exc:
        if workspace and analysis_id:
            workspace.finish_analysis(analysis_id, "error", error_message=str(exc))
        raise
    if workspace and analysis_id:
        workspace.finish_analysis(analysis_id, "complete", result_content=result)
        for email in emails:
            workspace.mark_email_processed(query_id, str(email.get("id", "")))
    if progress:
        progress(1, 1, "Saving report")
    if store:
        try:
            store.add(knowledge_key, result)
        except OSError:
            LOGGER.exception("The report was saved, but the local knowledge index could not be updated")
    return report_path, len(emails), success_count, error_count, time.monotonic() - started_at
