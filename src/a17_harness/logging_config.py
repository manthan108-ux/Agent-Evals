"""Logging setup kept in one place so later services share the same format."""

import logging


def configure_logging(level: str) -> None:
    """Configure simple console logging for local development and CI."""

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
