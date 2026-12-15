Mail Analysis Agent
===================

A local-first Streamlit application for searching and analyzing Gmail. The
Hugging Face Space is a separate static demonstration that uses synthetic
messages only and does not connect to Gmail. The local app keeps OAuth tokens
in memory only; do not enter credentials or private email content in the
public hosted demo.

Quick start (Windows 11)
------------------------

1. Install Python 3.10+ from https://www.python.org/downloads/windows/.
2. Run install_and_run.bat. It installs uv if needed, creates the virtual
   environment, installs the project dependencies, and starts the app at
   http://localhost:8501.
3. Optional for the local app: create %USERPROFILE%\.my_mail_bot\.env (not in this project).
   Set GMAIL_CLIENT_ID and GMAIL_CLIENT_SECRET from a Google OAuth Desktop
   application. Enable the Gmail API for its Google Cloud project.
   For cloud models, set GROQ_API_KEY, OPENAI_API_KEY, or ANTHROPIC_API_KEY.
4. Open the app, authenticate Gmail, choose a model, enter a Gmail search
   query and analysis request, then select an output folder.

Example user .env:
  GMAIL_CLIENT_ID=your-desktop-oauth-client-id
  GMAIL_CLIENT_SECRET=your-desktop-oauth-client-secret
  GROQ_API_KEY=your-groq-api-key
  OPENAI_API_KEY=your-openai-api-key
  ANTHROPIC_API_KEY=your-anthropic-api-key
  ANTHROPIC_MODEL=claude-sonnet-4-5
  LM_STUDIO_BASE_URL=http://127.0.0.1:1234/v1
  LM_STUDIO_MODEL=local-model

The local app loads this user-profile .env file and does not load a project-root
.env. Keys can also be supplied in the local UI for the current session only.
Never commit secrets or put them in a public repository.

Gmail OAuth
-----------

Configure a Google OAuth Desktop application and enable the Gmail API. The
app requests the Google OAuth scope
https://www.googleapis.com/auth/gmail.modify. This allows reading messages,
creating Gmail drafts, downloading attachments, and moving messages to Trash.
It is a write-capable scope; the app never sends drafts or permanently deletes
messages. Gmail changes require an explicit confirmation in the UI.
The app does not request `gmail.send` or `gmail.drafts`: sending is not
implemented, and `gmail.drafts` is not a valid Gmail OAuth scope. Reauthorize
after a scope change by disconnecting and signing in again.
Google classifies this as a restricted scope; apps distributed publicly may
need OAuth verification. The local app keeps Gmail content in its workspace
database on the user's device.

The app can generate a draft body with the selected model, save a new Gmail
draft, or load and update an existing draft. Drafts that contain attachments
cannot currently be updated in the app, to prevent accidentally removing them.

After updating the app, disconnect Gmail and authenticate again to grant the
new scope. The app requests only the scopes it needs for this version rather
than combining older grants into the token response. Authentication opens a
localhost callback on a temporary loopback port and uses PKCE.

Google does not allow an attachment to be removed from an existing message
in-place. Attachment cleanup downloads the selected messages' attachments to
the chosen output folder, then moves the selected complete messages to Trash.
The messages can be restored from Trash during Google's retention period.

Model options
-------------

The local Streamlit app's Local (LM Studio) provider uses an OpenAI-compatible endpoint, defaulting to
http://127.0.0.1:1234/v1 on local Windows. Start LM Studio's local server
before analysis. The app reads available model IDs from the LM Studio
`/v1/models` endpoint and presents a model selector. Its cloud options use Groq,
OpenAI, or Anthropic; before dispatch, subjects,
sender addresses, known names from headers, phone numbers, payment-card-like
numbers, and street addresses are redacted. Review sanitized-email handling
and your provider's privacy terms before use.

Analysis and exports
--------------------

Enter a Gmail search expression (default: newer_than:30d), a task description,
an output format, and a destination folder on **Screen A**. **Get Emails**
reuses matching local data or fetches and saves it when no cache exists.
**Refresh from Gmail** explicitly replaces the cached messages. Messages are
stored in the `retrieved_emails` table; message text/headers and attachment
metadata are JSON, while downloaded attachment bytes are stored in dated
`attachment_<hash>.<ext>` files and only their paths are stored in SQLite.
Legacy cached messages are migrated to this table when the workspace opens.

Run Analysis requires locally retrieved messages and makes one sequential LLM
request per email. It writes `analysis_results.txt`, per-email response files,
and the selected TXT/XLSX/DOCX/PPTX report under a timestamped output folder.
The completion summary reports processed, successful, and failed email counts,
elapsed time, and provides downloads.

**Screen B** exposes a Gmail MCP agent with dynamically advertised
`gmail_search`, `gmail_draft`, `gmail_archive`, `gmail_trash`, and
`download_attachment` tools. The MCP client and server communicate in-process;
the server receives the currently authenticated Gmail service and does not
persist OAuth credentials. Gmail write tools are disabled unless the user
authorizes them for that execution. Drafts are never sent. For cloud models,
Gmail search results are sanitized before being returned to the model; the
agent's user prompt is not redacted and may be sent to the cloud provider.

The shared sidebar selects the model for both screens. The shared error console
shows connection and model-configuration problems. Gmail search, agent search,
archive, trash, and attachment downloads use exponential backoff for transient
Gmail API errors.

Saved queries, retrieved email rows, and analysis history can be managed
separately. **Delete Query** removes the query definition, **Delete Emails**
removes retrieved rows while retaining the query, and **Delete Both** removes
the query, retrieved rows, analysis history, and generated reports. Each
operation requires confirmation. **Reset Database** deletes all workspace
database rows, also with confirmation; it does not delete output files.
Analysis outputs are saved in a YYYY-MM-DD_HH-MM-SS subfolder.
Spreadsheet runs include CSV copies of the model response for Excel. Prose
responses are saved as Markdown. Batch responses are retained if later output
processing fails, and can be inspected, downloaded, or copied/edited from the
analysis history.

Supported formats are TXT (default), XLSX, DOCX, and PPTX. Format keywords
such as "excel", "spreadsheet", "document", "presentation", or "powerpoint"
select an export format automatically.

Hugging Face hosted demo and privacy
------------------------------------

The Space is a browser-only Static app described by `index.html` and
`README.md`; it is deliberately separate from the local Gmail application.
It contains no Gmail OAuth flow, token input, provider API keys, backend,
database, file uploads, or real LLM integration. It uses synthetic examples
and simulated actions only. It never requests Gmail scopes or calls the Gmail
API. Asking users to paste a Gmail token into a public Space would expose a
bearer credential to the service, so that functionality is intentionally not
provided.

The browser downloads the static page from Hugging Face over HTTPS. Search,
analysis, drafts, simulated actions, and report generation then run locally
in the page's JavaScript. The page has no external scripts or network calls;
submitted text is not posted to Hugging Face or sent to a model. Reports are
created in browser memory and downloads are initiated by the browser. Do not
enter real email content, personal information, passwords, OAuth tokens, or
API keys. Hugging Face may still process ordinary page-request/network logs
under its own policies; the application cannot delete platform logs.

This static demo requires no CPU or GPU runtime, so it avoids the ZeroGPU
startup check that requires a `@spaces.GPU` function. The Space metadata uses
`sdk: static` and `app_file: index.html`. If Hugging Face continues starting
the old Gradio/ZeroGPU configuration after deployment, create a Static Space
and update the GitHub Actions `HF_SPACE_ID` variable to point to it.

Automatic cleanup: closing or refreshing the browser tab discards its
in-memory page state. Manual cleanup: check "I understand: clear this demo
session and its visible results", click "Clear my session now", and verify
the success message and empty results. This page does not use browser storage
such as localStorage or cookies for demo content. Restarting or deleting the
Space does not substitute for deleting GitHub data or Hugging Face operational
logs.

GitHub Actions can deploy source to the Space using the GitHub repository
secret HF_TOKEN and variable HF_SPACE_ID. HF_TOKEN is consumed by the GitHub
Actions runner for deployment and is not a Space runtime secret. Do not add
GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, OPENAI_API_KEY, GROQ_API_KEY,
ANTHROPIC_API_KEY, or other application credentials to Space secrets; the hosted
demo does not use them. If any were previously added
to the Space, delete them from Space Settings > Variables and secrets.

To delete the demo session's data, use the in-app manual cleanup above or close
the browser tab. To remove the entire hosted demo, pause or delete the Space
from its Hugging Face Settings page. Deleting the Space removes the hosted app
repository/runtime but is not a substitute for deleting a GitHub repository,
revoking a GitHub Actions token, or removing data from any third-party
operational logs. If a deployment token may have been exposed, revoke it in
Hugging Face token settings and replace the GitHub HF_TOKEN secret.

Before switching an existing Space from the older Gmail-enabled Docker
version, pause it and inspect its Settings:

1. Under Variables and secrets, remove any old GMAIL_CLIENT_ID,
   GMAIL_CLIENT_SECRET, OPENAI_API_KEY, GROQ_API_KEY, ANTHROPIC_API_KEY, or
   other application credential. The new demo does not use any of them.
2. Under Storage, check whether a persistent bucket or volume is attached.
   This app does not need one. If an old volume contains workspace.sqlite3,
   email exports, attachments, or tokens, remove those files from the volume
   or detach and delete the volume according to Hugging Face's controls.
3. Deploy the Static version and verify the Space shows the synthetic demo
   before making it public again. The static page has no access to the old
   Docker app's database or files.
4. Keep HF_TOKEN only in GitHub Settings > Secrets and variables > Actions
   > Secrets for deployment. It must not be added as a Space secret.

The local Windows Streamlit app is separate: it accesses the Gmail account
after local OAuth consent, saves email data and analysis results under the
configured local workspace/output paths, and supports real Gmail operations.
Its data is not sent to Hugging Face unless the user separately deploys code
or manually shares it. See the Security notes and Analysis sections above for
local storage locations and cleanup behavior.

Security notes
--------------

OAuth credentials are held only in Streamlit session memory. The local
workspace database stores Gmail message content, saved queries, and analysis
history under %USERPROFILE%\.my_mail_bot\workspace.sqlite3. It is not encrypted
by the application; protect your Windows account and local disk. The separate
knowledge index stores query/summary pairs under
%USERPROFILE%\.my_mail_bot\knowledge.sqlite3. Neither database stores OAuth tokens.
The default report and attachment output folder is
%USERPROFILE%\Documents\Mail Analysis, unless changed in the UI or with
MAIL_OUTPUT_DIR. Reports are in timestamped subfolders; retrieved attachment
files are in dated subfolders. The application rejects parent-directory
traversal for the configured output folder.

Local data deletion (Windows)
-----------------------------

1. In the local app, click **Disconnect Gmail**. This drops the in-memory
   credentials for the current Streamlit session. Close the app's terminal
   with Ctrl+C to stop the local server.
2. In **Manage saved queries and analysis results**, use **Delete Emails** to
   remove retrieved email records while keeping the query, or **Delete Both**
   to remove a query and its associated database records/results. Use
   **Reset Database** to remove all workspace database rows. These actions do
   not remove all output files.
3. In File Explorer, review and delete the output folder you configured. By
   default this is
   %USERPROFILE%\Documents\Mail Analysis. It may contain email attachments,
   generated reports, and raw model responses. If you chose another folder,
   delete that folder only after checking its contents.
4. To remove all local workspace data and saved settings, close the app and
   delete these specific items if present:
   %USERPROFILE%\.my_mail_bot\workspace.sqlite3
   %USERPROFILE%\.my_mail_bot\knowledge.sqlite3
   %USERPROFILE%\.my_mail_bot\.env
   The `.env` contains your locally saved API/OAuth client credentials; deleting
   it does not revoke the credentials at their provider.
5. To revoke the app's Gmail access, visit
   https://myaccount.google.com/permissions and remove the app. Revoke or
   rotate any provider API key separately in that provider's account settings.

License and commercial use
--------------------------

Copyright (c) 2026 Mario Alberto Sanchez Rodriguez. All rights reserved.

The original, copyrightable Mail Analysis Agent project materials owned by
the copyright holder are made available under the PolyForm Free Trial License
1.0.0. This is a source-available trial license, not an OSI-approved
open-source license.

The license permits use to evaluate whether the software suits a particular
application for fewer than 32 consecutive calendar days, on behalf of an
individual or a company. Changes and new works are permitted only within the
scope of the license. The license does not grant a general right to distribute
copies, sublicense the software, or continue using it outside the permitted
trial purpose. Continued, production, or other use outside the permitted trial
requires separate written permission from the copyright holder.

See the LICENSE file for the complete license terms and COPYRIGHT.md for the
project ownership notice. Third-party components remain subject to their own
licenses; see THIRD_PARTY_NOTICES.md.

GitHub hosting note: GitHub's Terms of Service separately permit users to
view and fork public repositories within GitHub's service. Those platform
permissions are limited to GitHub's functionality and are not a general
software redistribution license. See GitHub's Terms of Service for details:
https://docs.github.com/en/site-policy/github-terms/github-terms-of-service
