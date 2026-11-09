Mail Analysis Agent
===================

A local-first Streamlit application for searching and analyzing Gmail. Email
content stays local when using LM Studio. For analysis, cloud providers receive
sanitized email content. Draft instructions sent to a cloud provider are not
automatically redacted. OAuth access and refresh tokens exist in memory only
and are never written to disk.

Quick start (Windows 11)
------------------------

1. Install Python 3.10+ from https://www.python.org/downloads/windows/.
2. Run install_and_run.bat. It installs uv if needed, creates the virtual
   environment, installs the project dependencies, and starts the app at
   http://localhost:8501.
3. Optional: create %USERPROFILE%\.my_mail_bot\.env (not in this project).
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

The app loads this user-profile .env file and does not load a project-root
.env. Keys can also be supplied in the UI for the current session only.
Never commit secrets or put them in a public GitHub or Hugging Face repository.
Use repository/Space secrets and environment variables for hosted deployments.

Gmail OAuth
-----------

Configure a Google OAuth Desktop application and enable the Gmail API. The
app requests the Google OAuth scope
https://www.googleapis.com/auth/gmail.modify. This allows reading messages,
creating Gmail drafts, downloading attachments, and moving messages to Trash.
It is a write-capable scope; the app never sends drafts or permanently deletes
messages. Gmail changes require an explicit confirmation in the UI.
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

Local (LM Studio) uses an OpenAI-compatible endpoint, defaulting to
http://127.0.0.1:1234/v1 on local Windows. Start LM Studio's local server
before analysis. The app reads available model IDs from the LM Studio
`/v1/models` endpoint and presents a model selector. Cloud options use Groq,
OpenAI, or Anthropic; before dispatch, subjects,
sender addresses, known names from headers, phone numbers, payment-card-like
numbers, and street addresses are redacted. Review sanitized-email handling
and your provider's privacy terms before use.

Analysis and exports
--------------------

Enter a Gmail search expression (default: newer_than:30d), a prompt, and a
destination folder. Search results are cached locally per Gmail account, exact
search expression, and email limit. Reusing the same search uses cached email
data without fetching messages again. Select **Refresh from Gmail now** to
replace the cached messages. Saved queries retain the search, limit, prompt,
provider, and model so work can be resumed or edited.

Cached queries and analysis history can be deleted independently: remove the
query/cache and keep results, remove results/files and keep the query/cache,
or remove both. Analysis outputs are saved in a YYYY-MM-DD_HH-MM-SS subfolder.
Spreadsheet runs include CSV copies of the model response for Excel. Prose
responses are saved as Markdown. Batch responses are retained if later output
processing fails, and can be inspected, downloaded, or copied/edited from the
analysis history.

Supported formats are TXT (default), XLSX, DOCX, and PPTX. Format keywords
such as "excel", "spreadsheet", "document", "presentation", or "powerpoint"
select an export format automatically.

Hugging Face Spaces
-------------------

The repository includes a Docker Space configuration and a GitHub Actions
workflow. Set the GitHub Actions secret HF_TOKEN (write access to the Space)
and repository variable HF_SPACE_ID (for example, account/mail-analysis).
Configure GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, and cloud provider keys as
Space secrets/environment variables, including ANTHROPIC_API_KEY when used.
The app's cached Gmail data and workspace database are local to the running
instance and are ephemeral on hosted Spaces. Do not configure local filesystem
credentials in the repository. Hosted deployments use a cloud provider by
default; an OpenAI-compatible remote endpoint can be configured with
LM_STUDIO_BASE_URL and LM_STUDIO_MODEL. Do not use a loopback LM Studio URL
inside a hosted Space.

The hosted container uses /tmp/mail-analysis-output as its output folder;
exports are ephemeral unless you download them from the UI. HTTPS is provided
by the hosting platform.

Security notes
--------------

OAuth credentials are held only in Streamlit session memory. The local
workspace database stores Gmail message content, saved queries, and analysis
history under %USERPROFILE%\.my_mail_bot\workspace.sqlite3. It is not encrypted
by the application; protect your Windows account and local disk. The separate
knowledge index stores query/summary pairs under
%USERPROFILE%\.my_mail_bot\knowledge.sqlite3. Neither database stores OAuth tokens.
The output directory must be selected by the user; the application rejects
parent-directory traversal and creates only its timestamped child directory.
