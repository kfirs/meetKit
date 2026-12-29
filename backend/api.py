"""Private local reference API. Run one worker; use TLS and production storage before hosted use."""
from __future__ import annotations
import hashlib, hmac, json, os, tempfile, fcntl
from starlette.concurrency import run_in_threadpool
from .storage import exclusive, file_signature
from .media import validate_media, InvalidMedia, MediaUnavailable
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID
from fastapi import FastAPI, HTTPException, Request, Depends, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_MEDIA = 1024 * 1024 * 1024
MAX_MEETING = 4 * 1024 * 1024 * 1024
MEDIA_KINDS = {"audio", "photo"}
MEDIA_TYPES = {
    "audio": {"audio/mp4", "audio/mpeg", "audio/wav", "audio/webm", "audio/aac", "audio/x-m4a", "audio/mp4a-latm"},
    "photo": {"image/jpeg", "image/png", "image/webp"},
}
app = FastAPI(title="inPersonMeetKit private transport", docs_url=None, redoc_url=None, openapi_url=None)
def utc_now(): return datetime.now(timezone.utc).isoformat()
def root():
    p = Path(os.environ.get("MEETKIT_STORE", "./private-data")).resolve()
    p.mkdir(parents=True, exist_ok=True, mode=0o700)
    return p
def meeting(mid: UUID): return root() / str(mid)
def metadata_lock(mid): return exclusive(root(), str(mid) + ".meta")
def job_lease(mid): return exclusive(root(), str(mid) + ".job", blocking=False)
def tombstone(mid): return root() / ".deleted" / str(mid)
def require_live(mid):
    if tombstone(mid).exists(): raise HTTPException(410, "meeting deleted")
def load(path: Path):
    try: return json.loads(path.read_text())
    except FileNotFoundError: raise HTTPException(404, "not found")
def atomic_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, sort_keys=True)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
        directory_fd=os.open(path.parent,os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory_fd)
        finally: os.close(directory_fd)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def token_hash(token: str): return hashlib.sha256(token.encode()).hexdigest()
def auth_hash(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer ") or len(authorization)>4096:
        raise HTTPException(401, "authentication required", headers={"WWW-Authenticate":"Bearer"})
    return token_hash(authorization[7:])
def writer(authorization: str | None = Header(None)):
    expected = os.environ.get("MEETKIT_WRITER_SHA256", "")
    if len(expected)!=64 or not hmac.compare_digest(auth_hash(authorization), expected):
        raise HTTPException(403,"access denied")
def reader(authorization: str | None = Header(None)):
    return auth_hash(authorization)
def require_reader(mid, candidate):
    with exclusive(root(), "grants"):
        grants=load_grants()
    for hashed, scope in grants.items():
        if hmac.compare_digest(candidate, hashed) and str(mid) in scope:
            return
    raise HTTPException(403,"access denied")
def grant_path():
    return Path(os.environ.get("MEETKIT_READER_GRANTS", str(root() / "reader-grants.json")))
def load_grants():
    p=grant_path()
    if not p.exists(): return {}
    return json.loads(p.read_text())
def snapshot_route():
    # First completion attempt establishes the exact intended agent and
    # notification configuration before any grant is written.
    settings=dict(os.environ)
    key=settings.get("MEETKIT_DEFAULT_AGENT_SHA256")
    if key and (len(key)!=64 or any(c not in "0123456789abcdef" for c in key)):
        raise HTTPException(503,"agent grant configuration invalid")
    return {"agent_sha256":key or None,"binding":route_binding_for(key,settings),"phase":"reserved"}

def grant_intended_agent(mid: UUID, intent, *, may_write):
    key=intent["agent_sha256"]
    if key and (len(key)!=64 or any(c not in "0123456789abcdef" for c in key)):
        raise HTTPException(503,"agent grant intent invalid")
    with exclusive(root(), "grants"):
        grants=load_grants()
        if any(str(mid) in ids and hashed!=key for hashed,ids in grants.items()):
            raise HTTPException(409,"conflicting agent grant")
        if not key: return
        ids=grants.setdefault(key,[])
        if str(mid) not in ids:
            if not may_write:
                # Grant application might have happened and been revoked.
                # Never resurrect a missing grant after an ambiguous crash.
                raise HTTPException(409,"agent grant reconciliation required")
            ids.append(str(mid)); atomic_json(grant_path(),grants)

def route_binding_for(key, settings):
    if not key: return None
    return token_hash(json.dumps([key,settings.get("MEETKIT_NOTIFY_EMAIL",""),
                                  settings.get("MEETKIT_NOTIFY_FROM",""),settings.get("MEETKIT_SMTP_HOST",""),
                                  settings.get("MEETKIT_SMTP_PORT","465")],separators=(",",":")))
def notification_binding():
    # No recipient address or credential is included in API responses/events.
    return route_binding_for(os.environ.get("MEETKIT_DEFAULT_AGENT_SHA256"),os.environ)
def public_state(st): return {k:v for k,v in st.items() if k not in {"claim","route_binding","route_intent"}}
def no_cache(response):
    response.headers["Cache-Control"]="private, no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    return response
@app.middleware("http")
async def private_responses(request, call_next):
    return no_cache(await call_next(request))

class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    kind: Literal["audio","photo","note","break","highlight"]
    captured_at: datetime
    filename: str | None = Field(default=None,max_length=180)
    mime: str | None = None
    sha256: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    size_bytes: int | None = Field(default=None,ge=1,le=MAX_MEDIA)
    text: str | None = Field(default=None,max_length=4000)
    @model_validator(mode="after")
    def check_media(self):
        if self.captured_at.utcoffset() is None: raise ValueError("timestamp must include timezone")
        if self.kind in MEDIA_KINDS:
            if not all((self.filename,self.mime,self.sha256,self.size_bytes)): raise ValueError("media details required")
            if "/" in self.filename or "\\" in self.filename or self.filename in {".",".."}:
                raise ValueError("invalid filename")
            if self.mime not in MEDIA_TYPES[self.kind]: raise ValueError("unsupported media type")
        elif any(x is not None for x in (self.filename,self.mime,self.sha256,self.size_bytes)):
            raise ValueError("non-media item must not include files")
        return self

class Manifest(BaseModel):
    model_config=ConfigDict(extra="forbid")
    meeting_id: UUID
    title: str = Field(min_length=1,max_length=240)
    started_at: datetime
    ended_at: datetime
    consent: Literal[True]
    items: list[Item] = Field(max_length=1000)
    @model_validator(mode="after")
    def check(self):
        if self.started_at.utcoffset() is None or self.ended_at.utcoffset() is None:
            raise ValueError("timestamps must include timezone")
        if self.ended_at < self.started_at: raise ValueError("end precedes start")
        if len({x.id for x in self.items})!=len(self.items): raise ValueError("duplicate item")
        if any(x.captured_at<self.started_at or x.captured_at>self.ended_at for x in self.items):
            raise ValueError("item outside meeting")
        if sum(x.size_bytes or 0 for x in self.items)>MAX_MEETING: raise ValueError("meeting too large")
        return self
def state(mid: UUID): return load(meeting(mid)/"state.json")
def manifest(mid: UUID): return load(meeting(mid)/"manifest.json")
def item_info(mid: UUID, iid: UUID):
    for x in manifest(mid)["items"]:
        if x["id"]==str(iid) and x["kind"] in MEDIA_KINDS: return x
    raise HTTPException(404,"not found")
def objpath(mid: UUID,iid: UUID): return meeting(mid)/"objects"/str(iid)
def exact_blob(path: Path, expected: dict):
    if not path.is_file() or path.stat().st_size != expected["size_bytes"]: return False
    with path.open("rb") as f: return hmac.compare_digest(hashlib.file_digest(f,"sha256").hexdigest(),expected["sha256"])

@app.get("/health")
def health(): return {"status":"ok"}
@app.post("/v1/meetings", dependencies=[Depends(writer)])
def create(m: Manifest):
    payload=m.model_dump(mode="json")
    p=meeting(m.meeting_id)
    with metadata_lock(m.meeting_id):
        require_live(m.meeting_id)
        if (p/"manifest.json").exists():
            if manifest(m.meeting_id)!=payload: raise HTTPException(409,"manifest conflict")
            if not (p/"state.json").exists():
                atomic_json(p/"state.json",{"state":"uploading","updated_at":utc_now()})
            return {"meeting_id":str(m.meeting_id),"state":state(m.meeting_id)["state"]}
        atomic_json(p/"manifest.json",payload)
        atomic_json(p/"state.json",{"state":"uploading","updated_at":utc_now()})
    from fastapi.responses import JSONResponse
    return JSONResponse({"meeting_id":str(m.meeting_id),"state":"uploading"},status_code=201)

def receipt_path(mid, iid): return meeting(mid) / "verified" / str(iid)

def validated_blob(mid, iid, expected):
    target=objpath(mid,iid)
    sig=file_signature(target)
    if sig is None or sig[2] != expected["size_bytes"]: return False
    try: receipt=load(receipt_path(mid,iid))
    except HTTPException: return False
    return receipt == {"signature":sig, "sha256":expected["sha256"], "mime":expected["mime"], "validation_version":1}

def write_receipt(mid,iid,expected):
    atomic_json(receipt_path(mid,iid),{"signature":file_signature(objpath(mid,iid)),
                "sha256":expected["sha256"],"mime":expected["mime"],"validation_version":1})

def verify_format(path, mime):
    try: validate_media(path,mime)
    except InvalidMedia: raise HTTPException(415,"invalid media contents")
    except MediaUnavailable: raise HTTPException(503,"media validator unavailable")

def prepare_upload(mid,iid,mime):
    with metadata_lock(mid):
        require_live(mid)
        expected=item_info(mid,iid)
        if mime!=expected["mime"]: raise HTTPException(415,"media type mismatch")
        if validated_blob(mid,iid,expected): return expected,True
        if state(mid)["state"]!="uploading": raise HTTPException(409,"meeting closed")
    return expected,False

def finalize_upload(mid,iid,expected,tmp):
    with metadata_lock(mid):
        require_live(mid)
        if validated_blob(mid,iid,expected): return True
        if state(mid)["state"]!="uploading": raise HTTPException(409,"meeting closed")
        target=objpath(mid,iid)
        target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        os.replace(tmp,target)
        directory_fd=os.open(target.parent,os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory_fd)
        finally: os.close(directory_fd)
        write_receipt(mid,iid,expected)
        return False

def staging_directory(mid): return root()/".uploads"/str(mid)
def cleanup_staging(mid):
    # Reclaim abandoned staging files only. Each active upload owns a kernel
    # lock on its temporary inode until validation/commit completes.
    directory=staging_directory(mid)
    if not directory.exists(): return
    for path in directory.iterdir():
        try: fd=os.open(path,os.O_RDONLY)
        except FileNotFoundError: continue
        try:
            try: fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: continue
            path.unlink(missing_ok=True)
        finally: os.close(fd)

def staging_file(mid):
    # Never create paths for a tombstoned meeting, including the staging area.
    with metadata_lock(mid):
        require_live(mid)
        directory=staging_directory(mid)
        directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        cleanup_staging(mid)
        fd,tmp=tempfile.mkstemp(dir=directory)
        fcntl.flock(fd,fcntl.LOCK_EX)
        return fd,tmp

@app.put("/v1/meetings/{mid}/items/{iid}",dependencies=[Depends(writer)])
async def upload(mid: UUID, iid: UUID, request: Request):
    mime=request.headers.get("content-type","").split(";")[0].strip().lower()
    expected,already=await run_in_threadpool(prepare_upload,mid,iid,mime)
    if already: return {"stored":True,"idempotent":True}
    fd,tmp=await run_in_threadpool(staging_file,mid)
    digest=hashlib.sha256(); length=0
    def persist(f,chunk):
        digest.update(chunk); f.write(chunk)
    def sync(f):
        f.flush(); os.fsync(f.fileno())
    try:
        with os.fdopen(os.dup(fd),"wb") as f:
            async for chunk in request.stream():
                length+=len(chunk)
                if length>expected["size_bytes"]: raise HTTPException(413,"size mismatch")
                await run_in_threadpool(persist,f,chunk)
            await run_in_threadpool(sync,f)
        if length!=expected["size_bytes"] or not hmac.compare_digest(digest.hexdigest(),expected["sha256"]):
            raise HTTPException(422,"integrity mismatch")
        try:
            await run_in_threadpool(verify_format,Path(tmp),mime)
        except HTTPException:
            # Deletion may have unlinked an open staging inode mid-stream.
            # Report deletion rather than a misleading media failure.
            await run_in_threadpool(require_live,mid)
            raise
        already=await run_in_threadpool(finalize_upload,mid,iid,expected,tmp)
        return {"stored":True,"idempotent":already}
    finally:
        Path(tmp).unlink(missing_ok=True)
        os.close(fd)

def verify_unreceipted(mid, expected, *, claim=None):
    # Recover a valid object left by prior software or a crash between atomic
    # replacement and the receipt write. Hash/probe without metadata lock.
    iid=UUID(expected["id"]); path=objpath(mid,iid)
    sig=file_signature(path)
    if sig is None or sig[2]!=expected["size_bytes"]: return False
    try:
        if not exact_blob(path,expected): return False
        verify_format(path,expected["mime"])
    except FileNotFoundError: return False
    except HTTPException as exc:
        if exc.status_code==503: raise
        return False
    with metadata_lock(mid):
        require_live(mid)
        st=state(mid)
        permitted=(st["state"]=="uploading" if claim is None else
                   st["state"]=="processing" and st.get("claim")==claim)
        if permitted and file_signature(path)==sig:
            write_receipt(mid,iid,expected)
            return True
    return False

def verify_processing_media(mid, media, claim):
    # Called with job lease held, before invoking any model. A legacy queued
    # meeting must satisfy the same actual-media gates as a new upload.
    with metadata_lock(mid):
        require_live(mid)
        st=state(mid)
        if st["state"]!="processing" or st.get("claim")!=claim:
            raise HTTPException(409,"processing claim changed")
        legacy=[x for x in media if not validated_blob(mid,UUID(x["id"]),x)]
    for x in legacy: verify_unreceipted(mid,x,claim=claim)
    with metadata_lock(mid):
        require_live(mid)
        st=state(mid)
        if st["state"]!="processing" or st.get("claim")!=claim:
            raise HTTPException(409,"processing claim changed")
        if any(not validated_blob(mid,UUID(x["id"]),x) for x in media):
            raise HTTPException(415,"unverified processing media")

@app.post("/v1/meetings/{mid}/complete",dependencies=[Depends(writer)])
def complete(mid: UUID):
    with metadata_lock(mid):
        require_live(mid)
        current=state(mid)
        if current["state"]!="uploading":
            return {"meeting_id":str(mid),"state":current["state"]}
        media=[x for x in manifest(mid)["items"] if x["kind"] in MEDIA_KINDS]
        legacy=[x for x in media if not validated_blob(mid,UUID(x["id"]),x)]
    for x in legacy: verify_unreceipted(mid,x)
    with metadata_lock(mid):
        require_live(mid)
        current=state(mid)
        if current["state"]=="uploading":
            missing=[x["id"] for x in media if not validated_blob(mid,UUID(x["id"]),x)]
            if missing: raise HTTPException(409,{"missing":missing})
            if "route_intent" not in current:
                intent=snapshot_route()
                # A crash before the durable intent cannot have granted a
                # recipient. Legacy mismatched grants then fail closed below.
                with exclusive(root(),"grants"):
                    if any(str(mid) in ids for ids in load_grants().values()):
                        raise HTTPException(409,"legacy grant reconciliation required")
                    current={**current,"route_intent":intent,"updated_at":utc_now()}
                    atomic_json(meeting(mid)/"state.json",current)
            else:
                intent=current["route_intent"]
            may_write=intent.get("phase")=="reserved"
            if may_write:
                intent={**intent,"phase":"granting"}
                current={**current,"route_intent":intent,"updated_at":utc_now()}
                atomic_json(meeting(mid)/"state.json",current)
            grant_intended_agent(mid,intent,may_write=may_write)
            current={"state":"queued","updated_at":utc_now(),"route_binding":intent["binding"]}
            atomic_json(meeting(mid)/"state.json",current)
            cleanup_staging(mid)
        return {"meeting_id":str(mid),"state":current["state"]}

@app.get("/v1/meetings/{mid}")
def get_meeting(mid: UUID, candidate=Depends(reader)):
    require_reader(mid,candidate) # deny before creating any per-meeting lock
    with metadata_lock(mid):
        require_reader(mid,candidate)
        require_live(mid)
        st=state(mid)
        if st["state"]=="uploading": raise HTTPException(409,"not ready")
        result={"manifest":manifest(mid),"status":public_state(st)}
        marker=meeting(mid)/"notification.json"
        if marker.exists():
            notification=load(marker)
            result["notification"]={k:notification[k] for k in ("state","event_id","attempts","updated_at") if k in notification}
        return result

@app.get("/v1/meetings/{mid}/report")
def get_report(mid: UUID,candidate=Depends(reader)):
    require_reader(mid,candidate) # deny before creating any per-meeting lock
    with metadata_lock(mid):
        require_reader(mid,candidate)
        require_live(mid)
        if state(mid)["state"]!="ready": raise HTTPException(409,"report not ready")
        return load(meeting(mid)/"report.json")

class PinnedFileResponse(FileResponse):
    def __init__(self,fd,**kwargs):
        self.fd=fd
        super().__init__(f"/proc/self/fd/{fd}",**kwargs)
    async def __call__(self,scope,receive,send):
        try: await super().__call__(scope,receive,send)
        finally: os.close(self.fd)

@app.get("/v1/meetings/{mid}/items/{iid}")
def get_item(mid: UUID,iid: UUID,candidate=Depends(reader)):
    require_reader(mid,candidate) # deny before creating any per-meeting lock
    with metadata_lock(mid):
        require_reader(mid,candidate)
        require_live(mid)
        if state(mid)["state"]=="uploading": raise HTTPException(409,"not ready")
        info=item_info(mid,iid); p=objpath(mid,iid)
        if not p.is_file(): raise HTTPException(404,"not found")
        # Pin the already-authorized inode so concurrent deletion cannot
        # redirect the response. New requests fail once grants are revoked.
        fd=os.open(p,os.O_RDONLY)
        try:
            return PinnedFileResponse(fd,stat_result=os.fstat(fd),
                                      media_type=info["mime"],filename=info["filename"])
        except BaseException:
            os.close(fd); raise

@app.delete("/v1/meetings/{mid}",dependencies=[Depends(writer)])
def delete_meeting(mid: UUID):
    import shutil
    with job_lease(mid) as acquired:
        if not acquired: raise HTTPException(409,"processing or notifying")
        with metadata_lock(mid):
            p=meeting(mid)
            if not p.exists() and not tombstone(mid).exists(): raise HTTPException(404,"not found")
            # Journal deletion first; a crash leaves the UUID closed to new writes.
            atomic_json(tombstone(mid),{"deleted_at":utc_now()})
            with exclusive(root(),"grants"):
                grants=load_grants()
                if any(str(mid) in ids for ids in grants.values()):
                    for hashed,ids in list(grants.items()):
                        grants[hashed]=[i for i in ids if i!=str(mid)]
                    atomic_json(grant_path(),grants)
            if p.exists(): shutil.rmtree(p)
            staging=staging_directory(mid)
            if staging.exists(): shutil.rmtree(staging)
    return {"deleted":True}
