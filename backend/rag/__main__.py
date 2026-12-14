import os

import uvicorn

from rag.api import create_app


def main() -> None:
    # Loopback only: there is no login, so the app must not be reachable from the network.
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("RAG_PORT", "8000")))


if __name__ == "__main__":
    main()
