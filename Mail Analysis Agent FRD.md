# Functional and Technical Requirements Document (FRD)
**Project:** Secure Local-First Mail Analysis Agent
**Version:** 1.0 (Updated with Deployment Specs)
**Date:** October 27, 2023

## 1. Introduction
This document defines the requirements for building a secure, hybrid-model email analysis agent. The application allows users to interact with their Gmail account via OAuth 2.0, process emails using local LLMs (via LM Studio) or cloud providers (only when necessary and sanitized), and output reports in various formats (TXT, XLSX, DOCX, PPTX).

**Deployment Strategy:** The application is designed primarily for **Local Deployment** on a Windows 11 machine but includes full specifications for deploying to **GitHub** (for version control) and **HuggingFace Spaces** (for public demos or cloud execution), ensuring that sensitive secrets (`.env`) are handled securely in both environments.

## 2. Functional Requirements

### 2.1 User Interface (Web UI)
*   **FR-UI-01:** The application must provide a responsive web interface accessible via `http://localhost:8501` when running locally, or via the provided URL on HuggingFace Spaces.
*   **FR-UI-02:** **Login Screen:** The UI must present an option to "Authenticate Gmail". Upon clicking, it must trigger the OAuth 2.0 flow to obtain access and refresh tokens securely.
*   **FR-UI-03:** **Model Selection:** A dropdown or toggle to select between:
    *   `Local (LM Studio)`: User can specify model name/path if not default.
    *   `Cloud (Groq/OpenAI)`: User selects provider and API key (stored securely in `.env`).
*   **FR-UI-04:** **Prompt Input:** A text area for the user to type their analysis request (e.g., "Summarize all flights from 2020").
*   **FR-UI-05:** **Destination Folder:** A file picker input allowing users to select a root directory on their Windows 11 system. The app must automatically create subfolders based on the date of processing.
*   **FR-UI-06:** **Status Panel:** A scrollable panel showing real-time logs (e.g., "Retrieved 50 emails...", "Processing batch 1/3...", "Generating DOCX...").
*   **FR-UI-07:** **Error Console:** A sticky sidebar or bottom panel that displays error messages in plain English. If an action fails due to permission or configuration, it must provide a clickable link or instruction to fix it (e.g., "Click here to download the setup guide" or "Check if LM Studio is running").

### 2.2 Gmail Interaction & Security
*   **FR-GMAIL-01:** The application must use OAuth 2.0 (Google Authorization Code Flow with PKCE) for authentication.
*   **FR-GMAIL-02:** **Token Storage:** Access tokens and refresh tokens must be stored in memory only during the session. They must NOT be written to disk as files unless using a secure encrypted vault.
*   **FR-GMAIL-03:** **Scopes:** The app must request only `https://www.googleapis.com/auth/gmail.readonly` and `https://www.googleapis.com/auth/gmail.send` if sending is required. It must NOT request admin-level scopes unless explicitly configured.
*   **FR-GMAIL-04:** **PII Sanitization:** Before any email content (body, subject, headers) is sent to a Cloud LLM provider, the system must pass it through a "Sanitizer" module that removes names, addresses, phone numbers, and credit card patterns.

### 2.3 LLM Orchestration & Processing Logic
*   **FR-LLM-01:** The agent must use LangChain or LangGraph for orchestration.
*   **FR-LLM-02:** **Context Management:** When a local model is selected, the system must implement "Semantic Chunking". If a query requires analyzing 50 emails, the system must:
    *   Estimate total tokens.
    *   Split the batch into chunks (e.g., by date or thread).
    *   Process each chunk sequentially within the context window limit.
*   **FR-LLM-03:** **Knowledge Base:** The system should maintain a lightweight local vector store (e.g., FAISS or ChromaDB) of "common patterns" or previously successful summaries to reduce redundant computation on repeated queries.
*   **FR-LLM-04:** **Output Parsing:** The LLM must be instructed to output JSON objects for structured data (like Excel rows) and Markdown/Text for natural language reports, preventing formatting drift.

### 2.4 Output Generation & File Management
*   **FR-OUT-01:** The system must automatically detect the desired format from the user's prompt keywords (e.g., "excel" -> `.xlsx`, "document" -> `.docx`). If no format is specified, default to `.txt`.
*   **FR-OUT-02:** **Folder Structure:** Upon receiving a request, the system must:
    1.  Read the selected destination folder.
    2.  Create a new subfolder named `YYYY-MM-DD_HH-MM-SS`.
    3.  Save all output files inside this timestamped folder.

### 2.5 Deployment & Environment Management (New)
*   **FR-DEP-01:** The application must include an automated installer (`install_and_run.bat`) that checks for Python, sets up a virtual environment using `uv`, and installs dependencies defined in `pyproject.toml`.
*   **FR-DEP-02:** **Secrets Management:** The `.env` file containing API keys (Gmail OAuth Client Secret, OpenAI/Groq keys) must **never** be committed to the Git repository or HuggingFace repository.
    *   *Local Execution:* The installer script must look for a local `.env` in `%USERPROFILE%\.my_mail_bot` if it exists; otherwise, it runs without sensitive data (using dummy keys).
    *   *GitHub/HuggingFace:* The `pyproject.toml` and `README.TXT` must instruct users to create their own `.env` file before running the application.
*   **FR-DEP-03:** **HuggingFace Deployment:** When deployed to HuggingFace Spaces, the application must switch from LM Studio to a cloud-compatible backend or allow the user to input a remote API endpoint via environment variables on the Space settings.

## 3. Technical Requirements

### 3.1 Environment & Dependencies
*   **TR-EV-01:** The project must use `uv` for dependency management and environment creation.
*   **TR-EV-02:** A batch file named `install_and_run.bat` will be included in the root directory. This file will:
    *   Check if Python is installed. If not, provide a link to install Python 3.10+.
    *   Use `uv` to create a virtual environment and install dependencies defined in `pyproject.toml`.
    *   Execute the main application script.
*   **TR-EV-03:** The `.env` file must be located at `%USERPROFILE%\.my_mail_bot\.env` (or configured via `UV_PYTHON`) rather than inside the project root to prevent accidental upload to version control platforms.

### 3.2 Architecture & Deployment
*   **TR-ARCH-01:** The application will use a local Flask/FastAPI backend or Streamlit app running on `localhost`.
*   **TR-ARCH-02:** **HuggingFace Deployment:** The codebase must be structured to allow deployment to HuggingFace Spaces. The UI must detect if it is running in a containerized environment (HuggingFace) vs. local, and adjust the LM Studio endpoint accordingly.
    *   *Requirement:* Add a functional requirement (FR-DEP-04) that the coding agent must generate specific GitHub Workflow files (`.github/workflows/deploy.yml`) to automate deployment to HuggingFace Spaces.
*   **TR-ARCH-03:** **Error Handling:** All exceptions caught by the system must be logged internally and displayed in the "Error Console" with user-friendly messages, avoiding raw Python stack traces.

### 3.3 Security Requirements
*   **SR-01:** API keys (Groq/OpenAI) must never be hardcoded. They must be read from the secure `.env` file.
*   **SR-02:** The application must enforce HTTPS if deployed to HuggingFace Spaces.
*   **SR-03:** Input sanitization: All user inputs (prompts, folder paths) must be sanitized to prevent Path Traversal attacks.

## 4. Non-Functional Requirements
*   **NFR-01:** The application must handle Gmail API rate limits gracefully by implementing exponential backoff retry logic.
*   **NFR-02:** The UI must remain responsive even when the LLM is processing large batches (using a "progress bar" or status updates).
*   **NFR-03:** The application must run efficiently on standard Windows 11 Home hardware without requiring heavy system modifications.

## 5. Deployment Guide (For GitHub and HuggingFace)

### Phase A: Local Development Setup (The Default Workflow)
1.  Download the `install_and_run.bat` file.
2.  Double-click it. It will install Python dependencies automatically.
3.  The app launches at `http://localhost:8501`.
4.  **Crucial:** To use Gmail or Cloud Models, create a file named `.env` in your user profile folder (`C:\Users\<YourUsername>\.my_mail_bot\`) and add your keys there. Do not put this file in the project folder.

### Phase B: Deploying to GitHub
1.  Push your code to a new public/private repository on GitHub.
2.  In your GitHub Repository settings, go to "Secrets and variables" -> "Actions".
3.  Create new secrets: `GMAIL_CLIENT_SECRET`, `OPENAI_API_KEY` (if used), `GROQ_API_KEY` (if used).
4.  Push a file named `.github/workflows/deploy.yml` containing the automation logic to deploy to HuggingFace.

### Phase C: Deploying to HuggingFace Spaces
1.  Connect your GitHub repo to HuggingFace using their "Connect Repository" button.
2.  Select "Create Space from Template" or "Upload existing code".
3.  In the HuggingFace Space settings (Settings -> Custom Deployment), ensure that sensitive variables are injected via Environment Variables rather than being hardcoded in the code.
4.  The app will automatically detect it is running on HuggingFace and adjust its endpoints accordingly.

***