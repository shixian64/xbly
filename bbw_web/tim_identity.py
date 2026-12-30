"""Identity evidence shared by TIM history ingestion and archive rendering."""
from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any


SDK_ID = re.compile(r"^\d{12,}-(\d{9,13})-(\d{1,20})$")
HISTORY_ID = re.compile(r"^\d{1,20}_(\d{1,20})_(\d{9,13})$")


def wire_ids(metadata: Mapping[str, Any]) -> tuple[str, str]:
    """Remember exact IDs across format changes, not just random/time."""
    sdk = history = ""
    aliases = metadata.get("raw_upstream_message_ids")
    for candidate in (
        *(aliases if isinstance(aliases, list) else ()),
        metadata.get("raw_upstream_message_id"), metadata.get("message_key"),
    ):
        native = str(candidate or "").strip()
        if not sdk and SDK_ID.fullmatch(native):
            sdk = native
        if not history and HISTORY_ID.fullmatch(native):
            history = native
        if sdk and history:
            break
    return sdk, history


def wire_conflict(metadata: Mapping[str, Any], native: str) -> bool:
    """A common time/random may bridge formats, never two IDs in one."""
    if SDK_ID.fullmatch(native):
        known = wire_ids(metadata)[0]
    elif HISTORY_ID.fullmatch(native):
        known = wire_ids(metadata)[1]
    else:
        return False
    return bool(known and native != known)
