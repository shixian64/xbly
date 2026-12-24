"""Regression tests for server log/logo audit & backend reliability fixes."""

from __future__ import annotations

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from bbw_protocol import sign
from bbw_protocol.client import ApiResult
from bbw_protocol.modules.content import ContentAPI
from bbw_web import bff_server
from bbw_web.media_archive import MediaArchiveError, _sniff, _validate_kind

try:
    from bbw_web.media_native.r2_adapter import _suffix_for_content_type
except Exception:  # pragma: no cover - optional runtime deps on bare dev machines
    _suffix_for_content_type = None

try:
    from bbw_web import jobs
    from bbw_web.persistence import RuntimePersistence
except Exception:  # pragma: no cover - optional runtime deps on bare dev machines
    jobs = None
    RuntimePersistence = None

ROOT = Path(__file__).resolve().parents[1]


def _iso_hdlr_box(handler_fourcc: bytes) -> bytes:
    assert len(handler_fourcc) == 4
    payload = b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00" + handler_fourcc + (b"\x00" * 12) + b"TrackHandler\x00"
    size = 8 + len(payload)
    return size.to_bytes(4, "big") + b"hdlr" + payload


def _iso_ftyp_box(major: bytes, *compat: bytes) -> bytes:
    body = major + (0).to_bytes(4, "big") + b"".join(compat)
    return (8 + len(body)).to_bytes(4, "big") + b"ftyp" + body


class FaviconAndStaticIconTests(unittest.TestCase):
    def test_favicon_svg_asset_and_html_links_exist(self) -> None:
        svg_path = ROOT / "bbw_web" / "static" / "favicon.svg"
        self.assertTrue(svg_path.is_file())
        svg_text = svg_path.read_text(encoding="utf-8")
        self.assertIn("<svg", svg_text)

        index_html = (ROOT / "bbw_web" / "static" / "index.html").read_text(encoding="utf-8-sig")
        admin_html = (ROOT / "bbw_web" / "static" / "admin.html").read_text(encoding="utf-8-sig")
        version = hashlib.sha256(svg_path.read_bytes()).hexdigest()[:16]
        self.assertIn(f'href="/static/favicon.svg?v={version}"', index_html)
        self.assertIn(f'href="/static/favicon.svg?v={version}"', admin_html)

    def test_bff_serves_favicon_without_requiring_authentication(self) -> None:
        previous_store = bff_server.STORE
        bff_server.STORE = SimpleNamespace()
        try:
            for req_path in ("/favicon.ico", "/favicon.svg"):
                captured: list[tuple[int, bytes, str]] = []
                handler = bff_server.Handler.__new__(bff_server.Handler)
                handler.path = req_path
                handler.headers = {}
                handler._send = lambda code, body, ct, **_kw: captured.append((code, body, ct))
                handler.do_GET()
                self.assertEqual(len(captured), 1)
                status, body, content_type = captured[0]
                self.assertEqual(status, 200)
                self.assertEqual(content_type, "image/svg+xml")
                self.assertIn(b"<svg", body)
        finally:
            bff_server.STORE = previous_store

    def test_fastapi_app_serves_favicon_without_authentication(self) -> None:
        try:
            from fastapi.testclient import TestClient
            from bbw_web import api
        except Exception as exc:
            self.skipTest(f"FastAPI runtime deps unavailable: {exc}")
        client = TestClient(api.app)
        for route in ("/favicon.ico", "/favicon.svg"):
            resp = client.get(route)
            self.assertEqual(resp.status_code, 200)
            self.assertIn("image/svg+xml", resp.headers.get("content-type", ""))
            self.assertIn("<svg", resp.text)


class AudioArchiveContainerSniffTests(unittest.TestCase):
    def _sniff_bytes(self, raw: bytes) -> tuple[str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sample.bin"
            target.write_bytes(raw)
            return _sniff(target)

    def test_iso_bmff_voice_with_soun_handler_sniffs_as_audio_mp4(self) -> None:
        for major in (b"isom", b"mp42", b"mp41"):
            with self.subTest(major=major):
                blob = _iso_ftyp_box(major, b"isom", b"mp42") + _iso_hdlr_box(b"soun")
                content_type, ext = self._sniff_bytes(blob)
                self.assertEqual((content_type, ext), ("audio/mp4", "m4a"))
                _validate_kind("audio", content_type)

    def test_non_faststart_m4a_with_moov_at_eof_sniffs_as_audio_mp4(self) -> None:
        mdat = (2_200_008).to_bytes(4, "big") + b"mdat" + (b"\x11" * 2_200_000)
        blob = _iso_ftyp_box(b"isom", b"isom", b"mp42") + mdat + _iso_hdlr_box(b"soun")
        self.assertEqual(self._sniff_bytes(blob), ("audio/mp4", "m4a"))

    def test_3gp_voice_with_soun_handler_sniffs_as_audio_3gpp(self) -> None:
        blob = _iso_ftyp_box(b"3gp4", b"3gp4", b"isom") + _iso_hdlr_box(b"soun")
        content_type, ext = self._sniff_bytes(blob)
        self.assertEqual((content_type, ext), ("audio/3gpp", "3gp"))
        _validate_kind("audio", content_type)

    def test_iso_bmff_with_video_and_audio_tracks_stays_video_mp4(self) -> None:
        blob = _iso_ftyp_box(b"isom", b"isom", b"mp42") + _iso_hdlr_box(b"vide") + _iso_hdlr_box(b"soun")
        content_type, ext = self._sniff_bytes(blob)
        self.assertEqual((content_type, ext), ("video/mp4", "mp4"))
        with self.assertRaises(MediaArchiveError):
            _validate_kind("audio", content_type)

    def test_silk_v3_voice_magic_is_accepted_while_fake_shebang_is_rejected(self) -> None:
        silk_tencent = b"\x02#!SILK_V3\x14\x00" + b"\x88\x99" * 10
        self.assertEqual(self._sniff_bytes(silk_tencent), ("audio/silk", "silk"))
        silk_std = b"#!SILK_V3\x14\x00" + b"\x88\x99" * 10
        self.assertEqual(self._sniff_bytes(silk_std), ("audio/silk", "silk"))
        with self.assertRaises(MediaArchiveError):
            self._sniff_bytes(b"#!SILK_V3\necho pwned\n")

    @unittest.skipIf(_suffix_for_content_type is None, "r2_adapter optional deps unavailable")
    def test_r2_adapter_maps_voice_content_types_to_extensions(self) -> None:
        self.assertEqual(_suffix_for_content_type("audio/amr"), "amr")
        self.assertEqual(_suffix_for_content_type("audio/3gpp"), "3gp")
        self.assertEqual(_suffix_for_content_type("audio/silk"), "silk")
        self.assertEqual(_suffix_for_content_type("video/3gpp"), "3gp")


class BffPresenceAndTimSuspensionTests(unittest.TestCase):
    def test_im_presence_uses_lock_free_request_gate(self) -> None:
        self.assertEqual(bff_server._request_lock_mode("GET", "/api/im/presence"), "none")
        self.assertEqual(bff_server._request_lock_mode("GET", "/api/im/presence?uids=1,2"), "none")

    def test_tim_envelopes_fail_fast_when_tim_is_marked_suspended(self) -> None:
        client = SimpleNamespace(
            recent_contacts=Mock(side_effect=AssertionError("should not call recent_contacts")),
            roaming_messages=Mock(side_effect=AssertionError("should not call roaming_messages")),
        )
        previous = bff_server.PRESENCE_BACKEND
        bff_server.PRESENCE_BACKEND = SimpleNamespace(is_tim_service_suspended=lambda: True)
        try:
            with self.assertRaisesRegex(RuntimeError, "TIM service suspended"):
                bff_server._tim_recent_conversation_envelope(SimpleNamespace(), client, "42")
            with self.assertRaisesRegex(RuntimeError, "TIM service suspended"):
                bff_server._tim_roaming_message_envelope(client, "42", "9")
        finally:
            bff_server.PRESENCE_BACKEND = previous

    def test_tim_envelope_propagates_60020_error_to_presence_backend(self) -> None:
        noted: list[int] = []
        client = SimpleNamespace(
            recent_contacts=Mock(return_value=SimpleNamespace(ok=False, error_code=60020, data={})),
        )
        previous = bff_server.PRESENCE_BACKEND
        bff_server.PRESENCE_BACKEND = SimpleNamespace(
            is_tim_service_suspended=lambda: False,
            mark_presence_rest_unavailable=lambda code: noted.append(code),
        )
        try:
            with self.assertRaisesRegex(RuntimeError, "TIM recent contacts unavailable"):
                bff_server._tim_recent_conversation_envelope(SimpleNamespace(), client, "42")
        finally:
            bff_server.PRESENCE_BACKEND = previous
        self.assertEqual(noted, [60020])

    @unittest.skipIf(RuntimePersistence is None or jobs is None, "redis/rq deps unavailable")
    def test_persistence_marks_60020_suspension_with_hourly_ttl_and_bounded_retry(self) -> None:
        self.assertEqual(jobs.TIM_SERVICE_SUSPENSION_TTL_SECONDS, 3600)

        writes: dict[str, tuple[bytes, int]] = {}

        class FakeRedis:
            def set(self, key, val, ex=None):
                writes[key] = (val if isinstance(val, bytes) else str(val).encode("utf-8"), int(ex or 0))

            def get(self, key):
                entry = writes.get(key)
                return entry[0] if entry is not None else None

        enqueued_kwargs: list[dict] = []

        class FakeQueue:
            def enqueue(self, *_args, **kwargs):
                enqueued_kwargs.append(kwargs)

        persistence = RuntimePersistence.__new__(RuntimePersistence)
        persistence.settings = SimpleNamespace(redis_prefix="bbw")
        persistence.redis = FakeRedis()
        persistence.default_queue = FakeQueue()

        persistence.enqueue_tim_read_sync(account_uid="42", peers=["9"])
        self.assertEqual(len(enqueued_kwargs), 1)
        retry = enqueued_kwargs[0]["retry"]
        self.assertEqual(retry.max, 3)
        self.assertEqual(list(retry.intervals), [360, 1200, 3600])

        persistence.mark_presence_rest_unavailable(60020)
        self.assertEqual(writes["bbw:presence:tim-rest-unavailable"], (b"60020", 3600))
        self.assertEqual(writes["bbw:tim-rest:suspended"], (b"60020", 3600))
        self.assertTrue(persistence.is_tim_service_suspended())


class ContentVersionProtocolTests(unittest.TestCase):
    def test_content_version_passes_system_and_version_code(self) -> None:
        calls: list[tuple[str, dict]] = []
        client = SimpleNamespace(
            session=SimpleNamespace(version_code="162"),
            call=lambda action, **params: calls.append((action, params)) or ApiResult(True, 200, "{}"),
        )
        api = ContentAPI(client)
        api.version()
        self.assertEqual(calls, [("getVersion1", {"system": "android", "version": "162"})])

        calls.clear()
        client.session = SimpleNamespace(version_code=None)
        api.version()
        self.assertEqual(
            calls,
            [("getVersion1", {"system": "android", "version": str(sign.VERSION_CODE)})],
        )


if __name__ == "__main__":
    unittest.main()
