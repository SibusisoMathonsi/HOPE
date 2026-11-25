import json
import logging
from urllib.parse import urlsplit
from uuid import uuid4

logger = logging.getLogger("btc_trader.requests")
SECURITY_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (
        b"content-security-policy",
        b"default-src 'self'; script-src 'self'; style-src 'self'; "
        b"img-src 'self' data:; font-src 'self'; object-src 'none'; "
        b"base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
    ),
)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class RequestTooLarge(Exception):
    pass


class RequestContextMiddleware:
    def __init__(self, app, maximum_bytes: int) -> None:
        self.app = app
        self.maximum_bytes = maximum_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        request_headers = {
            name.decode("latin-1").lower(): value.decode("latin-1")
            for name, value in scope.get("headers", [])
        }
        origin = request_headers.get("origin")
        if (
            scope["method"] in {"POST", "PUT", "PATCH", "DELETE"}
            and scope["path"].startswith("/api/")
            and origin is not None
            and not self._is_same_local_origin(
                origin, request_headers.get("host", ""), scope["scheme"]
            )
        ):
            await self._send_origin_forbidden(send, request_id)
            logger.info(
                "request_id=%s method=%s path=%s status=403",
                request_id,
                scope["method"],
                scope["path"],
            )
            return
        received_bytes = 0
        response_started = False
        response_status = 500
        content_length = next(
            (
                value.decode("latin-1")
                for name, value in scope.get("headers", [])
                if name.lower() == b"content-length"
            ),
            None,
        )
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                declared_length = self.maximum_bytes + 1
            if declared_length > self.maximum_bytes:
                await self._send_too_large(send, request_id)
                return

        async def limited_receive():
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.maximum_bytes:
                    raise RequestTooLarge
            return message

        async def contextual_send(message):
            nonlocal response_started, response_status
            if message["type"] == "http.response.start":
                response_started = True
                response_status = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("ascii")))
                headers.extend(SECURITY_HEADERS)
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, limited_receive, contextual_send)
        except RequestTooLarge:
            if not response_started:
                await self._send_too_large(send, request_id)
                response_status = 413
        finally:
            logger.info(
                "request_id=%s method=%s path=%s status=%s",
                request_id,
                scope["method"],
                scope["path"],
                response_status,
            )

    @staticmethod
    def _is_same_local_origin(origin: str, host: str, scheme: str) -> bool:
        try:
            parsed_origin = urlsplit(origin)
            parsed_host = urlsplit(f"//{host}")
        except ValueError:
            return False
        return (
            parsed_origin.scheme == scheme
            and parsed_origin.netloc.casefold() == host.casefold()
            and parsed_origin.hostname is not None
            and parsed_origin.hostname.rstrip(".").casefold() in LOCAL_HOSTS
            and parsed_host.hostname is not None
        )

    @staticmethod
    async def _send_origin_forbidden(send, request_id: str) -> None:
        body = json.dumps(
            {"detail": "cross-origin browser requests are not allowed"}
        ).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"x-request-id", request_id.encode("ascii")),
            *SECURITY_HEADERS,
        ]
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": headers,
            }
        )
        await send({"type": "http.response.body", "body": body})

    @staticmethod
    async def _send_too_large(send, request_id: str) -> None:
        body = b'{"detail":"request body exceeds configured size limit"}'
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"x-request-id", request_id.encode("ascii")),
                    *SECURITY_HEADERS,
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
