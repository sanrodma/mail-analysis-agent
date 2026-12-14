from __future__ import annotations

from copy import deepcopy
from typing import Any

import gradio as gr

SESSION_TTL_SECONDS = 15 * 60

_DEMO_EMAILS: tuple[dict[str, str], ...] = (
    {
        "id": "demo-001",
        "date": "2025-03-10",
        "from": "billing@example.test",
        "subject": "Invoice for sample order 1042",
        "body": "This synthetic invoice example has a total of $42.00 and a due date of March 31.",
    },
    {
        "id": "demo-002",
        "date": "2025-03-08",
        "from": "travel@example.test",
        "subject": "Sample itinerary confirmation",
        "body": "This synthetic itinerary example is for a fictional trip on April 12.",
    },
    {
        "id": "demo-003",
        "date": "2025-03-05",
        "from": "support@example.test",
        "subject": "Your sample support request",
        "body": "This synthetic support example shows a request marked as resolved.",
    },
)


def _new_session() -> dict[str, Any]:
    return {
        "emails": [],
        "query": "",
        "message_status": {},
        "drafts": [],
        "actions": [],
    }


def _clear_session(value: Any) -> None:
    if isinstance(value, dict):
        for item in value.values():
            if isinstance(item, (dict, list)):
                item.clear()
        value.clear()


def _ensure_session(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or not isinstance(value.get("emails"), list):
        return _new_session()
    return value


def _table_rows(emails: list[dict[str, Any]]) -> list[list[str]]:
    return [
        [
            str(email.get("date", "")),
            str(email.get("from", "")),
            str(email.get("subject", "")),
            str(email.get("status", "Inbox")),
        ]
        for email in emails
    ]


def _render_action_log(actions: list[str]) -> str:
    return "\n".join(actions) if actions else "No simulated actions yet."


def get_demo_emails(query: str, max_emails: int, state: Any) -> tuple[Any, str, list[list[str]]]:
    session = deepcopy(_ensure_session(state))
    terms = [term.casefold() for term in query.split() if term]
    available = [
        email
        for email in _DEMO_EMAILS
        if session["message_status"].get(email["id"]) != "In Trash"
        and all(
            term in " ".join(email.values()).casefold()
            for term in terms
        )
    ]
    session["query"] = query
    session["emails"] = [
        {
            **email,
            "status": session["message_status"].get(email["id"], "Inbox"),
        }
        for email in available[:max(1, min(int(max_emails), 50))]
    ]
    return (
        session,
        f"Loaded {len(session['emails'])} synthetic message(s). No Gmail account was accessed.",
        _table_rows(session["emails"]),
    )


def analyze_demo_emails(task: str, format_preference: str, state: Any) -> str:
    session = _ensure_session(state)
    if not session["emails"]:
        return "Use **Get demo emails** first. This demo does not connect to Gmail or call an LLM."
    if not task.strip():
        return "Enter a task description."
    sections = [
        (
            f"DEMO ONLY — {format_preference.strip() or 'TXT'} output\n"
            f"Task: {task.strip()}\n\n"
            "No model was called; the following examples are synthetic.\n"
        )
    ]
    for index, email in enumerate(session["emails"], 1):
        sections.append(
            f"{index}. {email['subject']}\n"
            f"Date: {email['date']}\n"
            f"From: {email['from']}\n"
            f"Summary: {email['body']}"
        )
    return "\n\n".join(sections)


def run_demo_agent(
    system_prompt: str,
    temperature: float,
    action: str,
    message_id: str,
    draft_text: str,
    user_prompt: str,
    state: Any,
) -> tuple[Any, str, str]:
    session = deepcopy(_ensure_session(state))
    if not system_prompt.strip():
        return session, _render_action_log(session["actions"]), "Enter a system prompt."
    if not user_prompt.strip():
        return session, _render_action_log(session["actions"]), "Enter a demo instruction."
    email = next(
        (item for item in session["emails"] if item["id"] == message_id),
        None,
    )
    if action == "Search sample inbox":
        result = f"Found {len(session['emails'])} synthetic message(s) in this session."
    elif action == "Create sample draft":
        if not draft_text.strip():
            return session, _render_action_log(session["actions"]), "Enter draft text first."
        session["drafts"].append(draft_text.strip())
        result = "Created a simulated draft in this session only. Nothing was sent or saved."
    elif action in {"Simulate archive", "Simulate move to Trash"}:
        if email is None:
            return session, _render_action_log(session["actions"]), "Select a loaded demo message first."
        status = "Archived" if action == "Simulate archive" else "In Trash"
        session["message_status"][message_id] = status
        session["emails"] = [
            {**item, "status": status if item["id"] == message_id else item["status"]}
            for item in session["emails"]
        ]
        result = f"Simulated {status.lower()} for {message_id}. No Gmail action occurred."
    elif action == "Simulate attachment download":
        if email is None:
            return session, _render_action_log(session["actions"]), "Select a loaded demo message first."
        result = "This sample message has no downloadable file. No file was written."
    else:
        result = "Unsupported demo action."
    result += (
        f"\n\nDemo only: no LLM was called. System prompt and temperature "
        f"({float(temperature):.1f}) were not sent to a model."
    )
    session["actions"].append(f"{action}: {result}")
    return session, _render_action_log(session["actions"]), result


def clear_demo_session(state: Any) -> tuple[Any, str, list[list[str]], str, str, str]:
    _clear_session(state)
    return (
        _new_session(),
        "This session's demo data and action history have been cleared.",
        [],
        "",
        "No simulated actions yet.",
        "",
    )


def clear_demo_session_if_confirmed(
    confirmed: bool,
    state: Any,
    retrieval_status: str,
    report: str,
    action_log: str,
    agent_status: str,
    query: str,
    task: str,
    format_preference: str,
    system_prompt: str,
    user_prompt: str,
    draft_text: str,
) -> tuple[Any, str, list[list[str]], str, str, str, str, str, str, str, str, str, str]:
    if not confirmed:
        return (
            state,
            retrieval_status,
            _table_rows(_ensure_session(state)["emails"]),
            report,
            action_log,
            agent_status,
            "Session not cleared.",
            query,
            task,
            format_preference,
            system_prompt,
            user_prompt,
            draft_text,
        )
    return (
        *clear_demo_session(state),
        "Session state cleared.",
        "",
        "",
        "",
        "",
        "",
        "",
    )


def build_demo() -> gr.Blocks:
    with gr.Blocks(
        title="Mail Analysis Agent — Privacy Demo",
        analytics_enabled=False,
    ) as demo:
        state = gr.State(
            value=_new_session,
            time_to_live=SESSION_TTL_SECONDS,
            delete_callback=_clear_session,
        )

        gr.Markdown(
            """
            # Mail Analysis Agent — privacy-first hosted demo

            **Demo mode only:** this Space has no Gmail connection, OAuth flow, token field,
            API keys, or real model calls. It uses synthetic sample messages and simulates
            email actions. Never paste passwords, OAuth tokens, API keys, or private email
            content here.

            Your search/task text is sent to this Space over HTTPS to render the demo.
            Demo state is held in an isolated, in-memory Gradio session; it is not written
            to a database or output file. Closing or refreshing this tab deletes the
            session state. A 15-minute expiry is a cleanup fallback. Use **Clear my
            session now** for immediate manual deletion.
            """
        )
        with gr.Row():
            gr.Dropdown(
                ["Demo (synthetic data; no LLM call)"],
                value="Demo (synthetic data; no LLM call)",
                label="Model",
                interactive=False,
            )
            gr.Markdown("Session lifetime: cleared on tab close/refresh; 15-minute expiry.")

        with gr.Tabs():
            with gr.Tab("Screen A — Retrieval & Analysis"):
                query = gr.Textbox(
                    label="Demo search terms (not Gmail search syntax)",
                    placeholder="invoice",
                )
                max_emails = gr.Slider(
                    minimum=1, maximum=50, value=10, step=1, label="Maximum examples"
                )
                get_emails = gr.Button("Get demo emails", variant="primary")
                retrieval_status = gr.Markdown()
                email_table = gr.Dataframe(
                    headers=["Date", "From", "Subject", "Status"],
                    datatype=["str", "str", "str", "str"],
                    interactive=False,
                    label="Synthetic sample inbox",
                )
                task = gr.Textbox(
                    label="Task description",
                    placeholder="Summarize invoices and identify due dates.",
                )
                format_preference = gr.Textbox(
                    label="Format preference",
                    value="TXT",
                    placeholder="TXT, XLSX, DOCX, or PPTX (display-only in this demo)",
                )
                analyze = gr.Button("Run demo analysis")
                report = gr.Textbox(label="Demo report", lines=12, interactive=False)
                get_emails.click(
                    get_demo_emails,
                    inputs=[query, max_emails, state],
                    outputs=[state, retrieval_status, email_table],
                    api_name=False,
                    queue=False,
                )
                analyze.click(
                    analyze_demo_emails,
                    inputs=[task, format_preference, state],
                    outputs=report,
                    api_name=False,
                    queue=False,
                )

            with gr.Tab("Screen B — Agentic Workspace"):
                system_prompt = gr.Textbox(
                    label="System prompt",
                    value="Act only on the synthetic messages shown in this demo.",
                )
                temperature = gr.Slider(
                    minimum=0, maximum=1, value=0.2, step=0.1, label="Temperature (display only)"
                )
                user_prompt = gr.Textbox(
                    label="User prompt / demo instruction",
                    placeholder="Search the sample inbox or simulate archiving a message.",
                )
                action = gr.Dropdown(
                    [
                        "Search sample inbox",
                        "Create sample draft",
                        "Simulate archive",
                        "Simulate move to Trash",
                        "Simulate attachment download",
                    ],
                    value="Search sample inbox",
                    label="Simulated MCP action",
                )
                message_id = gr.Dropdown(
                    [email["id"] for email in _DEMO_EMAILS],
                    value=_DEMO_EMAILS[0]["id"],
                    label="Synthetic message",
                )
                draft_text = gr.Textbox(
                    label="Simulated draft text",
                    placeholder="This text stays in session memory only.",
                )
                execute = gr.Button("Execute demo action")
                agent_status = gr.Markdown()
                action_log = gr.Textbox(
                    label="Session action log",
                    value="No simulated actions yet.",
                    lines=8,
                    interactive=False,
                )
                execute.click(
                    run_demo_agent,
                    inputs=[
                        system_prompt,
                        temperature,
                        action,
                        message_id,
                        draft_text,
                        user_prompt,
                        state,
                    ],
                    outputs=[state, action_log, agent_status],
                    api_name=False,
                    queue=False,
                )

        gr.Markdown(
            """
            ## Delete this session's data

            Check the confirmation box, then select **Clear my session now**. This clears
            the current in-memory session state and the visible results. To clear it
            automatically, close or refresh this browser tab; if the tab is left open,
            the 15-minute state expiry is the fallback. HF infrastructure may retain
            operational logs under its own policies; this app does not intentionally log
            your inputs.
            """
        )
        confirm_clear = gr.Checkbox(
            label="I understand: clear this demo session and its visible results",
            value=False,
        )
        clear_button = gr.Button("Clear my session now", variant="stop")
        clear_status = gr.Markdown()
        clear_button.click(
            clear_demo_session_if_confirmed,
            inputs=[
                confirm_clear,
                state,
                retrieval_status,
                report,
                action_log,
                agent_status,
                query,
                task,
                format_preference,
                system_prompt,
                user_prompt,
                draft_text,
            ],
            outputs=[
                state,
                retrieval_status,
                email_table,
                report,
                action_log,
                agent_status,
                clear_status,
                query,
                task,
                format_preference,
                system_prompt,
                user_prompt,
                draft_text,
            ],
            api_name=False,
            queue=False,
        ).then(
            lambda: False,
            outputs=confirm_clear,
            api_name=False,
            queue=False,
        )

    return demo
