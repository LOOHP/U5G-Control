"""Normalize the modem's SMS inbox for display."""

from __future__ import annotations

from hashlib import sha256
from typing import Any

MAX_INBOX_MESSAGES = 20
MAX_ARCHIVED_MESSAGES = 100
SmsMessage = dict[str, str | int]
SmsArchive = dict[str, SmsMessage]


def sms_messages(result: dict[str, Any], iccid: str) -> SmsArchive | None:
    """Parse distinct active-SIM messages, keeping only hashed message IDs."""
    records = result.get("sms")
    if not isinstance(records, list):
        return None
    messages: SmsArchive = {}
    for record in records:
        if not isinstance(record, dict) or record.get("iccid") != iccid:
            continue
        message_id = record.get("id")
        sender = record.get("from")
        text = record.get("text")
        timestamp = record.get("timestamp")
        if (
            not isinstance(message_id, str) or not message_id
            or not isinstance(sender, str)
            or not isinstance(text, str)
            or type(timestamp) is not int or timestamp <= 0
        ):
            continue
        key = sha256(message_id.encode()).hexdigest()
        messages[key] = {"sender": sender, "text": text, "timestamp": timestamp}
    return messages


def inbox_messages(messages: SmsArchive, limit: int = MAX_INBOX_MESSAGES) -> list[SmsMessage]:
    """Return newest messages without exposing storage identifiers."""
    newest = sorted(messages, key=lambda key: (messages[key]["timestamp"], key), reverse=True)
    return [
        {field: messages[key][field] for field in ("sender", "text", "timestamp")}
        for key in newest[:limit]
    ]


def merge_sms_archive(archive: SmsArchive, messages: SmsArchive, sim_id: str) -> SmsArchive:
    """Merge messages without dropping entries the modem no longer reports."""
    current = {key: {**message, "sim_id": sim_id} for key, message in messages.items()}
    merged = {**archive, **current}
    newest = sorted(merged, key=lambda key: (merged[key]["timestamp"], key), reverse=True)
    return {key: merged[key] for key in newest[:MAX_ARCHIVED_MESSAGES]}
