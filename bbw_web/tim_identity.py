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


def wire_sequence(metadata: Mapping[str, Any]) -> str:
    """A roaming key is MsgSeq_MsgRandom_MsgTime; SDK IDs do not encode MsgSeq."""
    sequence = str(metadata.get("message_sequence") or "").strip()
    if sequence and sequence != "0":
        return sequence
    history = wire_ids(metadata)[1]
    return history.split("_", 1)[0] if history else ""


def sequence_marker(sequence: str) -> str:
    """A sparse TIM recall is not a native ID, even if the digits coincide."""
    return "tim-recall:seq:" + sequence


def wire_conflict(metadata: Mapping[str, Any], native: str) -> bool:
    """A common time/random may bridge formats, never two IDs in one."""
    if SDK_ID.fullmatch(native):
        known = wire_ids(metadata)[0]
    elif HISTORY_ID.fullmatch(native):
        known = wire_ids(metadata)[1]
    else:
        return False
    return bool(known and native != known)
