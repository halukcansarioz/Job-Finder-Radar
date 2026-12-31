"""Start the local-only AI service and serve the web application."""
import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent


def run() -> None:
    # Load the same file before reading the port and before importing src.ai_api.
    load_dotenv(ROOT_DIR / ".env")

    configured_host = os.getenv("AI_HOST", "127.0.0.1")
    if configured_host not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Güvenlik için AI servisi yalnızca localhost üzerinde çalışabilir.")

    try:
        port = int(os.getenv("AI_PORT", "8765"))
    except ValueError as exc:
        raise SystemExit("AI_PORT 1-65535 arasında bir tam sayı olmalıdır.") from exc
    if not 1 <= port <= 65535:
        raise SystemExit("AI_PORT 1-65535 arasında olmalıdır.")

    uvicorn.run(
        "src.ai_api:app",
        host="127.0.0.1",
        port=port,
        reload=False,
        access_log=False,
    )


if __name__ == "__main__":
    run()
