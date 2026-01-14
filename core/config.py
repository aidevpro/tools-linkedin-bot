"""
LinkedIn Bot Configuration

External data storage pattern - keeps credentials and session data
outside the git repository.

Data directory structure:
    workspace/
    ├── tools-linkedin-bot/          # Project code (git tracked)
    └── data_tools-linkedin-bot/     # External data (NOT git tracked)
        ├── session_data/            # Browser profiles by account
        ├── debug_screenshots/       # Screenshots for debugging
        └── data/
            └── linkedin.db          # Master SQLite database
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class Config:
    """Static configuration loaded from environment variables."""

    # Credentials (from .env)
    EMAIL = os.getenv("LINKEDIN_EMAIL", "")
    PASSWORD = os.getenv("LINKEDIN_PASSWORD", "")

    # Human-like behavior delays
    MIN_ACTION_DELAY = float(os.getenv("MIN_ACTION_DELAY", "3"))
    MAX_ACTION_DELAY = float(os.getenv("MAX_ACTION_DELAY", "8"))
    MIN_TYPING_DELAY = float(os.getenv("MIN_TYPING_DELAY", "0.05"))
    MAX_TYPING_DELAY = float(os.getenv("MAX_TYPING_DELAY", "0.15"))

    # Browser settings
    HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"
    SAVE_SESSION = os.getenv("SAVE_SESSION", "true").lower() == "true"

    # Base URLs
    BASE_URL = os.getenv("LINKEDIN_BASE_URL", "https://www.linkedin.com")

    # External data root
    PROJECT_ROOT = Path(__file__).parent.parent
    DATA_ROOT = Path(os.getenv(
        "LINKEDIN_BOT_DATA_ROOT",
        PROJECT_ROOT.parent / "data_tools-linkedin-bot"
    ))

    # Derived paths
    SESSION_PATH = DATA_ROOT / "session_data"
    DEBUG_PATH = DATA_ROOT / "debug_screenshots"
    DB_PATH = DATA_ROOT / "data" / "linkedin.db"


def get_data_dir() -> Path:
    """Get the external data directory, creating if needed."""
    data_dir = Config.DATA_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_session_dir(account_name: str = "main") -> Path:
    """Get session directory for a specific account."""
    session_dir = Config.SESSION_PATH / account_name
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def get_debug_dir(subpath: str = "") -> Path:
    """Get debug screenshot directory."""
    debug_dir = Config.DEBUG_PATH / subpath if subpath else Config.DEBUG_PATH
    debug_dir.mkdir(parents=True, exist_ok=True)
    return debug_dir


def get_account(account_name: str = "main") -> dict:
    """
    Load account credentials.

    Priority:
    1. accounts.json file (if exists)
    2. Environment variables (.env)

    Returns:
        dict with keys: email, password
    """
    import json

    accounts_file = Config.PROJECT_ROOT / "accounts.json"

    if accounts_file.exists():
        with open(accounts_file) as f:
            data = json.load(f)
            accounts = data.get("accounts", {})
            if account_name in accounts:
                account = accounts[account_name]
                # Merge with env vars for empty fields
                return {
                    "email": account.get("email") or Config.EMAIL,
                    "password": account.get("password") or Config.PASSWORD,
                }

    # Fallback to env vars
    return {
        "email": Config.EMAIL,
        "password": Config.PASSWORD,
    }
