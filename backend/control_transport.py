"""Opt-in, synthetic local FastAPI control transport (not the MeetKit API).

This test factory has no server launcher, no hardware or push integration.
Credentials are caller-injected test-only bearer tokens bound to immutable
Actors. A transport caller cannot assert its identity or a different role.
This is NOT production authentication (in particular it cannot attest actual
hardware state, owner consent, or device gesture). Never use real accounts,
credentials or meeting content, mount this app, or expose it to a network.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from hmac import compare_digest
from ipaddress import ip_address
import json
import re
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .control_protocol import (
    Action, Actor, CaptureState, Command, Grant, Observation, OwnerIntent,
    PairOffer, ProtocolError, Receipt, Role,
)
from .control_store import DurableControlStore, StoreError


_PREFIX = "/local-test/control"
_MAX_BODY = 4096
_MAX_CREDENTIALS = 32
_TOKEN = re.compile(r"[A-Za-z0-9_-]{32,128}\Z", re.ASCII)
_LOCAL_HOST = re.compile(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?\Z", re.ASCII)
_ID_PATTERN = r"^[A-Za-z0-9_.-]{1,128}$"
OpaqueId = Annotated[str, Field(strict=True, min_length=1, max_length=128, pattern=_ID_PATTERN)]
Revision = Annotated[int, Field(strict=True, ge=0, le=2**53 - 1)]


@dataclass(frozen=True)
class TestCredential:
    """Only synthetic identities and high-entropy test tokens supplied out of band."""
    actor: Actor
    token: str = field(repr=False)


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


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PairOfferBody(_Body):
    device_id: OpaqueId
    agent_id: OpaqueId


class PairAcceptBody(_Body):
    confirmed_agent_id: OpaqueId
    visible_owner_confirmation: StrictBool


class IntentBody(_Body):
    request_id: OpaqueId
    action: Action
    meeting_id: OpaqueId | None
    expected_revision: Revision


class ConsentBody(_Body):
    visible_owner_confirmation: StrictBool = False
    consent_confirmed: StrictBool = False


class ReceiptBody(ConsentBody):
    state: CaptureState
    meeting_id: OpaqueId
    revision: Revision


class ObservationBody(ConsentBody):
    state: CaptureState
    meeting_id: OpaqueId | None
    revision: Revision


def _obs(obs: Observation):
    return {
        "state": obs.state, "meeting_id": obs.meeting_id,
        "revision": obs.revision, "observed_at": obs.observed_at,
    }


def _offer(offer: PairOffer):
    return {
        "offer_id": offer.offer_id, "device_id": offer.device_id,
        "agent_id": offer.agent_id, "expires_at": offer.expires_at,
    }


def _grant(grant: Grant):
    return {
        "grant_id": grant.grant_id, "device_id": grant.device_id,
        "agent_id": grant.agent_id, "revoked": grant.revoked,
    }


def _intent(intent: OwnerIntent):
    return {
        "intent_id": intent.intent_id, "grant_id": intent.grant_id,
        "action": intent.action, "meeting_id": intent.meeting_id,
        "expected_revision": intent.expected_revision, "expires_at": intent.expires_at,
    }


def _receipt(receipt: Receipt | None):
    if receipt is None:
        return None
    return {
        "state": receipt.state, "meeting_id": receipt.meeting_id, "revision": receipt.revision,
        "visible_owner_confirmation": receipt.visible_owner_confirmation,
        "consent_confirmed": receipt.consent_confirmed,
    }


def _command(command: Command):
    return {
        "command_id": command.command_id, "intent_id": command.intent_id,
        "grant_id": command.grant_id, "action": command.action, "meeting_id": command.meeting_id,
        "expected_revision": command.expected_revision, "created_at": command.created_at,
        "expires_at": command.expires_at, "status": command.status,
        "receipt": _receipt(command.receipt), "acknowledged_at": command.acknowledged_at,
    }


def _reply(data):
    return {"synthetic_only": True, **data}


def create_local_test_app(store: DurableControlStore, credentials: tuple[TestCredential, ...]) -> FastAPI:
    """Inject a previously explicitly initialized synthetic store and credentials.

    The local admin calls setup_schema and opens/recover_existing deliberately
    before creating this app. No migrations, key creation, process launcher,
    role registration or automatic recovery in the HTTP layer.
    """
    if not isinstance(store, DurableControlStore):
        raise TypeError("explicit local control store required")
    if not isinstance(credentials, tuple) or not 1 <= len(credentials) <= _MAX_CREDENTIALS:
        raise ValueError("bounded tuple of synthetic credentials required")
    registry = {}
    identities = set()
    for item in credentials:
        if not isinstance(item, TestCredential) or not isinstance(item.actor, Actor):
            raise ValueError("invalid test credential")
        if not isinstance(item.token, str) or not _TOKEN.fullmatch(item.token):
            raise ValueError("invalid test token")
        if not re.fullmatch(_ID_PATTERN, item.actor.owner_id, re.ASCII) or not re.fullmatch(
                _ID_PATTERN, item.actor.subject_id, re.ASCII):
            raise ValueError("invalid synthetic identity")
        key = sha256(item.token.encode("ascii")).digest()
        if key in registry or item.actor in identities:
            raise ValueError("duplicate test credential or identity")
        registry[key] = item.actor
        identities.add(item.actor)
    for identity in identities:
        if Actor(Role.OWNER, identity.owner_id, identity.owner_id) not in identities:
            raise ValueError("every identity requires its configured owner")
    # Registry contains only token digests; plaintext token tuple is never
    # retained by the factory closure or written to SQLite.
    app = FastAPI(title="MeetKit synthetic local control only", openapi_url=None,
                  docs_url=None, redoc_url=None)
    app.add_middleware(_LocalOnly)

    def authenticate(request: Request) -> Actor:
        values = request.headers.getlist("authorization")
        if len(values) != 1 or not values[0].startswith("Bearer "):
            raise HTTPException(status_code=401)
        token = values[0][7:]
        if not _TOKEN.fullmatch(token):
            raise HTTPException(status_code=401)
        candidate = sha256(token.encode("ascii")).digest()
        actor = None
        for key, bound_actor in registry.items():
            if compare_digest(key, candidate):
                actor = bound_actor
        if actor is None:
            raise HTTPException(status_code=401)
        return actor

    def role(*allowed):
        def authenticate_role(actor: Actor = Depends(authenticate)):
            if actor.role not in allowed:
                raise HTTPException(status_code=403)
            return actor
        return authenticate_role

    owner_only = role(Role.OWNER)
    agent_only = role(Role.AGENT)
    device_only = role(Role.DEVICE)
    owner_or_agent = role(Role.OWNER, Role.AGENT)

    async def no_payload(request: Request):
        if await request.body():
            raise HTTPException(status_code=400)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request, _exc):
        # Default FastAPI error details may reflect malformed input.
        return _error("invalid_request", 422)

    @app.exception_handler(ProtocolError)
    async def protocol_error(_request, _exc):
        # Hide cross-tenant resource existence and internal state differences.
        return _error("control_request_rejected", 409)

    @app.exception_handler(StoreError)
    async def store_error(_request, _exc):
        return _error("control_store_unavailable", 503)

    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request, exc):
        if exc.status_code == 401:
            return _error("authentication_required", 401, authenticate=True)
        if exc.status_code == 403:
            return _error("role_forbidden", 403)
        if exc.status_code == 404:
            return _error("not_found", 404)
        return _error("request_rejected", exc.status_code)

    @app.post(_PREFIX + "/devices/register", dependencies=[Depends(no_payload)])
    def register(actor=Depends(device_only)):
        store.register_device(actor)
        return _reply({"registered": True})

    @app.post(_PREFIX + "/devices/observe")
    def observe(body: ObservationBody, actor=Depends(device_only)):
        return _reply({"observation": _obs(store.observe_local(actor, **body.model_dump()))})

    @app.post(_PREFIX + "/pairings/offer")
    def offer(body: PairOfferBody, actor=Depends(owner_only)):
        if (Actor(Role.DEVICE, actor.owner_id, body.device_id) not in identities or
                Actor(Role.AGENT, actor.owner_id, body.agent_id) not in identities):
            raise ProtocolError("not authorized")
        return _reply({"offer": _offer(store.offer_pairing(actor, body.device_id, body.agent_id))})

    @app.post(_PREFIX + "/pairings/{offer_id}/accept")
    def accept(offer_id: UUID, body: PairAcceptBody, actor=Depends(device_only)):
        return _reply({"grant": _grant(store.accept_pairing(actor, str(offer_id), **body.model_dump()))})

    @app.post(_PREFIX + "/grants/{grant_id}/revoke", dependencies=[Depends(no_payload)])
    def revoke(grant_id: UUID, actor=Depends(owner_only)):
        store.revoke(actor, str(grant_id))
        return _reply({"revoked": True})

    @app.get(_PREFIX + "/grants/{grant_id}/capture-status")
    def capture_status(grant_id: UUID, actor=Depends(authenticate)):
        obs, stale = store.capture_status(actor, str(grant_id))
        return _reply({"observation": _obs(obs), "stale": stale})

    @app.post(_PREFIX + "/grants/{grant_id}/intents")
    def intent(grant_id: UUID, body: IntentBody, actor=Depends(owner_only)):
        return _reply({"intent": _intent(store.confirm_owner_intent(actor, str(grant_id), **body.model_dump()))})

    @app.post(_PREFIX + "/intents/{intent_id}/issue", dependencies=[Depends(no_payload)])
    def issue(intent_id: UUID, actor=Depends(agent_only)):
        return _reply({"command": _command(store.issue(actor, str(intent_id)))})

    @app.get(_PREFIX + "/commands/{command_id}")
    def get(command_id: UUID, actor=Depends(authenticate)):
        return _reply({"command": _command(store.get_command(actor, str(command_id)))})

    @app.post(_PREFIX + "/commands/{command_id}/deliver", dependencies=[Depends(no_payload)])
    def deliver(command_id: UUID, actor=Depends(device_only)):
        return _reply({"command": _command(store.deliver(actor, str(command_id)))})

    @app.post(_PREFIX + "/commands/{command_id}/authorize")
    def authorize(command_id: UUID, body: ConsentBody, actor=Depends(device_only)):
        return _reply({"command": _command(store.authorize_execution(actor, str(command_id), **body.model_dump()))})

    @app.post(_PREFIX + "/commands/{command_id}/ack")
    def acknowledge(command_id: UUID, body: ReceiptBody, actor=Depends(device_only)):
        receipt = Receipt(**body.model_dump())
        return _reply({"command": _command(store.acknowledge(actor, str(command_id), receipt))})

    @app.post(_PREFIX + "/commands/{command_id}/reject", dependencies=[Depends(no_payload)])
    def reject(command_id: UUID, actor=Depends(device_only)):
        return _reply({"command": _command(store.reject(actor, str(command_id)))})

    @app.post(_PREFIX + "/commands/{command_id}/cancel", dependencies=[Depends(no_payload)])
    def cancel(command_id: UUID, actor=Depends(owner_or_agent)):
        return _reply({"command": _command(store.cancel(actor, str(command_id)))})

    return app
