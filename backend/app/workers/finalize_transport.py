"""Validate analyzer publications before Kombu records delivery metadata."""

import base64
import json
from queue import Empty
from typing import Any
from uuid import UUID, uuid4

from kombu.transport.redis import Channel, Transport
from kombu.utils.encoding import bytes_to_str
from kombu.utils.json import loads

FINALIZE_QUEUE = "finalize"
FINALIZE_TASK = "scans.finalize"
MAX_FINALIZE_MESSAGE_BYTES = 4096


def trusted_finalize(message: Any) -> dict[str, Any] | None:
    try:
        encoded = message["body"]
        if (
            message["headers"]["task"] != FINALIZE_TASK
            or message["content-type"] != "application/json"
            or not isinstance(encoded, str)
            or len(encoded) > 512
        ):
            return None
        args, kwargs, canvas = json.loads(base64.b64decode(encoded, validate=True))
        if (
            not isinstance(args, list)
            or len(args) != 1
            or not isinstance(args[0], str)
            or str(UUID(args[0])) != args[0]
            or kwargs != {}
            or not isinstance(canvas, dict)
            or any(value is not None for value in canvas.values())
        ):
            return None
    except (KeyError, TypeError, ValueError):
        return None

    task_id = str(uuid4())
    body = base64.b64encode(json.dumps([args, {}, {}]).encode()).decode("ascii")
    return {
        "body": body,
        "content-type": "application/json",
        "content-encoding": "utf-8",
        "headers": {"task": FINALIZE_TASK, "id": task_id, "ignore_result": True},
        "properties": {
            "correlation_id": task_id,
            "delivery_tag": task_id,
            "body_encoding": "base64",
            "delivery_info": {"exchange": "", "routing_key": FINALIZE_QUEUE},
        },
    }


class FinalizeChannel(Channel):
    def _brpop_read(self, **options: Any) -> bool:
        # Kombu 5.7's Redis consumer decodes the payload before its delivery
        # hook. Bound and decode the untrusted lane here while retaining the
        # transport's BRPOP connection lifecycle.
        try:
            try:
                item = self.client.parse_response(self.client.connection, "BRPOP", **options)
            except self.connection_errors:
                if self.client.connection:
                    self.client.connection.disconnect()
                raise
            if not item:
                raise Empty
            destination, raw = item
            destination = bytes_to_str(destination)  # type: ignore[no-untyped-call]
            queue = destination.rsplit(self.sep, 1)[0]
            self._queue_cycle.rotate(queue)
            if queue == FINALIZE_QUEUE:
                if len(raw) > MAX_FINALIZE_MESSAGE_BYTES:
                    return True
                try:
                    message = json.loads(raw)
                except (ValueError, RecursionError):
                    return True
            else:
                message = loads(raw)  # type: ignore[no-untyped-call]
            self.connection._deliver(message, queue)
            return True
        finally:
            self._in_poll = None  # type: ignore[assignment]
            self._flush_brpop_reauth()  # type: ignore[no-untyped-call]


class FinalizeTransport(Transport):
    Channel = FinalizeChannel

    def _deliver(self, message: Any, queue: str) -> None:
        if queue == FINALIZE_QUEUE:
            message = trusted_finalize(message)
            if message is None:
                return
        super()._deliver(message, queue)  # type: ignore[no-untyped-call]
