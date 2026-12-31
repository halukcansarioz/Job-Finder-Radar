"""Start the local-only AI service and serve the web application."""
import os

import uvicorn


if __name__ == "__main__":
    if os.getenv("AI_HOST", "127.0.0.1") not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Güvenlik için AI servisi yalnızca localhost üzerinde çalışabilir.")

    port = int(os.getenv("AI_PORT", "8765"))
    uvicorn.run("src.ai_api:app", host="127.0.0.1", port=port, reload=False, access_log=False)
