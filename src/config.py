from pathlib import Path
from typing import Any, Dict
import os
import yaml
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.yaml"
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "jobs.db"


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    load_dotenv(ROOT_DIR / ".env")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_env_settings() -> Dict[str, Any]:
    load_dotenv(ROOT_DIR / ".env")
    return {
        "smtp_host": (os.getenv("SMTP_HOST") or "smtp.gmail.com").strip(),
        "smtp_port": int(os.getenv("SMTP_PORT") or "587"),
        "smtp_user": os.getenv("SMTP_USER", ""),
        "smtp_password": os.getenv("SMTP_PASSWORD", ""),
        "email_to": os.getenv("EMAIL_TO", ""),
        "email_from_name": os.getenv("EMAIL_FROM_NAME", "İş Bulucu Radarı"),
        "live_scan": os.getenv("LIVE_SCAN", "1") == "1",
    }
