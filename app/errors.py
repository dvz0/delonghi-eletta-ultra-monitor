"""Errors that change how the monitor retries a refresh."""


class AuthRejected(RuntimeError):
    """AWS rejected the JWT. The monitor logs in once more and retries."""
