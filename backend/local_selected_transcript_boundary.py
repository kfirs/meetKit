"""Exact isolated local ASGI boundary extracted from the reviewed inert control reference.
No external listener, public route or runtime credentials."""
from ipaddress import ip_address
import json
import re
from fastapi import Request
from fastapi.responses import JSONResponse

_MAX_BODY=4096
_LOCAL_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?\Z", re.ASCII)

def _error(code: str, status: int, *, authenticate=False) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if authenticate else None
    return JSONResponse({"synthetic_only": True, "error": code}, status_code=status, headers=headers)


def _strict_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON member")
        result[key] = value
    return result


def _invalid_json_constant(_value):
    raise ValueError("non-finite JSON constant")


class _LocalOnly:
    """Guard test traffic using actual peer and Host, never forwarded headers.

    This is defense in depth; a reverse proxy or misconfigured server that
    substitutes the client address can invalidate this boundary. Do not deploy.
    """

    def __init__(self, app, *, max_body=_MAX_BODY):
        self.app = app
        self.max_body = max_body

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            # No websocket or alternate network protocol in the test transport.
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return

        async def safe_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                ])
                message = {**message, "headers": headers}
            await send(message)

        request = Request(scope)
        hosts = request.headers.getlist("host")
        try:
            peer = ip_address(request.client.host) if request.client else None
        except ValueError:
            peer = None
        if (peer is None or not peer.is_loopback or len(hosts) != 1 or
                not _LOCAL_HOST.fullmatch(hosts[0]) or any(
                    key.lower() in {"origin", "forwarded", "x-real-ip"} or
                    key.lower().startswith("x-forwarded-") for key in request.headers.keys()
                )):
            await _error("local_test_only", 403)(scope, receive, safe_send)
            return

        lengths = request.headers.getlist("content-length")
        if lengths:
            if (len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0], re.ASCII)):
                await _error("invalid_content_length", 400)(scope, receive, safe_send)
                return
            if int(lengths[0]) > self.max_body:
                await _error("body_too_large", 413)(scope, receive, safe_send)
                return
        if scope.get("query_string"):
            await _error("query_not_allowed", 400)(scope, receive, safe_send)
            return
        body = bytearray()
        chunks = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                await _error("invalid_request", 400)(scope, receive, safe_send)
                return
            chunk = message.get("body", b"")
            chunks += 1
            if chunks > 64 or len(body) + len(chunk) > self.max_body:
                await _error("body_too_large", 413)(scope, receive, safe_send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        if lengths and int(lengths[0]) != len(body):
            await _error("invalid_content_length", 400)(scope, receive, safe_send)
            return
        if body:
            if scope["method"] != "POST":
                await _error("body_not_allowed", 400)(scope, receive, safe_send)
                return
            types = request.headers.getlist("content-type")
            if len(types) != 1 or types[0].split(";", 1)[0].strip().lower() != "application/json":
                await _error("json_required", 415)(scope, receive, safe_send)
                return
            try:
                parsed = json.loads(body, object_pairs_hook=_strict_json_object,
                                    parse_constant=_invalid_json_constant)
                if not isinstance(parsed, dict):
                    raise ValueError("JSON object required")
            except (ValueError, UnicodeError, RecursionError):
                await _error("invalid_request", 422)(scope, receive, safe_send)
                return

        # Replay one bounded body to FastAPI/Pydantic; do not forward unbounded
        # request streams or retain payload past the call.
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, safe_send)

