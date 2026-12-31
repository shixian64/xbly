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


def shares_recorded_wire(first: tuple[str, str], second: tuple[str, str]) -> bool:
    """An exact, previously recorded alias, never just a shared stamp."""
    sdk, history = first
    other_sdk, other_history = second
    if (sdk and other_sdk and sdk != other_sdk) or (history and other_history and history != other_history):
        return False
    return bool((sdk and sdk == other_sdk) or (history and history == other_history))


def voice_wire_match(metadata: Mapping[str, Any], native: str, sequence: str) -> bool:
    """Match an exact ID, or prove a cross-format alias for a TIM recording."""
    sdk, history = wire_ids(metadata)
    if native and native in (sdk, history):
        return True
    live, roaming = SDK_ID.fullmatch(native), HISTORY_ID.fullmatch(native)
    if live and not sdk:
        sdk = native
    elif roaming and not history:
        history = native
    else:
        return False
    if not sdk or not history:
        return False
    _, stamp, random = sdk.split("-")
    prefix, other_random, other_stamp = history.split("_")
    if (stamp, random) != (other_stamp, other_random):
        return False
    known = str(metadata.get("message_sequence") or "")
    if known and sequence and known != sequence:
        return False
    # Zero alone is a placeholder. The roaming prefix must also attest
    # the same positive sequence already seen on the SDK observation.
    return random != "0" or bool(sequence and sequence == known == prefix and sequence != "0")


def wire_conflict(metadata: Mapping[str, Any], native: str) -> bool:
    """A common time/random may bridge formats, never two IDs in one."""
    if SDK_ID.fullmatch(native):
        known = wire_ids(metadata)[0]
    elif HISTORY_ID.fullmatch(native):
        known = wire_ids(metadata)[1]
    else:
        return False
    return bool(known and native != known)
