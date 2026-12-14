class RagError(Exception):
    """An error whose message is safe to show to the user."""

    status = 400


class NotFoundError(RagError):
    status = 404


class ConflictError(RagError):
    status = 409


class ProviderError(RagError):
    status = 502


def scrub(message: str, *secrets: str | None) -> str:
    """Remove API keys from a message before it leaves the process."""
    for secret in secrets:
        if secret:
            message = message.replace(secret, "[key]")
    return message[:600]
