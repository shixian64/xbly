"""Shared asset version contract for the ASGI and standalone HTTP servers."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Sequence


# Open pages from the previous release still request these two semver URLs.
# They may resolve only to their original bytes, even after an SDK upgrade.
_LEGACY_VERSIONS = {
    ("tencent-cloud-chat-3.6.6.js", "3.6.6"): "10b8a3f863401f70",
    ("tim-upload-plugin.js", "1.4.3"): "fcbb109a91240c2f",
}


def asset_cache_control(path: Path, versions: Sequence[str], body: bytes | None) -> str | None:
    """Return None for an expired/ambiguous version. Send the exact bytes checked."""
    suffix = path.suffix.lower()
    if versions:
        if len(versions) != 1 or body is None:
            return None
        version = _LEGACY_VERSIONS.get((path.name, versions[0]), versions[0])
        if sha256(body).hexdigest()[:16] != version:
            return None
        if suffix != ".html":
            return "public, max-age=31536000, immutable"
    if suffix in {".html", ".js", ".css"}:
        return "no-cache"
    return "public, max-age=300"
