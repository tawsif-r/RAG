import os

import uvicorn
from dotenv import load_dotenv

from rag.api import create_app
from rag.config import REPO_ROOT


def main() -> None:
    load_dotenv(REPO_ROOT / ".env")
    # Default to loopback only (no login). Override RAG_HOST/RAG_ALLOWED_HOSTS in .env for trusted LAN access.
    host = os.environ.get("RAG_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("RAG_PORT", "8080"))
    uvicorn.run(create_app(), host=host, port=port)


if __name__ == "__main__":
    main()
