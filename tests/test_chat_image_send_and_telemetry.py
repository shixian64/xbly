"""Regression tests for JD chat image upload/send and request telemetry."""

from __future__ import annotations

import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image

from bbw_protocol.adapters.jd_chat import JdChatClient, JdChatResult
from bbw_prod.telemetry import (
    record_gate_wait,
    request_telemetry_scope,
    snapshot_request_metrics,
)
from bbw_protocol.telemetry import measure_upstream_call
from bbw_web import bff_server
from bbw_web import flash_photo as F


def _make_image_bytes(fmt: str = "JPEG", size: tuple[int, int] = (320, 240), mode: str = "RGB") -> bytes:
    buf = io.BytesIO()
    img = Image.new(mode, size, (90, 140, 210, 255) if "A" in mode else (90, 140, 210))
    save_kwargs = {"quality": 85} if fmt in {"JPEG", "WEBP", "AVIF"} else {}
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


def _multipart_payload(fields: dict[str, str], filename: str, content_type: str, data: bytes) -> tuple[str, bytes]:
    boundary = "----bbwTestBoundary7MA4YWxkTrZu0gW"
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                f"{v}\r\n"
            ).encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return f"multipart/form-data; boundary={boundary}", b"".join(parts)


class ChatImagePrepareAndOssTests(unittest.TestCase):
    def test_prepare_chat_image_validates_jpeg_and_transcodes_avif(self) -> None:
        jpg = _make_image_bytes("JPEG", (640, 360))
        prepared = F.prepare_chat_image_upload(
            F.UploadPart(filename="camera.jpg", content_type="image/jpeg", data=jpg)
        )
        self.assertEqual(prepared.extension, "jpg")
        self.assertEqual(prepared.content_type, "image/jpeg")
        self.assertEqual((prepared.width, prepared.height), (640, 360))
        self.assertEqual(prepared.filename, "camera.jpg")

        avif = _make_image_bytes("AVIF", (200, 120), mode="RGB")
        transcoded = F.prepare_chat_image_upload(
            F.UploadPart(filename="clip.avif", content_type="image/avif", data=avif)
        )
        self.assertEqual(transcoded.extension, "jpg")
        self.assertEqual(transcoded.content_type, "image/jpeg")
        self.assertEqual((transcoded.width, transcoded.height), (200, 120))
        self.assertTrue(transcoded.filename.endswith(".jpg"))

    def test_prepare_chat_image_rejects_svg_and_corrupt_bytes(self) -> None:
        svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
        with self.assertRaises(F.FlashPhotoError):
            F.prepare_chat_image_upload(
                F.UploadPart(filename="evil.svg", content_type="image/svg+xml", data=svg)
            )
        with self.assertRaises(F.FlashPhotoError):
            F.prepare_chat_image_upload(
                F.UploadPart(filename="bad.jpg", content_type="image/jpeg", data=b"\xff\xd8\xff\x00broken")
            )

    def test_upload_chat_image_oss_writes_primary_and_q30_webp_thumbnail(self) -> None:
        jpg = _make_image_bytes("JPEG", (400, 300))
        prepared = F.prepare_chat_image_upload(
            F.UploadPart(filename="shot.jpg", content_type="image/jpeg", data=jpg)
        )
        im_api = SimpleNamespace(
            aliyun_signature=lambda _c: SimpleNamespace(ok=True, data={"authorization": "OSS testkey:testsecret1234"})
        )
        puts: list[str] = []

        class _FakeResp:
            status = 200
            headers = {"ETag": '"etag-1"'}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, _n=-1):
                return b""

        def _opener(req, timeout=45):
            puts.append(req.full_url)
            return _FakeResp()

        uploaded = F.upload_chat_image_oss(im_api, prepared, opener=_opener)
        self.assertEqual(len(puts), 2)
        self.assertIn("/uploads/chat/images/", uploaded["url"])
        self.assertTrue(uploaded["thumbnail_url"].endswith("_q30.webp"))
        self.assertEqual(uploaded["versions"]["_q30"], uploaded["thumbnail_url"])


class JdChatUploadAndSendImageTests(unittest.TestCase):
    def test_upload_single_file_parses_versions_and_rejects_token_urls(self) -> None:
        client = JdChatClient("secret-token", base_url="https://test.banghua.xin")
        self.addCleanup(client.close)
        fake_resp = MagicMock()
        fake_resp.status_code = 200
        body = {
            "code": 200,
            "message": "ok",
            "data": {
                "id": 987,
                "url": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc.jpg",
                "mimeType": "image/jpeg",
                "originalName": "abc.jpg",
                "size": 12345,
                "width": 1080,
                "height": 720,
                "versions": {
                    "_q30": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc_q30.webp",
                    "unsafe": "https://oss.banghua.xin/x.jpg?token=secret",
                },
            },
        }
        fake_resp.json.return_value = body
        fake_resp.text = json.dumps(body)
        with patch.object(client._http, "post", return_value=fake_resp) as post_mock:
            res = client.upload_single_file(
                b"fake-jpeg",
                filename="abc.jpg",
                content_type="image/jpeg",
                directory="chat/images",
            )
        self.assertTrue(res.ok)
        self.assertEqual(post_mock.call_args.kwargs["params"], {"directory": "chat/images"})
        self.assertEqual(res.data["url"], "https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc.jpg")
        self.assertEqual(
            res.data["thumbnailUrl"],
            "https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc_q30.webp",
        )
        self.assertNotIn("unsafe", res.data["versions"])

    def test_send_image_ws_builds_apk_image_frame_and_never_falls_back_to_text_http(self) -> None:
        client = JdChatClient("secret-token", base_url="https://test.banghua.xin")
        self.addCleanup(client.close)
        captured: dict = {}

        def _fake_ws(message, **kwargs):
            captured["message"] = message
            captured["kwargs"] = kwargs
            return JdChatResult(
                True,
                200,
                {
                    "data": message,
                    "messageId": message["messageId"],
                    "message_id": message["messageId"],
                    "clientMessageId": kwargs.get("client_id", ""),
                    "delivery_uncertain": False,
                    "ws_sent": True,
                },
            )

        with patch.object(client, "_send_ws_chat_message", side_effect=_fake_ws), patch.object(
            client, "_request"
        ) as http_mock:
            res = client.send_image(
                "467615",
                "5279",
                image_url="https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc.jpg",
                thumbnail_url="https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc_q30.webp",
                mime_type="image/jpeg",
                file_name="abc.jpg",
                size=12345,
                width=1080,
                height=720,
                client_message_id="local-image-1",
            )
        self.assertTrue(res.ok)
        http_mock.assert_not_called()
        msg = captured["message"]
        self.assertEqual(msg["type"], "IMAGE")
        self.assertEqual(msg["content"], "")
        self.assertEqual(msg["fromUserId"], 467615)
        self.assertEqual(msg["toUserId"], 5279)
        self.assertEqual(msg["clientMessageId"], "local-image-1")
        self.assertEqual(len(msg["attachments"]), 1)
        self.assertEqual(
            msg["attachments"][0]["thumbnailUrl"],
            "https://oss.banghua.xin/uploads/chat/images/2026/12/17/abc_q30.webp",
        )


class BffImageSendRouteAndTelemetryTests(unittest.TestCase):
    def _invoke_image_send(self, *, jd_chat, can_message: bool = True, im_api=None):
        jpg = _make_image_bytes("JPEG", (300, 200))
        ct, raw_body = _multipart_payload(
            {"to": "5279", "client_message_id": "local-img-test-1"},
            "pic.jpg",
            "image/jpeg",
            jpg,
        )
        user = SimpleNamespace(
            authentication_source="upstream",
            conversation_message_peers=set(),
            app=SimpleNamespace(
                session=SimpleNamespace(uid="467615"),
                im=im_api or SimpleNamespace(),
            ),
            native=SimpleNamespace(jd_chat=jd_chat),
            request_gate=SimpleNamespace(
                acquire_write=lambda: None,
                release=lambda _t: None,
            ),
        )
        captured: dict = {}
        handler = bff_server.Handler.__new__(bff_server.Handler)
        handler.command = "POST"
        handler.path = "/api/im/image/send"
        handler.headers = {
            "Content-Type": ct,
            "Content-Length": str(len(raw_body)),
            "Origin": "https://xbly.shixinn.com",
            "Host": "xbly.shixinn.com",
        }
        handler.rfile = io.BytesIO(raw_body)
        handler._held_user_lock = object()
        handler._check_api_origin = lambda: True
        handler._allow_sensitive_action = lambda *a, **kw: True
        handler.sid = lambda: "sid-1"
        handler.user = lambda _sid: user
        handler.ok = lambda payload, status=200, extra_headers=None: captured.update(
            status=status, payload=payload
        )
        with patch.object(bff_server, "STORE", SimpleNamespace()), patch.object(
            bff_server.Handler,
            "web_user_capabilities",
            return_value={"proactive_private_message": True},
        ), patch.object(
            bff_server.Handler,
            "can_message_peer",
            return_value=can_message,
        ):
            handler.do_POST()
        return captured, user

    def test_bff_image_send_succeeds_and_falls_back_to_oss_only_on_5xx(self) -> None:
        jd_ok = SimpleNamespace(
            upload_single_file=lambda *a, **kw: JdChatResult(
                True,
                200,
                {
                    "id": "att-9",
                    "url": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/ok.jpg",
                    "thumbnailUrl": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/ok_q30.webp",
                    "mimeType": "image/jpeg",
                    "fileName": "pic.jpg",
                    "size": 4096,
                    "width": 300,
                    "height": 200,
                    "versions": {"_q30": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/ok_q30.webp"},
                },
            ),
            send_image=lambda *a, **kw: JdChatResult(
                True,
                200,
                {
                    "messageId": "jd-msg-99",
                    "data": {"messageId": "jd-msg-99", "timestamp": 1797488111000},
                },
            ),
        )
        res, user = self._invoke_image_send(jd_chat=jd_ok)
        self.assertEqual(res["status"], 200)
        self.assertTrue(res["payload"]["ok"])
        self.assertEqual(res["payload"]["message_id"], "jd-msg-99")
        self.assertEqual(res["payload"]["provider"], "jd-chat")
        self.assertEqual(res["payload"]["media"]["url"], "https://oss.banghua.xin/uploads/chat/images/2026/12/17/ok.jpg")
        self.assertIn("5279", user.conversation_message_peers)

        # 4xx upload rejection must NOT fall back to OSS
        jd_4xx = SimpleNamespace(
            upload_single_file=lambda *a, **kw: JdChatResult(False, 400, {}, "图片违规"),
            send_image=MagicMock(),
        )
        with patch.object(F, "upload_chat_image_oss") as oss_mock:
            res_4xx, _ = self._invoke_image_send(jd_chat=jd_4xx)
        self.assertEqual(res_4xx["status"], 400)
        self.assertFalse(res_4xx["payload"]["ok"])
        oss_mock.assert_not_called()
        jd_4xx.send_image.assert_not_called()

        # 5xx upload failure falls back to OSS and completes JD WS send
        jd_5xx = SimpleNamespace(
            upload_single_file=lambda *a, **kw: JdChatResult(False, 502, {}, "upstream 502"),
            send_image=lambda *a, **kw: JdChatResult(
                True,
                200,
                {"messageId": "jd-msg-oss-1", "data": {"messageId": "jd-msg-oss-1"}},
            ),
        )
        with patch.object(
            F,
            "upload_chat_image_oss",
            return_value={
                "url": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/oss.jpg",
                "thumbnail_url": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/oss_q30.webp",
                "content_type": "image/jpeg",
                "fileName": "pic.jpg",
                "size": 4096,
                "width": 300,
                "height": 200,
                "versions": {"_q30": "https://oss.banghua.xin/uploads/chat/images/2026/12/17/oss_q30.webp"},
            },
        ) as oss_mock:
            res_5xx, _ = self._invoke_image_send(jd_chat=jd_5xx)
        self.assertEqual(res_5xx["status"], 200)
        self.assertEqual(res_5xx["payload"]["message_id"], "jd-msg-oss-1")
        oss_mock.assert_called_once()

    def test_request_telemetry_accumulates_upstream_and_gate_wait(self) -> None:
        self.assertEqual(snapshot_request_metrics()["upstream_calls"], 0)
        with request_telemetry_scope() as state:
            record_gate_wait(12.4)
            with measure_upstream_call():
                # Nested upstream calls must not double-count
                with measure_upstream_call():
                    pass
            snap = snapshot_request_metrics(state)
            self.assertEqual(snap["upstream_calls"], 1)
            self.assertAlmostEqual(snap["gate_wait_ms"], 12.4, places=1)
            self.assertGreaterEqual(snap["upstream_ms"], 0.0)
        self.assertEqual(snapshot_request_metrics()["upstream_calls"], 0)



class JdClockSkewOrderingTests(unittest.TestCase):
    def test_jd_message_and_conversation_envelopes_order_by_sequence_despite_client_clock_skew(self) -> None:
        envelope = bff_server._jd_message_envelope(
            {
                "ok": True,
                "data": [
                    {
                        "messageId": "aaaaaaaa-1111-4111-8111-111111111111",
                        "fromUserId": 5279,
                        "toUserId": 467615,
                        "type": "TEXT",
                        "content": "incoming +37s ahead",
                        "sequence": 36385690,
                        "timestamp": 1797487863688,
                    },
                    {
                        "messageId": "bbbbbbbb-2222-4222-8222-222222222222",
                        "fromUserId": 467615,
                        "toUserId": 5279,
                        "type": "TEXT",
                        "content": "outgoing reply with accurate clock",
                        "sequence": 36385717,
                        "timestamp": 1797487839450,
                    },
                    {
                        "messageId": "cccccccc-3333-4333-8333-333333333333",
                        "fromUserId": 5279,
                        "toUserId": 467615,
                        "type": "TEXT",
                        "content": "incoming -166s slow clock",
                        "sequence": 36385897,
                        "timestamp": 1797487700000,
                    },
                ],
            },
            "467615",
            "5279",
        )
        self.assertEqual(
            [row["id"] for row in envelope["items"]],
            [
                "aaaaaaaa-1111-4111-8111-111111111111",
                "bbbbbbbb-2222-4222-8222-222222222222",
                "cccccccc-3333-4333-8333-333333333333",
            ],
        )

        conv_client = SimpleNamespace(
            conversations=lambda **_kw: SimpleNamespace(
                ok=True,
                data=[
                    {
                        "messageId": "11111111-1111-4111-8111-111111111111",
                        "fromUserId": 1001,
                        "toUserId": 467615,
                        "type": "TEXT",
                        "content": "older seq but fast clock",
                        "sequence": 36385690,
                        "timestamp": 1797487900000,
                    },
                    {
                        "messageId": "22222222-2222-4222-8222-222222222222",
                        "fromUserId": 1002,
                        "toUserId": 467615,
                        "type": "TEXT",
                        "content": "newer seq but slow clock",
                        "sequence": 36385897,
                        "timestamp": 1797487700000,
                    },
                ],
            )
        )
        conv_env = bff_server._jd_recent_conversation_envelope(SimpleNamespace(), conv_client, "467615")
        self.assertEqual([c["peer_id"] for c in conv_env["items"]], ["1002", "1001"])


if __name__ == "__main__":
    unittest.main()
