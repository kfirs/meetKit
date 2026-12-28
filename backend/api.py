"""Private local reference API. Run one worker; use TLS and production storage before hosted use."""
from __future__ import annotations
import hashlib, hmac, json, os, tempfile, threading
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
LOCK = threading.RLock()
app = FastAPI(title="inPersonMeetKit private transport", docs_url=None, redoc_url=None, openapi_url=None)
def utc_now(): return datetime.now(timezone.utc).isoformat()
def root():
    p = Path(os.environ.get("MEETKIT_STORE", "./private-data")).resolve()
    p.mkdir(parents=True, exist_ok=True, mode=0o700)
    return p
def meeting(mid: UUID): return root() / str(mid)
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
def reader(mid: UUID, authorization: str | None = Header(None)):
    candidate=auth_hash(authorization)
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
def grant_default_agent(mid: UUID):
    # Optional pre-approved single recipient: only finished consented upload sessions.
    key=os.environ.get("MEETKIT_DEFAULT_AGENT_SHA256")
    if not key: return
    if len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
        raise HTTPException(503,"agent grant configuration invalid")
    grants=load_grants(); ids=grants.setdefault(key,[])
    if str(mid) not in ids:
        ids.append(str(mid)); atomic_json(grant_path(),grants)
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
    with LOCK:
        if (p/"manifest.json").exists():
            if manifest(m.meeting_id)!=payload: raise HTTPException(409,"manifest conflict")
            if not (p/"state.json").exists():
                atomic_json(p/"state.json",{"state":"uploading","updated_at":utc_now()})
            return {"meeting_id":str(m.meeting_id),"state":state(m.meeting_id)["state"]}
        atomic_json(p/"manifest.json",payload)
        atomic_json(p/"state.json",{"state":"uploading","updated_at":utc_now()})
    from fastapi.responses import JSONResponse
    return JSONResponse({"meeting_id":str(m.meeting_id),"state":"uploading"},status_code=201)

@app.put("/v1/meetings/{mid}/items/{iid}",dependencies=[Depends(writer)])
async def upload(mid: UUID, iid: UUID, request: Request):
    expected=item_info(mid,iid)
    target=objpath(mid,iid)
    if request.headers.get("content-type","").split(";")[0].strip().lower()!=expected["mime"]:
        raise HTTPException(415,"media type mismatch")
    if exact_blob(target,expected): return {"stored":True,"idempotent":True}
    if state(mid)["state"]!="uploading": raise HTTPException(409,"meeting closed")
    target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,tmp=tempfile.mkstemp(dir=target.parent)
    digest=hashlib.sha256(); length=0
    try:
        with os.fdopen(fd,"wb") as f:
            async for chunk in request.stream():
                length+=len(chunk)
                if length>expected["size_bytes"]: raise HTTPException(413,"size mismatch")
                digest.update(chunk); f.write(chunk)
            f.flush(); os.fsync(f.fileno())
        if length!=expected["size_bytes"] or not hmac.compare_digest(digest.hexdigest(),expected["sha256"]):
            raise HTTPException(422,"integrity mismatch")
        with LOCK:
            if state(mid)["state"]!="uploading":
                if exact_blob(target,expected): return {"stored":True,"idempotent":True}
                raise HTTPException(409,"meeting closed")
            os.replace(tmp,target)
        return {"stored":True,"idempotent":False}
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

@app.post("/v1/meetings/{mid}/complete",dependencies=[Depends(writer)])
def complete(mid: UUID):
    with LOCK:
        current=state(mid)
        if current["state"]=="uploading":
            missing=[x["id"] for x in manifest(mid)["items"] if x["kind"] in MEDIA_KINDS and not exact_blob(objpath(mid,UUID(x["id"])),x)]
            if missing: raise HTTPException(409,{"missing":missing})
            grant_default_agent(mid)
            current={"state":"queued","updated_at":utc_now()}
            atomic_json(meeting(mid)/"state.json",current)
        return {"meeting_id":str(mid),"state":current["state"]}

@app.get("/v1/meetings/{mid}", dependencies=[Depends(reader)])
def get_meeting(mid: UUID):
    st=state(mid)
    if st["state"]=="uploading": raise HTTPException(409,"not ready")
    return {"manifest":manifest(mid),"status":st}

@app.get("/v1/meetings/{mid}/report", dependencies=[Depends(reader)])
def get_report(mid: UUID):
    if state(mid)["state"]!="ready": raise HTTPException(409,"report not ready")
    return load(meeting(mid)/"report.json")

@app.get("/v1/meetings/{mid}/items/{iid}", dependencies=[Depends(reader)])
def get_item(mid: UUID,iid: UUID):
    if state(mid)["state"]=="uploading": raise HTTPException(409,"not ready")
    info=item_info(mid,iid); p=objpath(mid,iid)
    if not p.is_file(): raise HTTPException(404,"not found")
    return FileResponse(p,media_type=info["mime"],filename=info["filename"])

@app.delete("/v1/meetings/{mid}",dependencies=[Depends(writer)])
def delete_meeting(mid: UUID):
    # Owner's deliberate DELETE is distinct from automatic delivery.
    import shutil
    with LOCK:
        p=meeting(mid)
        if not p.exists(): raise HTTPException(404,"not found")
        if state(mid)["state"]=="processing": raise HTTPException(409,"processing")
        shutil.rmtree(p)
        grants=load_grants()
        if any(str(mid) in ids for ids in grants.values()):
            for hashed,ids in list(grants.items()):
                grants[hashed]=[i for i in ids if i!=str(mid)]
            atomic_json(grant_path(),grants)
    return {"deleted":True}
