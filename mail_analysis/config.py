from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# gmail.modify supports reading, drafts, archiving, and trashing. No send scope
# is requested because this application never sends email.
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def load_user_environment() -> None:
    """Load only the explicitly documented per-user environment file."""
    user_env = Path.home() / ".my_mail_bot" / ".env"
    if user_env.is_file():
        load_dotenv(user_env, override=False)


def is_hosted_space() -> bool:
    return bool(os.getenv("SPACE_ID") or os.getenv("HF_SPACE"))


@dataclass(frozen=True)
class Settings:
    gmail_client_id: str | None
    gmail_client_secret: str | None
    openai_api_key: str | None
    groq_api_key: str | None
    anthropic_api_key: str | None
    lm_studio_base_url: str | None
    lm_studio_model: str
    hosted: bool
    output_dir: Path
    knowledge_db: Path
    workspace_db: Path

    @classmethod
    def from_environment(cls) -> Settings:
        load_user_environment()
        hosted = is_hosted_space()
        home_data = Path.home() / ".my_mail_bot"
        output_dir = Path(os.getenv("MAIL_OUTPUT_DIR", "/tmp/mail-analysis-output" if hosted else str(Path.home() / "Documents" / "Mail Analysis")))
        return cls(
            gmail_client_id=os.getenv("GMAIL_CLIENT_ID"),
            gmail_client_secret=os.getenv("GMAIL_CLIENT_SECRET"),
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            groq_api_key=os.getenv("GROQ_API_KEY"),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            lm_studio_base_url=os.getenv("LM_STUDIO_BASE_URL") or (
                None if hosted else "http://127.0.0.1:1234/v1"
            ),
            lm_studio_model=os.getenv("LM_STUDIO_MODEL", "local-model"),
            hosted=hosted,
            output_dir=output_dir,
            knowledge_db=Path(os.getenv("MAIL_KNOWLEDGE_DB", str(home_data / "knowledge.sqlite3"))),
            workspace_db=Path(os.getenv("MAIL_WORKSPACE_DB", str(home_data / "workspace.sqlite3"))),
        )
