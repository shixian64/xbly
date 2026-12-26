"""Bounded server-side JD receive-only connections; never expose provider tokens."""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import threading
import time
import uuid
from collections import deque
from urllib.parse import quote, urlsplit, urlunsplit


# One connection per active Web runtime, with process-wide memory/thread bounds.
_SLOTS = threading.BoundedSemaphore(32)
_MESSAGE_TYPES = frozenset({
    'TEXT', 'IMAGE', 'AUDIO', 'VOICE', 'VIDEO', 'FILE',
    'STICKER', 'LINK', 'LOCATION', 'SYSTEM',
})
_CONTROL_TYPES = frozenset({'READ_RECEIPT', 'RECALL_MESSAGE'})
_ATTACHMENT_URL_KEYS = (
    'url', 'thumbnailUrl', 'thumbnail_url', 'videoUrl', 'video_url', 'fileUrl', 'file_url',
)
_ATTACHMENT_STR_KEYS = ('id', 'mimeType', 'mime_type', 'fileName', 'file_name', 'name')
_ATTACHMENT_NUM_KEYS = ('width', 'height', 'size', 'duration')


def _safe_media_url(value: object) -> str:
    if not isinstance(value, str) or not (0 < len(value) <= 2048):
        return ''
    if any(ord(c) < 32 for c in value):
        return ''
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ''
    if parsed.scheme not in {'https', 'http'} or not parsed.hostname:
        return ''
    if parsed.username or parsed.password or 'token=' in parsed.query.lower():
        return ''
    return value


def _sanitize_attachments(raw: object) -> list[dict]:
    if not isinstance(raw, list):
        return []
    cleaned_list: list[dict] = []
    for entry in raw[:8]:
        if not isinstance(entry, dict):
            continue
        cleaned: dict = {}
        for key in _ATTACHMENT_URL_KEYS:
            safe_url = _safe_media_url(entry.get(key))
            if safe_url:
                cleaned[key] = safe_url
        for key in _ATTACHMENT_STR_KEYS:
            val = entry.get(key)
            if isinstance(val, str) and 0 < len(val) <= 512 and all(ord(c) >= 32 for c in val):
                cleaned[key] = val
        for key in _ATTACHMENT_NUM_KEYS:
            val = entry.get(key)
            if not isinstance(val, bool) and isinstance(val, (int, float)) and val == val and 0 <= val < 10**12:
                cleaned[key] = int(val) if isinstance(val, int) else float(val)
        if any(key in cleaned for key in _ATTACHMENT_URL_KEYS):
            cleaned_list.append(cleaned)
    return cleaned_list


def websocket_base(base_url: str) -> str:
    parsed = urlsplit(base_url)
    host = parsed.hostname or ''
    if host == 'test.banghua.xin':
        host = 'testchat.banghua.xin'
    if parsed.port:
        host += f':{parsed.port}'
    if parsed.scheme not in {'http', 'https'} or parsed.username or parsed.password:
        raise ValueError('invalid JD base URL')
    return urlunsplit(('wss' if parsed.scheme == 'https' else 'ws', host, parsed.path.rstrip('/'), '', ''))


def websocket_headers(connect, token: str) -> dict:
    # websockets 13's legacy connect accepts **kwargs and only rejects an
    # unknown additional_headers during __aenter__, not at construction.
    # Select the header keyword before opening; never retry after a write.
    try:
        parameters = inspect.signature(connect).parameters
    except (TypeError, ValueError):
        parameters = {}
    key = 'extra_headers' if 'extra_headers' in parameters else 'additional_headers'
    return {key: {'Authorization': f'Bearer {token}'}}


class JdRealtimeReceiver:
    """A bounded replay buffer, activated by authenticated browser polling.

    Only C2C messages involving the bound account enter the buffer. No read
    receipts, sends, credentials, control frames or raw exception text leave it.
    Idle browsers relinquish sockets; logout closes and erases the buffer.
    """

    MAX_FRAME_BYTES = 256 * 1024
    MAX_BUFFER_BYTES = 2 * 1024 * 1024
    MAX_EVENTS = 512
    IDLE_SECONDS = 90.0

    def __init__(self, *, uid: str, token: str, base_url: str, device_id: str = ''):
        self.uid = str(uid)
        self._token = str(token)
        self._base = websocket_base(base_url)
        self._epoch = uuid.uuid4().hex
        # Separate receive and short-send devices so opening a send cannot
        # replace this socket (or the user's native Android connection).
        seed = f'{self.uid}:{device_id}:{self._epoch}'
        self._device = 'web-live-' + hashlib.sha256(seed.encode()).hexdigest()[:24]
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._loop = None
        self._task = None
        self._closed = False
        self._connected = False
        self._last_poll = time.monotonic()
        self._events = deque()
        self._controls = deque()
        self._recent_recalls = deque(maxlen=128)
        self._control_sequence = 0
        self._bytes = 0
        self._sequence = 0
        self._interrupted = False

    def matches(self, uid: str, token: str) -> bool:
        return not self._closed and self.uid == str(uid) and self._token == str(token)

    @staticmethod
    def _recalled_frame(item: dict) -> tuple[str, int]:
        for field in ('content', 'attachments', 'location', 'quote'):
            item.pop(field, None)
        item.update(status='RECALLED', type='TEXT')
        encoded = json.dumps(item, ensure_ascii=False, separators=(',', ':'))
        return encoded, len(encoded.encode('utf-8'))

    def _trim_events_locked(self) -> None:
        while len(self._events) > self.MAX_EVENTS or self._bytes > self.MAX_BUFFER_BYTES:
            self._bytes -= self._events.popleft()[2]

    def _recall_locked(self, key: tuple[str, str, str]) -> None:
        # Receipts can evict a recall long before its message leaves the
        # replay buffer. Redact the buffered rows permanently and remember
        # just the identities for out-of-order or duplicate deliveries.
        self._recent_recalls.append(key)
        for index, (sequence, raw, size, pair_id) in enumerate(self._events):
            if pair_id != key:
                continue
            encoded, new_size = self._recalled_frame(json.loads(raw))
            self._events[index] = (sequence, encoded, new_size, pair_id)
            self._bytes += new_size - size
        self._trim_events_locked()

    def _accept(self, raw: str | bytes) -> None:
        if not isinstance(raw, (str, bytes)) or len(raw) > self.MAX_FRAME_BYTES:
            return
        try:
            value = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return
        # A documented proxy may wrap one native ChatMessage in data. Do not
        # recursively traverse arbitrary payloads, groups, ACKs or credentials.
        if isinstance(value, dict) and isinstance(value.get('data'), dict) and not value.get('fromUserId'):
            value = value['data']
        if not isinstance(value, dict):
            return
        frame_type = str(value.get('type') or '').upper()
        if frame_type not in _MESSAGE_TYPES and frame_type not in _CONTROL_TYPES:
            return
        sender = str(value.get('fromUserId') or '')
        recipient = str(value.get('toUserId') or '')
        mid = str(value.get('messageId') or '')
        stamp = value.get('timestamp')
        if (isinstance(stamp, bool) or not isinstance(stamp, (int, float))
                or not 0 < stamp < 10**14):
            if frame_type in _CONTROL_TYPES and stamp is None:
                stamp = int(time.time() * 1000)
            else:
                return
        if (not sender.isascii() or not sender.isdecimal() or not recipient.isascii()
                or not recipient.isdecimal() or self.uid not in {sender, recipient}
                or len(sender) > 128 or len(recipient) > 128 or sender == '0' or recipient == '0'
                or sender == recipient or value.get('roomId') or value.get('groupId')):
            return
        if frame_type in _CONTROL_TYPES:
            raw_target = str(
                value.get('targetMessageId')
                or value.get('originalMessageId')
                or value.get('original_message_id')
                or value.get('content')
                or mid
                or ''
            ).strip()
            if len(raw_target) > 512 or any(ord(c) < 32 for c in raw_target):
                raw_target = ''
            ctrl = {
                'type': frame_type,
                'fromUserId': value.get('fromUserId'),
                'toUserId': value.get('toUserId'),
                'targetMessageId': raw_target,
                'timestamp': int(stamp) if isinstance(stamp, int) else float(stamp),
            }
            ctrl_encoded = json.dumps(ctrl, ensure_ascii=False, separators=(',', ':'))
            with self._lock:
                if self._closed:
                    return
                if frame_type == 'RECALL_MESSAGE' and raw_target:
                    self._recall_locked((sender, recipient, raw_target))
                self._control_sequence += 1
                self._controls.append((self._control_sequence, ctrl_encoded))
                while len(self._controls) > 128:
                    self._controls.popleft()
            return
        if not mid or len(mid) > 512 or any(ord(c) < 32 for c in mid):
            return
        # Allowlist native DTO fields. In particular never return token-bearing
        # extension fields, debug data or an arbitrary server envelope.
        item = {key: value[key] for key in (
            'messageId', 'fromUserId', 'toUserId', 'content', 'type', 'timestamp',
            'status', 'sequence', 'clientMessageId',
        ) if key in value}
        recall_reason = value.get('recallReason')
        if isinstance(recall_reason, str) and 0 < len(recall_reason) <= 128 and all(ord(c) >= 32 for c in recall_reason):
            item['recallReason'] = recall_reason
        raw_loc = value.get('location')
        if isinstance(raw_loc, dict):
            loc_clean = {}
            for lkey in ('name', 'address', 'title'):
                lval = raw_loc.get(lkey)
                if isinstance(lval, str) and 0 < len(lval) <= 256 and all(ord(c) >= 32 for c in lval):
                    loc_clean[lkey] = lval
            for nkey in ('latitude', 'longitude'):
                nval = raw_loc.get(nkey)
                if not isinstance(nval, bool) and isinstance(nval, (int, float)) and -180.0 <= float(nval) <= 180.0:
                    loc_clean[nkey] = float(nval)
            if loc_clean:
                item['location'] = loc_clean
        raw_quote = value.get('quote')
        if isinstance(raw_quote, dict):
            q_clean: dict[str, object] = {}
            for qk, qmax in (('messageId', 256), ('fromUserNickname', 120), ('content', 500), ('type', 32), ('thumbnailUrl', 2048)):
                qv = raw_quote.get(qk)
                if isinstance(qv, str) and 0 < len(qv) <= qmax and all(ord(c) >= 32 or c in '\n\t' for c in qv):
                    if qk == 'thumbnailUrl' and not (qv.startswith('https://') or qv.startswith('http://')):
                        continue
                    q_clean[qk] = qv
            qf = raw_quote.get('fromUserId')
            if not isinstance(qf, bool) and isinstance(qf, int) and qf > 0:
                q_clean['fromUserId'] = qf
            if q_clean.get('messageId') or q_clean.get('content'):
                item['quote'] = q_clean
        attachments = _sanitize_attachments(value.get('attachments'))
        if attachments:
            item['attachments'] = attachments
        encoded = json.dumps(item, ensure_ascii=False, separators=(',', ':'))
        try:
            size = len(encoded.encode('utf-8'))
        except UnicodeEncodeError:
            return
        if size > self.MAX_FRAME_BYTES:
            return
        with self._lock:
            if self._closed:
                return
            key = (sender, recipient, mid)
            if key in self._recent_recalls:
                encoded, size = self._recalled_frame(item)
            self._sequence += 1
            self._events.append((self._sequence, encoded, size, key))
            self._bytes += size
            self._trim_events_locked()

    def poll(self, cursor: str = '', *, limit: int = 50) -> dict:
        epoch, separator, raw_sequence = str(cursor or '').partition(':')
        if cursor and (len(cursor) > 100 or not separator or len(raw_sequence) > 18 or not raw_sequence.isascii() or not raw_sequence.isdecimal()):
            raise ValueError('invalid live cursor')
        with self._lock:
            if self._closed:
                return {'items': [], 'cursor': '', 'connected': False, 'gap': True}
            self._last_poll = time.monotonic()
            self._start_locked()
            after = int(raw_sequence) if cursor and epoch == self._epoch else 0
            reset = bool(cursor and (epoch != self._epoch or after > self._sequence))
            if after > self._sequence:
                after = 0
            gap = reset or bool(self._events and after < self._events[0][0] - 1)
            events = [entry for entry in self._events if entry[0] > after][:max(1, min(int(limit), 50))]
            last = events[-1][0] if events else after
            return {
                'items': [json.loads(entry[1]) for entry in events],
                'cursor': f'{self._epoch}:{last}', 'connected': self._connected,
                # Unlike the sticky interruption flag, this only describes
                # data lost by this cursor. Snapshot the tail under the same
                # lock to distinguish cold replay from arrivals during paging.
                'cursor_gap': gap, 'tail': self._sequence,
                'gap': gap or self._interrupted, 'has_more': bool(self._events and self._events[-1][0] > last),
            }

    def poll_controls(self, cursor: str = '', *, limit: int = 50) -> dict:
        epoch, separator, raw_sequence = str(cursor or '').partition(':')
        if cursor and (len(cursor) > 100 or not separator or len(raw_sequence) > 18 or not raw_sequence.isascii() or not raw_sequence.isdecimal()):
            raise ValueError('invalid control cursor')
        with self._lock:
            if self._closed:
                return {'items': [], 'cursor': ''}
            after = int(raw_sequence) if cursor and epoch == self._epoch else 0
            reset = bool(cursor and (epoch != self._epoch or after > self._control_sequence))
            if after > self._control_sequence:
                after = 0
            gap = reset or bool(self._controls and after < self._controls[0][0] - 1)
            events = [entry for entry in self._controls if entry[0] > after][:max(1, min(int(limit), 50))]
            last = events[-1][0] if events else after
            return {
                'items': [json.loads(entry[1]) for entry in events],
                'cursor': f'{self._epoch}:{last}',
                'cursor_gap': gap, 'has_more': self._control_sequence > last,
            }

    def _start_locked(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        if not _SLOTS.acquire(blocking=False):
            return
        if self._thread is not None:
            # An idle receiver can restart, but messages while disconnected
            # aren't replayed by this transport. Never imply complete history.
            self._interrupted = True
        self._thread = threading.Thread(target=self._worker, name='jd-live-receiver', daemon=True)
        try:
            self._thread.start()
        except BaseException:
            _SLOTS.release()
            self._thread = None
            raise

    def _worker(self) -> None:
        try:
            asyncio.run(self._run())
        except asyncio.CancelledError:
            pass
        except Exception:
            with self._lock:
                self._interrupted = True
        finally:
            with self._lock:
                self._connected = False
                self._loop = self._task = None
            _SLOTS.release()

    def _active(self) -> bool:
        return not self._stop.is_set() and time.monotonic() - self._last_poll < self.IDLE_SECONDS

    async def _run(self) -> None:
        import websockets
        with self._lock:
            self._loop = asyncio.get_running_loop()
            self._task = asyncio.current_task()
        delay = 1.0
        while self._active():
            try:
                url = self._base + '/ws/chat?token=' + quote(self._token, safe='') + '&deviceId=' + quote(self._device, safe='')
                options = dict(open_timeout=4, close_timeout=1, ping_interval=25, ping_timeout=10,
                               max_size=self.MAX_FRAME_BYTES, max_queue=16)
                connection = websockets.connect(url, **websocket_headers(websockets.connect, self._token), **options)
                async with connection as ws:
                    with self._lock:
                        self._connected = True
                    delay = 1.0
                    heartbeat_at = time.monotonic() + 240
                    while self._active():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=1)
                        except asyncio.TimeoutError:
                            raw = None
                        if raw is not None:
                            self._accept(raw)
                        if time.monotonic() >= heartbeat_at:
                            # APK-compatible application heartbeat, not a message
                            # to another user and not a read acknowledgement.
                            await ws.send(json.dumps({'messageId': str(uuid.uuid4()), 'fromUserId': int(self.uid),
                                                      'toUserId': int(self.uid), 'content': '', 'type': 'HEARTBEAT',
                                                      'timestamp': int(time.time() * 1000)}))
                            heartbeat_at = time.monotonic() + 240
            except asyncio.CancelledError:
                raise
            except Exception:
                # Never log/return exception text: WebSocket URLs contain tokens.
                with self._lock:
                    self._interrupted = True
            finally:
                with self._lock:
                    self._connected = False
            # Back off without occupying the request thread or delaying logout.
            end = time.monotonic() + delay
            while self._active() and time.monotonic() < end:
                await asyncio.sleep(min(.25, max(0, end - time.monotonic())))
            delay = min(delay * 2, 30)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._stop.set()
            self._connected = False
            self._events.clear()
            self._controls.clear()
            self._recent_recalls.clear()
            self._bytes = 0
            self._token = ''
            loop, task, thread = self._loop, self._task, self._thread
        if loop is not None and task is not None:
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass
        if thread is not None and thread is not threading.current_thread():
            # Logout/shutdown must not wait two seconds per active receiver.
            # Cancellation continues asynchronously if the close handshake is slow.
            thread.join(timeout=.25)
