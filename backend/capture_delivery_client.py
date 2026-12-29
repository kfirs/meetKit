"""Disabled synthetic agent delivery client over reviewed local MCP.

No outbox writes, new grants, external wake, provider or background retries.
Owner's canonical ready outbox and return history are the durable authorities.
Only explicitly supplied exact selected source plan and return intent are used.
"""
from dataclasses import asdict, dataclass, field
from base64 import b64decode
from hashlib import sha256

from mcp import ClientSession

from . import event_journal as j
from .capture_handoff import Doorbell, ReturnKind, ReturnUpdate, FailureCode, capture_selection_digest
from .capture_ready import CAPTURE_SCOPES, KIND_SCOPE, MAX_ITEMS
from .capture_returns import InsightsPayload, MAX_REVISION
from .capture_transcript import TranscriptRef
from .capture_mcp import MAX_MCP_CHUNK


MAX_CLIENT_ORIGINALS = 8 * 1024**2  # synthetic bounded memory fixture only


class DeliveryDenied(ValueError):
    """Redacted local denial; never reports a successful external delivery."""


def _denied():
    raise DeliveryDenied("capture_delivery_denied")


def _digest(value):
    if type(value) is not str or len(value)!=64 or any(c not in "0123456789abcdef" for c in value):
        _denied()


def _ids(values):
    if type(values) is not tuple or not values or len(values)>MAX_ITEMS or tuple(sorted(set(values)))!=values:
        _denied()
    for v in values:j.uid(v)


@dataclass(frozen=True)
class DeliveryPlan:
    """Trusted synthetic owner-configured selection; not a credential/grant.

    This exact plan is a local client's ceiling; actual authorization remains
    with the MCP/ASGI coordinator and existing canonical durable outbox.
    """
    doorbell: Doorbell
    sealed_digest: str
    scopes: tuple[str,...]
    item_ids: tuple[str,...]
    transcript: TranscriptRef | None = None

    def __post_init__(self):
        try:
            if not isinstance(self.doorbell,Doorbell) or self.doorbell.event!="capture.ready":_denied()
            j.uid(self.doorbell.meeting_id);j.uid(self.doorbell.correlation_id)
            j.number(self.doorbell.sealed_revision,j.MAX_EVENTS,minimum=1);_digest(self.sealed_digest)
            _ids(self.item_ids)
            if ("capture_transcript" in self.scopes)!=(self.transcript is not None):_denied()
            if self.transcript and (self.transcript.version_id not in self.item_ids or (self.transcript.sealed_revision,self.transcript.sealed_digest)!=(self.doorbell.sealed_revision,self.sealed_digest)):_denied()
            if (type(self.scopes) is not tuple or tuple(sorted(set(self.scopes)))!=self.scopes or
                "capture_manifest" not in self.scopes or not set(self.scopes)<=CAPTURE_SCOPES):_denied()
        except Exception:raise DeliveryDenied("capture_delivery_denied") from None

    def identity(self):
        return {"meeting_id":self.doorbell.meeting_id,"correlation_id":self.doorbell.correlation_id,
                "sealed_revision":self.doorbell.sealed_revision}

    def sealed(self):
        return {**self.identity(),"sealed_digest":self.sealed_digest}


@dataclass(frozen=True)
class Original:
    item_id: str
    digest: str
    content: bytes = field(repr=False)


@dataclass(frozen=True)
class ReceivedCapture:
    meeting_id: str
    correlation_id: str
    manifest: dict = field(repr=False)
    originals: tuple[Original,...] = field(repr=False)


@dataclass(frozen=True)
class ReturnIntent:
    """Exact caller-supplied immutable update, including stable result ID.

    No local result/body persistence duplication. For explicit retry of an
    uncertain receipt the caller must retain the same intent; never synthesize
    or reassign a result. Confirmed owner history remains authoritative.
    """
    plan: DeliveryPlan
    update: ReturnUpdate = field(repr=False)

    def __post_init__(self):
        try:
            u=self.update
            if not isinstance(self.plan,DeliveryPlan) or not isinstance(u,ReturnUpdate) or not isinstance(u.kind,ReturnKind):
                _denied()
            if type(u.sequence) is not int or not 1<=u.sequence<=MAX_REVISION:_denied()
            ids=u.processed_item_ids
            if type(ids) is not tuple or tuple(sorted(set(ids)))!=ids or not set(ids)<=set(self.plan.item_ids):_denied()
            if u.payload is not None:
                if (not isinstance(u.payload,InsightsPayload) or u.result_digest!=u.payload.digest or
                    any(not set(e.evidence_ids)<=set(ids) for e in u.payload.entries)):_denied()
                j.uid(u.result_id);_digest(u.result_digest)
            elif u.result_id is not None or u.result_digest is not None:_denied()
            if u.kind is ReturnKind.COMPLETE and (ids!=self.plan.item_ids or u.payload is None):_denied()
            if u.kind is ReturnKind.FAILED:
                if not isinstance(u.failure_code,FailureCode) or u.payload is not None:_denied()
            elif u.failure_code is not None:_denied()
        except Exception:raise DeliveryDenied("capture_delivery_denied") from None

    def wire(self):
        u=self.update
        return {**self.plan.sealed(),"sequence":u.sequence,"kind":u.kind.value,
                "processed_item_ids":list(u.processed_item_ids),"result_id":u.result_id,
                "result_digest":u.result_digest,"failure_code":u.failure_code.value if u.failure_code else None,
                "payload":None if u.payload is None else asdict(u.payload)}


class LocalCaptureDeliveryClient:
    """Existing MCP ClientSession only; explicitly enabled by synthetic harness.

    Each call checks actual MCP/ASGI identity and durable grant. Never launches
    a session, starts recording, creates a grant, picks another agent, caches
    provider content on disk, or sends notification. Caller owns the session.
    """
    def __init__(self, session:ClientSession, plan:DeliveryPlan, *, enabled:bool=False):
        if not isinstance(session,ClientSession) or not isinstance(plan,DeliveryPlan) or enabled is not True:
            _denied()
        self._session=session;self._plan=plan;self._resolved=False

    @property
    def plan(self):return self._plan

    async def _call(self,name,body):
        try:
            result=await self._session.call_tool(name,arguments=body)
            if result.isError or type(result.structuredContent) is not dict:_denied()
            return result.structuredContent
        except Exception:
            # No automatic resend: a lost callback can already be committed.
            raise DeliveryDenied("capture_delivery_uncertain_or_denied") from None

    def _receipt(self,data):
        if data.get("synthetic_only") is not True or data.get("doorbell")!=asdict(self.plan.doorbell):
            _denied()
        return data

    async def resolve(self):
        data=self._receipt(await self._call("resolve_capture",self.plan.identity()))
        expected=capture_selection_digest(self.plan.doorbell,self.plan.sealed_digest,self.plan.scopes,self.plan.item_ids,self.plan.transcript)
        if (data.get("sealed_digest")!=self.plan.sealed_digest or tuple(data.get("scopes",()))!=self.plan.scopes or
                data.get("selection_digest")!=expected):
            _denied()
        self._resolved=True
        return data

    async def receive_selected(self,*,owner_selected:bool=False):
        """One explicit local intake. Repeated invocation uses same exact plan."""
        if owner_selected is not True:_denied()
        await self.resolve()
        ack=self._receipt(await self._call("acknowledge_capture",self.plan.sealed()))
        if ack.get("acknowledged") is not True:_denied()
        claim=self._receipt(await self._call("claim_capture",self.plan.sealed()))
        if claim.get("claimed") is not True:_denied()
        manifest=await self._call("read_capture_manifest",self.plan.sealed())
        if (manifest.get("meeting_id"),manifest.get("sealed_revision"),manifest.get("sealed_digest"))!=(
            self.plan.doorbell.meeting_id,self.plan.doorbell.sealed_revision,self.plan.sealed_digest):_denied()
        items=manifest.get("items")
        if type(items) is not list or len(items)!=len(self.plan.item_ids):_denied()
        checked={};total=0
        try:
            for e in items:
                if type(e) is not dict:_denied()
                iid=e["item_id"];kind=e["kind"]
                if iid in checked or iid not in self.plan.item_ids or KIND_SCOPE.get(kind) not in self.plan.scopes:_denied()
                checked[iid]=e
                if kind in ("audio","photo"):
                    n=e["size_bytes"];_digest(e["sha256"])
                    if type(n) is not int or not 1<=n<=MAX_CLIENT_ORIGINALS:_denied()
                    total+=n
                elif kind=="transcript" and (not self.plan.transcript or e.get("payload_digest")!=self.plan.transcript.payload_digest or iid!=self.plan.transcript.version_id):_denied()
                elif "text" not in e or type(e["text"]) is not str:_denied()
            if set(checked)!=set(self.plan.item_ids) or total>MAX_CLIENT_ORIGINALS:_denied()
        except Exception:raise DeliveryDenied("capture_delivery_denied") from None
        originals=[]
        for iid,e in checked.items():
            if e["kind"] not in ("audio","photo"):continue
            raw=bytearray();n=e["size_bytes"]
            while len(raw)<n:
                offset=len(raw);limit=min(MAX_MCP_CHUNK,n-offset)
                r=await self._call("read_capture_original",{**self.plan.sealed(),"item_id":iid,"offset":offset,"limit":limit})
                try:
                    if (r.get("synthetic_only") is not True or r.get("correlation_id")!=self.plan.doorbell.correlation_id or
                        r.get("item_id")!=iid or type(r.get("offset")) is not int or r["offset"]!=offset or
                        type(r.get("length")) is not int or r["length"]!=limit or
                        type(r.get("data_base64")) is not str or len(r["data_base64"])>4*((limit+2)//3)):_denied()
                    data=b64decode(r["data_base64"],validate=True)
                    if len(data)!=limit:_denied()
                    raw.extend(data)
                except Exception:raise DeliveryDenied("capture_delivery_denied") from None
            digest=sha256(raw).hexdigest()
            if digest!=e["sha256"]:_denied()
            originals.append(Original(iid,digest,bytes(raw)))
        return ReceivedCapture(self.plan.doorbell.meeting_id,self.plan.doorbell.correlation_id,manifest,tuple(originals))

    async def return_selected(self,intent:ReturnIntent,*,send_confirmed:bool=False):
        """Manual exact callback or same-intent retry. No automatic reconciliation.

        Re-resolve on fresh connection, do not re-claim/re-download content.
        A failed-terminal session can only exact-retry in its already-resolved
        connection via existing MCP; no fictitious recovery of that binding.
        """
        if send_confirmed is not True or not isinstance(intent,ReturnIntent) or intent.plan!=self.plan:_denied()
        # Resolve is deliberate for a fresh client. COMPLETE remains resolveable;
        # ambiguous claimed coordinator restart must be reconciled locally.
        if not self._resolved:await self.resolve()
        r=self._receipt(await self._call("return_capture_insights",intent.wire()))
        latest=r.get("latest_return")
        if type(latest) is not dict:_denied()
        u=intent.update
        if (latest.get("sequence"),latest.get("kind"),latest.get("result_id"),latest.get("result_digest"),latest.get("failure_code"))!=(
                u.sequence,u.kind.value,u.result_id,u.result_digest,u.failure_code.value if u.failure_code else None) or r.get("phase")!=u.kind.value:_denied()
        return r
