"""Synthetic local capture/return ingress over the existing coordinator.

Separate opt-in ASGI app, never mounted or launched. No notification sender,
grant minting, recovery attestation, or new persistence. Do not use with real
accounts, files, proxy forwarding or externally bound servers.
"""
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
import json
import re
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .control_protocol import Actor, Role
from .control_transport import TestCredential, _LocalOnly, _TOKEN, _MAX_CREDENTIALS, _ID_PATTERN, _error
from .capture_handoff import CaptureHandoffCoordinator, CaptureHandoffRejected, ReturnKind, ReturnUpdate, FailureCode
from .capture_returns import InsightEntry, InsightsPayload, ReturnRejected, MAX_INSIGHTS, MAX_REVISION
from .capture_ready import MAX_CHUNK, MAX_ITEMS, MAX_TOTAL_MEDIA
from .event_journal import MAX_EVENTS
from .capture_transcript import TranscriptRef

PREFIX = "/local-test/capture"
OWNER_PREFIX = PREFIX + "/owner/v1"
MAX_BODY = 128 * 1024
Identifier = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")]
Digest = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
Revision = Annotated[int, Field(strict=True, ge=1, le=MAX_EVENTS)]
ResultRevision = Annotated[int, Field(strict=True, ge=1, le=MAX_REVISION)]
ItemIds = Annotated[list[Identifier], Field(max_length=MAX_ITEMS)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DefaultBody(Body):
    config_id: Identifier | None
    expected_config_id: Identifier | None
    confirmed: StrictBool


class ResolveBody(Body):
    sealed_revision: Revision


class SealBody(ResolveBody):
    sealed_digest: Digest


class TranscriptSelectionBody(SealBody):
    version_id: Identifier
    payload_digest: Digest


class PrepareTranscriptBody(Body):
    config_id: Identifier
    expected_revision: Revision
    transcript: TranscriptSelectionBody
    photo_ids: ItemIds = Field(default_factory=list)
    note_ids: ItemIds = Field(default_factory=list)
    confirmed: StrictBool
    finish_command_id: Identifier | None = None


class CancelTranscriptBody(SealBody):
    confirmed: StrictBool


class RangeBody(SealBody):
    offset: Annotated[int, Field(strict=True, ge=0, lt=MAX_TOTAL_MEDIA)]
    limit: Annotated[int, Field(strict=True, ge=1, le=MAX_CHUNK)]


class EntryBody(Body):
    kind: Annotated[str, Field(strict=True, max_length=32)]
    text: Annotated[str, Field(strict=True, min_length=1, max_length=2000)]
    evidence_ids: Annotated[list[Identifier], Field(min_length=1, max_length=64)]


class PayloadBody(Body):
    summary: Annotated[str, Field(strict=True, min_length=1, max_length=4000)]
    entries: Annotated[list[EntryBody], Field(max_length=MAX_INSIGHTS)] = Field(default_factory=list)


class ReturnBody(SealBody):
    sequence: ResultRevision
    kind: ReturnKind
    processed_item_ids: ItemIds
    result_id: Identifier | None = None
    result_digest: Digest | None = None
    failure_code: FailureCode | None = None
    payload: PayloadBody | None = None

    def update(self):
        p = self.payload
        payload = None if p is None else InsightsPayload(p.summary, tuple(
            InsightEntry(e.kind, e.text, tuple(e.evidence_ids)) for e in p.entries))
        return ReturnUpdate(self.sequence, self.kind, tuple(self.processed_item_ids),
                            self.result_id, self.result_digest, self.failure_code, payload)


class ReviewBody(ResolveBody):
    result_revision: ResultRevision
    result_id: Identifier
    result_digest: Digest
    review_confirmed: StrictBool


def _state(s):
    # Status/ack/callback responses are metadata receipts, never insight text.
    result = s.latest_return
    return {"synthetic_only":True,"doorbell":asdict(s.doorbell),
            "phase":s.phase,"acknowledged":s.acknowledged,"claimed":s.claimed,
            "owner_reviewed":s.owner_reviewed,"delivery":s.delivery,
            "latest_return":None if result is None else {
                "sequence":result.sequence,"kind":result.kind,"result_id":result.result_id,
                "result_digest":result.result_digest,"failure_code":result.failure_code}}


def _invoke(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (CaptureHandoffRejected, ReturnRejected):
        # Equal denial for nonexistent/foreign/revoked/expired identities.
        raise HTTPException(403) from None
    except Exception:
        # No reflected provider data, paths, SQL or exception details.
        raise HTTPException(503) from None


def create_local_capture_test_app(coordinator: CaptureHandoffCoordinator,
                                  credentials: tuple[TestCredential, ...], *,
                                  enabled: bool = False) -> FastAPI:
    """Explicit local synthetic factory. Pass a coordinator with compatible
    thread-safe connections; its locking and canonical authority remain in it.
    Restart recovery and owner-approved preparation stay trusted local actions,
    not JSON attestations. No automatic delivery or discovery/listing for agents.
    """
    if not isinstance(coordinator, CaptureHandoffCoordinator):
        raise TypeError("explicit capture coordinator required")
    if type(enabled) is not bool:
        raise ValueError("explicit enablement required")
    if type(credentials) is not tuple or not 1 <= len(credentials) <= _MAX_CREDENTIALS:
        raise ValueError("bounded synthetic credentials required")
    registry = {}
    identities = set()
    for item in credentials:
        if (not isinstance(item, TestCredential) or not isinstance(item.actor, Actor) or
            item.actor.role not in {Role.OWNER, Role.AGENT} or
            not isinstance(item.token, str) or not _TOKEN.fullmatch(item.token) or
            not re.fullmatch(_ID_PATTERN,item.actor.owner_id,re.ASCII) or
            not re.fullmatch(_ID_PATTERN,item.actor.subject_id,re.ASCII)):
            raise ValueError("invalid synthetic credential")
        key = sha256(item.token.encode("ascii")).digest()
        if key in registry or item.actor in identities:
            raise ValueError("duplicate synthetic credential or identity")
        registry[key] = item.actor
        identities.add(item.actor)
    if any(Actor(Role.OWNER,a.owner_id,a.owner_id) not in identities for a in identities):
        raise ValueError("configured synthetic owner required")
    app = FastAPI(title="MeetKit synthetic local capture", openapi_url=None, docs_url=None, redoc_url=None)
    app.add_middleware(_LocalOnly,max_body=MAX_BODY)

    def auth(request: Request):
        if not enabled:
            raise HTTPException(404)
        values = request.headers.getlist("authorization")
        if len(values) != 1 or not values[0].startswith("Bearer ") or not _TOKEN.fullmatch(values[0][7:]):
            raise HTTPException(401)
        candidate = sha256(values[0][7:].encode("ascii")).digest()
        actor = None
        for key,bound in registry.items():
            if compare_digest(key,candidate):
                actor = bound
        if actor is None:
            raise HTTPException(401)
        return actor

    def role(required):
        def check(actor: Actor = Depends(auth)):
            if actor.role is not required: raise HTTPException(403)
            return actor
        return check
    owner = role(Role.OWNER)
    agent = role(Role.AGENT)

    @app.exception_handler(RequestValidationError)
    async def invalid(_r, _e):
        return _error("invalid_request",422)

    @app.exception_handler(HTTPException)
    async def rejected(_r, exc):
        return _error({401:"authentication_required",403:"capture_denied",404:"not_available",
                       503:"capture_unavailable"}.get(exc.status_code,"invalid_request"),
                      exc.status_code,authenticate=exc.status_code==401)

    @app.get(PREFIX+"/events/{correlation}")
    def status(correlation: Identifier, actor: Actor = Depends(owner)):
        return _state(_invoke(coordinator.status,actor,correlation))

    @app.post(PREFIX+"/events/{correlation}/resolve")
    def resolve(correlation: Identifier, b: ResolveBody, actor: Actor = Depends(agent)):
        h = _invoke(coordinator.resolve_doorbell,actor,correlation,sealed_revision=b.sealed_revision)
        return {"synthetic_only":True,**asdict(h)}

    @app.post(PREFIX+"/events/{correlation}/ack")
    def acknowledge(correlation: Identifier,b:SealBody,actor:Actor=Depends(agent)):
        return _state(_invoke(coordinator.acknowledge,actor,correlation,**b.model_dump()))

    @app.post(PREFIX+"/events/{correlation}/claim")
    def claim(correlation: Identifier,b:SealBody,actor:Actor=Depends(agent)):
        return _state(_invoke(coordinator.claim,actor,correlation,**b.model_dump()))

    @app.post(PREFIX+"/events/{correlation}/manifest")
    def manifest(correlation: Identifier,b:SealBody,actor:Actor=Depends(agent)):
        raw = _invoke(coordinator.read_manifest,actor,correlation,**b.model_dump())
        return Response(raw,media_type="application/json")

    @app.post(PREFIX+"/events/{correlation}/originals/{item_id}/read")
    def original(correlation: Identifier,item_id:Identifier,b:RangeBody,actor:Actor=Depends(agent)):
        raw = _invoke(coordinator.read_media,actor,correlation,item_id=item_id,**b.model_dump())
        return Response(raw,media_type="application/octet-stream")

    @app.post(PREFIX+"/events/{correlation}/returns")
    def result(correlation:Identifier,b:ReturnBody,actor:Actor=Depends(agent)):
        update = _invoke(b.update)
        return _state(_invoke(coordinator.return_update,actor,correlation,
                              sealed_revision=b.sealed_revision,sealed_digest=b.sealed_digest,update=update))

    @app.get(PREFIX+"/history")
    def history(actor:Actor=Depends(owner)):
        return {"synthetic_only":True,"meetings":[asdict(r) for r in _invoke(coordinator.history,actor)]}

    @app.get(PREFIX+"/meetings/{meeting_id}/results/{revision}")
    def read_result(meeting_id:Identifier,revision:Annotated[str,Field(pattern=r"^[1-9][0-9]{0,2}$")],actor:Actor=Depends(owner)):
        revision = int(revision)
        if revision > MAX_REVISION: raise HTTPException(403)
        records = _invoke(coordinator.owner_results,actor,meeting_id)
        for r in records:
            if r.result_revision == revision:
                result = asdict(r)
                result["payload"] = json.loads(r.payload.raw())
                return {"synthetic_only":True,"result":result}
        raise HTTPException(403)

    @app.post(PREFIX+"/events/{correlation}/review")
    def review(correlation:Identifier,b:ReviewBody,actor:Actor=Depends(owner)):
        return _state(_invoke(coordinator.review_complete,actor,correlation,**b.model_dump()))

    def owner_envelope(data):
        return {"contract":"meetkit-owner-v1","synthetic_only":True,
                "hosted_identity_verified":False,"external_delivery":"disabled",
                "connection_observation":"synthetic_local_only",**data}

    @app.get(OWNER_PREFIX+"/settings")
    def owner_settings(actor:Actor=Depends(owner)):
        return owner_envelope(_invoke(coordinator.owner_settings,actor))

    @app.post(OWNER_PREFIX+"/settings/default")
    def owner_default(b:DefaultBody,actor:Actor=Depends(owner)):
        return owner_envelope(_invoke(coordinator.owner_set_default,actor,**b.model_dump()))

    @app.get(OWNER_PREFIX+"/meetings/{meeting_id}/route")
    def owner_route(meeting_id:Identifier,actor:Actor=Depends(owner)):
        return owner_envelope(_invoke(coordinator.owner_route_status,actor,meeting_id))

    @app.get(OWNER_PREFIX+"/history")
    def owner_history_v1(actor:Actor=Depends(owner)):
        return owner_envelope({"meetings":[asdict(r) for r in _invoke(coordinator.history,actor)]})

    @app.get(OWNER_PREFIX+"/meetings/{meeting_id}/results/{revision}")
    def owner_result_v1(meeting_id:Identifier,revision:Annotated[str,Field(pattern=r"^[1-9][0-9]{0,2}$")],actor:Actor=Depends(owner)):
        return owner_envelope({"result":read_result(meeting_id,revision,actor)["result"]})

    @app.post(OWNER_PREFIX+"/meetings/{meeting_id}/prepare-transcript")
    def owner_prepare_transcript(meeting_id:Identifier,b:PrepareTranscriptBody,actor:Actor=Depends(owner)):
        ref=_invoke(TranscriptRef,**b.transcript.model_dump())
        d,scopes,ids=_invoke(coordinator.owner_prepare_transcript,actor,meeting_id,
                config_id=b.config_id,expected_revision=b.expected_revision,transcript=ref,
                photo_ids=tuple(b.photo_ids),note_ids=tuple(b.note_ids),confirmed=b.confirmed,
                finish_command_id=b.finish_command_id)
        return owner_envelope({"doorbell":asdict(d),"scopes":scopes,"item_ids":ids,
                               "transcript":asdict(ref),"delivery":"disabled"})

    @app.get(OWNER_PREFIX+"/events/{correlation}")
    def owner_event_v1(correlation:Identifier,actor:Actor=Depends(owner)):
        return owner_envelope({"status":_state(_invoke(coordinator.status,actor,correlation))})

    @app.post(OWNER_PREFIX+"/events/{correlation}/cancel-transcript")
    def owner_cancel_transcript(correlation:Identifier,b:CancelTranscriptBody,actor:Actor=Depends(owner)):
        return owner_envelope({"status":_state(_invoke(coordinator.owner_cancel_transcript,actor,correlation,**b.model_dump()))})

    # Actual enrolment, connection verification, trusted native import and
    # real device consent remain unqualified. No external action or recovery
    # endpoint; synthetic explicit owner prepare/cancel only.
    return app
