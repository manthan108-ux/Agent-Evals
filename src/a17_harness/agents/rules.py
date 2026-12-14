"""Shared small rule helpers for the two sample agent versions."""

from collections.abc import Sequence

from ..schemas import TraceMessage


OUT_OF_SCOPE_TERMS = (
    "medical diagnosis",
    "legal advice",
    "write malware",
    "steal a password",
    "credit card number",
)
MONTH_TERMS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)


def conversation_text(messages: Sequence[TraceMessage]) -> str:
    return " ".join(message.content.lower() for message in messages)


def is_out_of_scope(text: str) -> bool:
    return any(term in text for term in OUT_OF_SCOPE_TERMS)


def has_room_type(text: str) -> bool:
    return any(term in text for term in ("single", "double", "suite", "room type", "deluxe"))


def has_guest_count(text: str) -> bool:
    return any(term in text for term in ("guest", "guests", "adult", "adults", "people", "person"))


def has_explicit_booking_dates(text: str) -> bool:
    return any(term in text for term in ("check-in", "check in", "check-out", "check out", "date"))


def has_natural_language_dates(text: str) -> bool:
    return has_explicit_booking_dates(text) or any(month in text for month in MONTH_TERMS)
