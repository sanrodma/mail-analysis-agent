from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st
from googleapiclient.errors import HttpError

from .config import Settings
from .gmail import (
    GmailOAuthSession,
    create_gmail_draft,
    download_message_attachments,
    fetch_emails,
    gmail_account_email,
    list_gmail_drafts,
    trash_messages,
    update_gmail_draft,
)
from .llm import generate_email_draft, list_lm_studio_models
from .processing import run_analysis
from .security import validate_output_directory
from .workspace_store import WorkspaceStore

LOGGER = logging.getLogger("mail_analysis.ui")
PROVIDERS = ["Local (LM Studio)", "Groq", "OpenAI", "Anthropic"]


def _delete_analysis_files(analyses: list[dict[str, Any]]) -> None:
    for analysis in analyses:
        run_dir = Path(analysis["output_dir"])
        output_root = Path(analysis.get("output_root") or "")
        if (
            analysis.get("output_root")
            and run_dir.is_dir()
            and not run_dir.is_symlink()
            and run_dir.parent.resolve() == output_root.resolve()
        ):
            shutil.rmtree(run_dir)


def _friendly_gmail_error(exc: Exception) -> str:
    if isinstance(exc, HttpError):
        status = getattr(exc.resp, "status", None)
        if status == 401:
            return "Gmail authentication expired. Disconnect and authenticate Gmail again."
        if status == 403:
            return (
                "Google denied this Gmail action. Disconnect and authenticate again to grant "
                "the requested gmail.modify permission."
            )
    if isinstance(exc, (TypeError, ValueError, RuntimeError)):
        return str(exc)
    return "An unexpected error occurred. Check the application logs for details."


def _analysis_label(analysis: dict[str, Any]) -> str:
    created = analysis["created_at"].replace("T", " ")[:19]
    return f"{created} | {analysis['status']} | {analysis['prompt'][:55]}"


@st.cache_data(ttl=30, show_spinner=False)
def _cached_lm_models(endpoint: str, hosted: bool) -> list[str]:
    return list_lm_studio_models(endpoint, hosted=hosted)


def main() -> None:
    settings = Settings.from_environment()
    workspace = WorkspaceStore(settings.workspace_db)
    st.set_page_config(page_title="Mail Analysis Agent", page_icon="📬", layout="wide")
    st.title("Mail Analysis Agent")
    st.caption(
        "Search and analyze Gmail locally with LM Studio or use cloud models with PII sanitization."
    )

    defaults = {
        "oauth_session": None,
        "gmail_account_email": None,
        "destination": str(settings.output_dir),
        "provider_choice": PROVIDERS[0],
        "gmail_query_input": "newer_than:30d",
        "max_emails_input": 50,
        "analysis_prompt_input": "",
        "saved_query_selection": "",
        "draft_body": "",
        "gmail_drafts": [],
        "existing_draft_selection": "",
        "draft_confirmation_version": 0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    main_errors: list[str] = []
    account_email = st.session_state.gmail_account_email

    with st.sidebar:
        st.header("Gmail")
        gmail: GmailOAuthSession | None = st.session_state.oauth_session
        if gmail and gmail.credentials:
            if account_email:
                st.success(f"Connected as {account_email}")
            else:
                st.success("Gmail credentials available for this session.")
            if st.button("Disconnect Gmail"):
                st.session_state.oauth_session = None
                st.session_state.gmail_account_email = None
                st.rerun()
        else:
            if not settings.gmail_client_id or not settings.gmail_client_secret:
                st.info("Configure GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET in your user .env or Space secrets.")
                st.link_button(
                    "Open Gmail API setup",
                    "https://console.cloud.google.com/apis/library/gmail.googleapis.com",
                )
            if st.button(
                "Authenticate Gmail",
                disabled=not (settings.gmail_client_id and settings.gmail_client_secret),
            ):
                try:
                    oauth = GmailOAuthSession(
                        settings.gmail_client_id or "", settings.gmail_client_secret or ""
                    )
                    st.session_state.oauth_session = oauth
                    st.session_state.authorization_url = oauth.start()
                except Exception as exc:
                    LOGGER.exception("Could not start Gmail authentication")
                    main_errors.append(f"Could not start Gmail sign-in: {exc}")
            if st.session_state.get("authorization_url"):
                st.link_button(
                    "Continue to Google sign-in", st.session_state.authorization_url
                )
                st.caption("After approving access, return here and check the connection status.")
            if gmail and gmail.error:
                main_errors.append(gmail.error)
            if gmail and st.button("Check Gmail connection"):
                if gmail.credentials:
                    st.success("Gmail credentials are available.")
                elif gmail.error:
                    main_errors.append(gmail.error)
                else:
                    st.warning("Authorization is still waiting for the Google callback.")

        st.divider()
        st.header("Model")
        provider = st.selectbox("Provider", PROVIDERS, key="provider_choice")
        env_keys = {
            "Groq": settings.groq_api_key,
            "OpenAI": settings.openai_api_key,
            "Anthropic": settings.anthropic_api_key,
        }
        api_key = env_keys.get(provider)
        if provider in env_keys:
            supplied_key = st.text_input(
                f"{provider} API key",
                value="",
                type="password",
                key=f"api_key_{provider}",
                help="Optional session-only override. Otherwise uses the matching environment variable.",
            )
            api_key = supplied_key.strip() or api_key

        model_defaults = {
            "Groq": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "OpenAI": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "Anthropic": os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5"),
        }
        endpoint = settings.lm_studio_base_url
        local_models_error: str | None = None
        if provider == "Local (LM Studio)":
            endpoint = st.text_input(
                "OpenAI-compatible endpoint",
                value=endpoint or "",
                key="lm_endpoint",
                placeholder="http://127.0.0.1:1234/v1",
            )
            if settings.hosted and endpoint.startswith(("http://127.0.0.1", "http://localhost")):
                main_errors.append(
                    "A loopback endpoint cannot reach LM Studio running on your own computer from a hosted Space."
                )
            models: list[str] = []
            try:
                models = _cached_lm_models(endpoint, settings.hosted)
            except (TypeError, ValueError, RuntimeError) as exc:
                local_models_error = str(exc)
            if models:
                current = st.session_state.get("model_choice")
                if current not in models:
                    preferred = settings.lm_studio_model
                    st.session_state["model_choice"] = preferred if preferred in models else models[0]
                model_name = st.selectbox("LM Studio model", models, key="model_choice")
            else:
                model_name = st.text_input(
                    "Model name (manual fallback)",
                    value=settings.lm_studio_model,
                    key="local_model_manual",
                )
        else:
            model_key = f"model_{provider.lower()}"
            model_name = st.text_input(
                "Model name",
                value=model_defaults[provider],
                key=model_key,
            )

        st.divider()
        st.header("Output")
        destination = st.text_input("Destination folder", key="destination")
        if st.button("Browse for folder", disabled=settings.hosted):
            try:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                selected = filedialog.askdirectory()
                root.destroy()
                if selected:
                    st.session_state.destination = selected
                    st.rerun()
            except Exception:
                LOGGER.exception("Folder picker could not be opened")
                main_errors.append("The folder picker is unavailable. Enter a valid folder path instead.")
        if settings.hosted:
            st.caption("Hosted Space files are temporary; download reports before the Space restarts.")

    gmail = st.session_state.oauth_session
    service = None
    account_email = st.session_state.gmail_account_email
    if gmail and gmail.credentials:
        try:
            service = gmail.gmail_service()
            if not account_email:
                account_email = gmail_account_email(service)
                st.session_state.gmail_account_email = account_email
        except Exception as exc:
            LOGGER.exception("Could not identify the authenticated Gmail account")
            main_errors.append(_friendly_gmail_error(exc))

    if main_errors:
        for error in main_errors:
            st.error(error)

    if local_models_error and provider == "Local (LM Studio)":
        st.warning(
            "Model discovery is unavailable, so the manual model-name field is shown. "
            + local_models_error
        )

    operation_notice = st.session_state.pop("operation_notice", None)
    if operation_notice:
        st.success(operation_notice)

    query_records = workspace.list_queries(account_email) if account_email else []
    records_by_id = {record["id"]: record for record in query_records}
    if st.session_state.saved_query_selection not in records_by_id:
        st.session_state.saved_query_selection = ""

    def load_selected_query() -> None:
        query_id = st.session_state.saved_query_selection
        record = workspace.get_query(query_id) if query_id else None
        if record:
            st.session_state.gmail_query_input = record["query_text"]
            st.session_state.max_emails_input = record["result_limit"]
            st.session_state.analysis_prompt_input = record["prompt"]
            st.session_state.provider_choice = record["provider"]
            if record["provider"] == "Local (LM Studio)":
                st.session_state.model_choice = record["model_name"]
            elif record["provider"] in {"Groq", "OpenAI", "Anthropic"}:
                st.session_state[f"model_{record['provider'].lower()}"] = record["model_name"]

    def save_selected_query() -> None:
        query_text = st.session_state.gmail_query_input.strip()
        if not account_email or not query_text:
            st.session_state.operation_error = "Enter a Gmail search query and authenticate Gmail first."
            return
        provider_choice = st.session_state.provider_choice
        if provider_choice == "Local (LM Studio)":
            selected_model = st.session_state.get("model_choice") or st.session_state.get(
                "local_model_manual", ""
            )
        else:
            selected_model = st.session_state.get(f"model_{provider_choice.lower()}", "")
        current_id = st.session_state.saved_query_selection or None
        try:
            if current_id:
                workspace.update_query(
                    current_id,
                    query_text,
                    int(st.session_state.max_emails_input),
                    st.session_state.analysis_prompt_input.strip(),
                    provider_choice,
                    str(selected_model).strip(),
                )
                saved_id = current_id
            else:
                saved_id = workspace.save_query(
                    account_email,
                    query_text,
                    int(st.session_state.max_emails_input),
                    st.session_state.analysis_prompt_input.strip(),
                    provider_choice,
                    str(selected_model).strip(),
                )
            st.session_state.saved_query_selection = saved_id
            st.session_state.operation_notice = "Saved query and task settings locally."
        except Exception as exc:
            LOGGER.exception("Could not save the Gmail query")
            st.session_state.operation_error = str(exc)

    st.subheader("Gmail search and analysis")
    if account_email:
        with st.expander("Saved queries and results", expanded=bool(query_records)):
            st.selectbox(
                "Load a saved query",
                options=[""] + [record["id"] for record in query_records],
                format_func=lambda query_id: (
                    "New query"
                    if not query_id
                    else f"{records_by_id[query_id]['query_text'][:65]} "
                    f"(up to {records_by_id[query_id]['result_limit']} emails)"
                ),
                key="saved_query_selection",
                on_change=load_selected_query,
            )
            if not query_records:
                st.caption("Saved queries are scoped to this Gmail account and stored locally.")

    left, right = st.columns([3, 1])
    with left:
        st.text_input("Gmail search query", key="gmail_query_input")
        st.text_area(
            "Analysis request",
            key="analysis_prompt_input",
            placeholder="Summarize flight bookings and list dates, destinations, and amounts in Excel.",
            height=120,
        )
    with right:
        st.number_input(
            "Maximum emails",
            min_value=1,
            max_value=500,
            step=10,
            key="max_emails_input",
        )
        st.caption("Large requests are split into sequential context-sized batches.")
        st.caption(f"Selected model: {model_name}")

    gmail_query = st.session_state.gmail_query_input.strip()
    prompt = st.session_state.analysis_prompt_input
    max_emails = int(st.session_state.max_emails_input)
    selected_query_id = st.session_state.saved_query_selection or None

    action_col1, action_col2 = st.columns(2)
    with action_col1:
        st.button(
            "Save / update this query",
            disabled=not account_email or not gmail_query,
            on_click=save_selected_query,
        )

    operation_error = st.session_state.pop("operation_error", None)
    if operation_error:
        st.error(operation_error)

    cached_record = (
        workspace.find_query(account_email, gmail_query, max_emails)
        if account_email and gmail_query
        else None
    )
    cached_emails = (
        workspace.get_cached_emails(cached_record["id"]) if cached_record else None
    )
    if cached_record and cached_emails is not None:
        st.info(
            f"{len(cached_emails)} Gmail messages are saved locally for this search "
            f"(last refreshed {cached_record['cached_at']}). Analysis will reuse them. "
            "Use the refresh button to fetch current Gmail data."
        )
    elif gmail_query:
        st.caption("No saved Gmail results match this query and email limit yet.")

    with action_col2:
        refresh_clicked = st.button(
            "Refresh from Gmail now",
            disabled=not (service and account_email and gmail_query),
            help="Calls Gmail even when matching messages are already cached.",
        )
    analyze_clicked = st.button(
        "Analyze matching emails",
        type="primary",
        disabled=not (service and account_email and gmail_query and prompt.strip()),
    )

    if refresh_clicked and service and account_email:
        try:
            valid_destination = validate_output_directory(destination)
            progress_bar = st.progress(0.0, text="Refreshing messages from Gmail...")
            status_text = st.empty()
            query_id = workspace.save_query(
                account_email,
                gmail_query,
                max_emails,
                prompt.strip(),
                provider,
                model_name.strip(),
            )

            def refresh_progress(index: int, total: int, stage: str) -> None:
                progress_bar.progress(min(index / max(total, 1), 1.0), text=f"{stage} {index}/{total}")
                status_text.info(f"{stage} {index}/{total}")

            emails = fetch_emails(service, gmail_query, max_emails, progress=refresh_progress)
            workspace.save_cached_emails(query_id, emails)
            st.session_state.operation_notice = (
                f"Fetched and saved {len(emails)} messages from Gmail. "
                f"Output folder: {valid_destination}"
            )
            st.rerun()
        except Exception as exc:
            LOGGER.exception("Could not refresh Gmail search results")
            st.error(_friendly_gmail_error(exc))

    if analyze_clicked and service and account_email:
        try:
            valid_destination = validate_output_directory(destination)
            progress_bar = st.progress(0.0, text="Starting analysis...")
            status_text = st.empty()

            def update_progress(index: int, total: int, stage: str) -> None:
                fraction = min(index / max(total, 1), 1.0)
                progress_bar.progress(fraction, text=f"{stage} {index} of {total}...")
                status_text.info(f"{stage} {index}/{total}")

            report_path, email_count = run_analysis(
                service=service,
                query=gmail_query,
                prompt=prompt,
                destination=str(valid_destination),
                limit=max_emails,
                provider=provider,
                model_name=model_name.strip(),
                api_key=api_key,
                endpoint=endpoint,
                hosted=settings.hosted,
                knowledge_db=settings.knowledge_db,
                workspace=workspace,
                account_email=account_email,
                progress=update_progress,
            )
            st.session_state.last_report = str(report_path)
            st.success(f"Analyzed {email_count} messages. Report saved to {report_path}")
            response_files = sorted(report_path.parent.glob("llm-response-*"))
            response_files.extend(
                path for path in [report_path.parent / "llm-response.csv"] if path.is_file()
            )
            if response_files:
                st.caption(f"Readable model response files are saved in {report_path.parent}.")
                for response_file in response_files:
                    st.download_button(
                        f"Download {response_file.name}",
                        data=response_file.read_bytes(),
                        file_name=response_file.name,
                        key=f"response_download_{response_file.name}",
                    )
            st.download_button(
                "Download report",
                data=report_path.read_bytes(),
                file_name=report_path.name,
                key=f"report_download_{report_path.name}",
            )
            progress_bar.progress(1.0, text="Complete")
            status_text.success("Analysis complete.")
        except Exception as exc:
            LOGGER.exception("Mail analysis failed")
            st.error(_friendly_gmail_error(exc))

    query_record = (
        workspace.find_query(account_email, gmail_query, max_emails)
        if account_email and gmail_query
        else None
    )
    current_emails = (
        workspace.get_cached_emails(query_record["id"]) if query_record else None
    )
    if current_emails is not None:
        attachment_messages = [
            message for message in current_emails if message.get("attachments")
        ]
        if attachment_messages:
            with st.expander("Download attachments and optionally move messages to Trash"):
                st.warning(
                    "Gmail does not support removing attachments from an existing message. "
                    "This downloads the attachments, then moves the selected complete messages to Trash."
                )
                selection_key = f"attachment_selection_{query_record['id']}"
                available_ids = [message["id"] for message in attachment_messages]
                if selection_key not in st.session_state:
                    st.session_state[selection_key] = []
                select_col, clear_col = st.columns(2)
                if select_col.button("Select all messages with attachments"):
                    st.session_state[selection_key] = available_ids
                    st.rerun()
                if clear_col.button("Clear selection"):
                    st.session_state[selection_key] = []
                    st.rerun()

                def attachment_label(message_id: str) -> str:
                    message = next(item for item in attachment_messages if item["id"] == message_id)
                    return (
                        f"{message.get('date', '')} | {message.get('subject', '(no subject)')} | "
                        f"{message.get('from', '')} | {len(message.get('attachments', []))} attachment(s)"
                    )

                selected_ids = st.multiselect(
                    "Select messages one by one",
                    options=available_ids,
                    format_func=attachment_label,
                    key=selection_key,
                )
                selected_messages = [
                    message for message in attachment_messages if message["id"] in selected_ids
                ]
                st.caption(f"{len(selected_messages)} message(s) selected.")
                confirm_trash = st.checkbox(
                    "I confirm: download selected attachments and move these messages to Gmail Trash",
                    key=f"confirm_trash_{query_record['id']}",
                )
                if st.button(
                    "Download attachments, then move selected messages to Trash",
                    disabled=not (service and selected_messages and confirm_trash),
                ):
                    try:
                        attachment_root = validate_output_directory(destination) / "attachments"
                        attachment_dir = _create_attachment_directory(attachment_root)
                        downloaded = download_message_attachments(
                            service, selected_messages, attachment_dir
                        )
                        if not downloaded:
                            raise RuntimeError("No attachments were downloaded; no messages were moved.")
                        trash_messages(service, selected_ids)
                        st.success(
                            f"Downloaded {len(downloaded)} attachment(s) to {attachment_dir} "
                            f"and moved {len(selected_ids)} message(s) to Trash."
                        )
                    except Exception as exc:
                        LOGGER.exception("Attachment download or Gmail trash operation failed")
                        st.error(
                            "Attachment operation failed. Attachments already downloaded were kept. "
                            "If the error occurred while moving messages to Trash, some selected "
                            f"messages may already have been moved. {_friendly_gmail_error(exc)}"
                        )

    if service:
        with st.expander("Create an email draft"):
            st.caption("Drafts are saved to Gmail and are never sent by this application.")
            if provider != "Local (LM Studio)":
                st.caption(
                    "Draft instructions are sent to the selected cloud provider without email-content redaction."
                )
            if st.button("Load existing Gmail drafts"):
                try:
                    st.session_state.gmail_drafts = list_gmail_drafts(service)
                    st.session_state.existing_draft_selection = ""
                    st.rerun()
                except Exception as exc:
                    LOGGER.exception("Could not load Gmail drafts")
                    st.error(_friendly_gmail_error(exc))

            draft_records = st.session_state.gmail_drafts
            drafts_by_id = {draft["id"]: draft for draft in draft_records}
            if st.session_state.existing_draft_selection not in drafts_by_id:
                st.session_state.existing_draft_selection = ""

            def load_existing_draft() -> None:
                selected_id = st.session_state.existing_draft_selection
                draft = drafts_by_id.get(selected_id)
                st.session_state.draft_confirmation_version += 1
                if draft:
                    st.session_state.draft_to = draft["to"]
                    st.session_state.draft_subject = draft["subject"]
                    st.session_state.draft_body = draft["body"]
                    st.session_state.draft_has_attachments = bool(draft["attachments"])
                else:
                    st.session_state.draft_to = ""
                    st.session_state.draft_subject = ""
                    st.session_state.draft_body = ""
                    st.session_state.draft_has_attachments = False

            st.selectbox(
                "Existing draft to edit (or choose New draft)",
                options=[""] + list(drafts_by_id),
                format_func=lambda draft_id: (
                    "New draft"
                    if not draft_id
                    else f"{drafts_by_id[draft_id]['subject']} — {drafts_by_id[draft_id]['to']}"
                ),
                key="existing_draft_selection",
                on_change=load_existing_draft,
            )
            existing_draft_id = st.session_state.existing_draft_selection or None
            draft_to = st.text_input("To", key="draft_to")
            draft_subject = st.text_input("Subject", key="draft_subject")
            draft_instructions = st.text_area(
                "Instructions for the draft body",
                key="draft_instructions",
                placeholder="Write a polite follow-up asking for an updated delivery estimate.",
            )
            if st.button("Generate draft body with selected model"):
                try:
                    generated = generate_email_draft(
                        instructions=draft_instructions,
                        provider=provider,
                        model_name=model_name.strip(),
                        api_key=api_key,
                        endpoint=endpoint,
                        hosted=settings.hosted,
                    )
                    st.session_state.draft_body = generated
                    st.session_state.draft_confirmation_version += 1
                    st.rerun()
                except Exception as exc:
                    LOGGER.exception("Could not generate email draft")
                    st.error(_friendly_gmail_error(exc))
            draft_body = st.text_area(
                "Draft body (review and edit before saving)",
                key="draft_body",
                height=180,
            )
            confirmation_key = (
                f"confirm_save_draft_{existing_draft_id or 'new'}_"
                f"{st.session_state.draft_confirmation_version}"
            )
            confirm_draft = st.checkbox(
                "I confirm: save this message as a Gmail draft",
                key=confirmation_key,
            )
            draft_has_attachments = bool(
                existing_draft_id and st.session_state.get("draft_has_attachments")
            )
            if draft_has_attachments:
                st.warning(
                    "This draft has attachments. Editing would replace its MIME content, "
                    "so updating is disabled to avoid losing those attachments."
                )
            if st.button(
                "Update existing Gmail draft" if existing_draft_id else "Save new draft in Gmail",
                disabled=not (
                    confirm_draft
                    and draft_to.strip()
                    and draft_subject.strip()
                    and draft_body.strip()
                    and not draft_has_attachments
                ),
            ):
                try:
                    if existing_draft_id:
                        update_gmail_draft(
                            service, existing_draft_id, draft_to, draft_subject, draft_body
                        )
                        st.session_state.operation_notice = (
                            f"Gmail draft {existing_draft_id} updated. It was not sent."
                        )
                    else:
                        draft_id = create_gmail_draft(
                            service, draft_to, draft_subject, draft_body
                        )
                        st.session_state.operation_notice = (
                            f"Draft saved in Gmail (draft ID {draft_id}). It was not sent."
                        )
                    st.session_state.draft_confirmation_version += 1
                    st.rerun()
                except Exception as exc:
                    LOGGER.exception("Could not save Gmail draft")
                    st.session_state.operation_error = _friendly_gmail_error(exc)
                    st.session_state.draft_confirmation_version += 1
                    st.rerun()

    if account_email:
        with st.expander("Manage saved queries and analysis results"):
            selected_record = workspace.get_query(selected_query_id) if selected_query_id else None
            if selected_record:
                st.write(f"Saved Gmail query: `{selected_record['query_text']}`")
                cache_status = (
                    f"Cached {selected_record['cached_at']}"
                    if selected_record.get("cached_at")
                    else "No Gmail results cached yet"
                )
                st.caption(cache_status)
                delete_col1, delete_col2, delete_col3 = st.columns(3)
                if delete_col1.button("Delete cached query; keep results"):
                    workspace.delete_query_cache(selected_query_id)
                    st.session_state.operation_notice = (
                        "The saved query and cached Gmail messages were deleted. Analysis results were kept."
                    )
                    st.rerun()
                if delete_col2.button("Delete results/files; keep query"):
                    try:
                        analyses = workspace.list_analyses_for_query(selected_query_id)
                        _delete_analysis_files(analyses)
                        workspace.delete_analyses_for_query(selected_query_id)
                        st.session_state.operation_notice = (
                            f"Deleted {len(analyses)} saved result(s) and their generated files. "
                            "The query and cached Gmail messages were kept."
                        )
                        st.rerun()
                    except Exception as exc:
                        LOGGER.exception("Could not delete saved analysis results")
                        st.error(f"Could not delete saved results: {exc}")
                if delete_col3.button("Delete query, cache, and results/files"):
                    try:
                        selected_analyses = workspace.list_analyses_for_query(selected_query_id)
                        _delete_analysis_files(selected_analyses)
                        workspace.delete_analyses_for_query(selected_query_id)
                        workspace.delete_query_cache(selected_query_id)
                        st.session_state.operation_notice = (
                            "Deleted the saved query, cached Gmail messages, saved results, and generated files."
                        )
                        st.rerun()
                    except Exception as exc:
                        LOGGER.exception("Could not delete the saved query and results")
                        st.error(f"Could not delete the selected query data: {exc}")

            analyses = workspace.list_analyses(account_email)
            if analyses:
                analysis_by_id = {item["id"]: item for item in analyses}
                selected_analysis_id = st.selectbox(
                    "Saved analysis history",
                    options=[item["id"] for item in analyses],
                    format_func=lambda analysis_id: _analysis_label(analysis_by_id[analysis_id]),
                    key="analysis_history_selection",
                )
                analysis = analysis_by_id[selected_analysis_id]
                st.caption(f"Gmail search: {analysis['query_text']}")
                if analysis["error_message"]:
                    st.error(analysis["error_message"])
                response_dir = Path(analysis["output_dir"])
                files = sorted(response_dir.glob("llm-response-*")) if response_dir.is_dir() else []
                if response_dir.is_dir() and (response_dir / "llm-response.csv").is_file():
                    files.append(response_dir / "llm-response.csv")
                if files:
                    file_names = {path.name: path for path in files}
                    chosen_name = st.selectbox(
                        "Inspect or download a model response",
                        options=list(file_names),
                        key=f"history_file_{selected_analysis_id}",
                    )
                    chosen_file = file_names[chosen_name]
                    response_text = chosen_file.read_text(encoding="utf-8-sig")
                    st.download_button(
                        "Download selected response",
                        data=chosen_file.read_bytes(),
                        file_name=chosen_file.name,
                        key=f"history_download_{selected_analysis_id}_{chosen_name}",
                    )
                    edited = st.text_area(
                        "Edit a copy of this response",
                        value=response_text,
                        height=200,
                        key=f"history_edit_{selected_analysis_id}_{chosen_name}",
                    )
                    if st.button(
                        "Save edited copy beside original",
                        key=f"history_save_edit_{selected_analysis_id}_{chosen_name}",
                    ):
                        edited_path = chosen_file.with_name(
                            f"{chosen_file.stem}-edited-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                            f"{chosen_file.suffix}"
                        )
                        edited_path.write_text(edited, encoding="utf-8")
                        st.success(f"Edited copy saved to {edited_path}")
                else:
                    st.info(f"Response and report files are in {response_dir}.")
                if st.button("Delete this saved result and its files"):
                    try:
                        _delete_analysis_files([analysis])
                        workspace.delete_analysis(selected_analysis_id)
                        st.session_state.operation_notice = "Deleted the selected analysis result and files."
                        st.rerun()
                    except Exception as exc:
                        LOGGER.exception("Could not delete saved analysis")
                        st.error(f"Could not delete this result: {exc}")


def _create_attachment_directory(root: Path) -> Path:
    root = root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    destination = root / timestamp
    suffix = 1
    while destination.exists():
        destination = root / f"{timestamp}_{suffix:02d}"
        suffix += 1
    destination.mkdir()
    return destination
