"""Offline, provider-neutral structural validation of meeting intelligence.

Inputs must come from one immutable, authorized meeting projection. The model
supplies proposed summary text and citations, never scope or trusted timing.
Output is reviewable evidence, NOT a semantic accuracy or publication receipt.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from itertools import islice
from dataclasses import asdict, dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Iterable, Mapping

MAX_ITEMS = 1000
MAX_SPANS = 10000
MAX_CLAIMS = 200
MAX_REFS = 64
MAX_SOURCE_CHARS = 500_000
MAX_REPORT_BYTES = 100_000
MAX_OFFSET_MS = 24 * 60 * 60 * 1000
_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
_SPEAKER_LABEL = re.compile(r"(?i)(?:s\d+|speaker[ _-]*[a-z0-9]+|דובר(?:ת)?[ _-]*[a-z0-9א-ת]+|anonymous|unknown speaker)\Z")
_UNKNOWN = {"unknown", "unassigned", "unspecified", "tbd", "n/a", "none", "null",
            "לא ידוע", "לא הוגדר", "טרם נקבע", "אין", "לא צוין"}

class EvidenceValidationError(ValueError):
    """Loggable code only: never include a meeting's text or source ID."""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code

def fail(code: str):
    raise EvidenceValidationError(code)

def identifier(value):
    if not isinstance(value,str) or not _ID.fullmatch(value): fail("invalid_id")
    return value

def text(value, *, maximum=4000):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum: fail("invalid_text")
    try: value.encode("utf-8")
    except UnicodeError: fail("invalid_text")
    return value

def integer(value):
    if type(value) is not int or not 0<=value<=MAX_OFFSET_MS: fail("invalid_timing")
    return value

def milliseconds(value):
    if type(value) not in (int,float) or not 0<=value<=MAX_OFFSET_MS/1000 or not math.isfinite(value):
        fail("invalid_timing")
    result=round(value*1000)
    if not math.isclose(value*1000,result,rel_tol=0,abs_tol=1e-6): fail("invalid_timing")
    return result

def present_keys(obj, required, optional=()):
    if not isinstance(obj,dict) or not set(required)<=obj.keys() or set(obj)-set(required)-set(optional):
        fail("invalid_schema")

def sequence(obj,limit, *, minimum=0):
    if not isinstance(obj,list) or not minimum<=len(obj)<=limit: fail("invalid_list")
    return obj

def aware_time(value):
    if not isinstance(value,str) or len(value)>80: fail("invalid_wall_time")
    try: parsed=datetime.fromisoformat(value)
    except ValueError: fail("invalid_wall_time")
    if parsed.utcoffset() is None: fail("invalid_wall_time")
    return parsed

@dataclass(frozen=True)
class Window:
    """Trusted normalized same-epoch monotonic interval in milliseconds.

    Audio windows must already be mapped to decoded/PTS duration by the
    caller. Moment windows may be points or bounded uncertainty intervals.
    No wall-clock-to-monotonic inference occurs here.
    """
    epoch: str
    start_ms: int
    end_ms: int

    def __post_init__(self):
        identifier(self.epoch);integer(self.start_ms);integer(self.end_ms)
        if self.end_ms<self.start_ms: fail("invalid_timing")

    def overlaps(self, other: Window):
        return self.epoch==other.epoch and self.start_ms<other.end_ms and other.start_ms<self.end_ms

@dataclass(frozen=True)
class Source:
    item_id: str
    source: str
    span_index: int | None
    content: str
    timing: str
    start_ms: int | None = None       # transcript, segment-relative only
    end_ms: int | None = None
    epoch: str | None = None
    event_window: Window | None = None  # trusted non-audio point/interval; never an audio link

    @property
    def key(self): return self.item_id,self.source,self.span_index

@dataclass(frozen=True)
class Catalog:
    sources: Mapping[tuple[str,str,int | None],Source]
    item_sources: Mapping[str,tuple[Source,...]]
    digest: str

def _moment_timing(window, breaks):
    if window is None: return "unknown"
    # A point at pause-start lies in the break; resume/end is exclusive.
    for b in breaks:
        if window.epoch!=b.epoch: continue
        if b.start_ms<=window.start_ms<b.end_ms and window.end_ms<=b.end_ms:
            return "break"
        if window.overlaps(b): return "approximate"
    return "exact" if window.start_ms==window.end_ms else "approximate"

def _windows_nonoverlapping(windows):
    ordered=sorted(windows,key=lambda w:(w.epoch,w.start_ms,w.end_ms))
    for i,w in enumerate(ordered):
        if w.end_ms<=w.start_ms: fail("invalid_timing")
        if i and ordered[i-1].overlaps(w): fail("overlapping_capture_windows")

def build_catalog(timeline: list[dict], *, allowed_item_ids: Iterable[str],
                  audio_windows: Mapping[str,Window] | None=None,
                  moment_windows: Mapping[str,Window] | None=None,
                  break_windows: Iterable[Window]=(),
                  meeting_started_at: str | None=None,
                  meeting_ended_at: str | None=None) -> Catalog:
    """Index exact item IDs from a server-trusted permitted projection.

    v1 worker timelines work as-is, but lack verified monotonic/duration
    windows: transcript offsets then remain approximate and non-audio timing
    unknown. Exact windows are optional trusted inputs, NOT model output.
    Every scoped item must appear exactly once, even if it contains no text.
    """
    sequence(timeline,MAX_ITEMS)
    if isinstance(allowed_item_ids,(str,bytes)): fail("invalid_scope")
    try: allowed_list=list(islice(allowed_item_ids,MAX_ITEMS+1))
    except TypeError: fail("invalid_scope")
    if len(allowed_list)>MAX_ITEMS: fail("invalid_scope")
    allowed={identifier(x) for x in allowed_list}
    if len(allowed_list)!=len(allowed): fail("duplicate_scope")
    audio=dict(audio_windows or {}); moments=dict(moment_windows or {})
    breaks=tuple(islice(break_windows,MAX_ITEMS+1))
    if len(audio)>MAX_ITEMS or len(moments)>MAX_ITEMS or len(breaks)>MAX_ITEMS: fail("invalid_timing")
    if any(not isinstance(w,Window) for w in [*audio.values(),*moments.values(),*breaks]):
        fail("invalid_timing")
    if not set(audio)<=allowed or not set(moments)<=allowed or set(audio)&set(moments):
        fail("out_of_scope_timing")
    _windows_nonoverlapping([*audio.values(),*breaks])
    if (meeting_started_at is None)!=(meeting_ended_at is None): fail("invalid_wall_time")
    wall_start=aware_time(meeting_started_at) if meeting_started_at is not None else None
    wall_end=aware_time(meeting_ended_at) if meeting_ended_at is not None else None
    if wall_start is not None and wall_end<wall_start: fail("invalid_wall_time")
    sources={}; by_item={}; seen=set(); item_meta={}; span_count=chars=0
    def add(src):
        nonlocal chars
        text(src.content,maximum=20_000)
        chars+=len(src.content)
        if chars>MAX_SOURCE_CHARS: fail("source_budget")
        sources[src.key]=src
        by_item[src.item_id].append(src)
    for item in timeline:
        if not isinstance(item,dict) or not {"id","kind","captured_at"}<=item.keys(): fail("invalid_timeline")
        iid=identifier(item["id"])
        if iid not in allowed: fail("out_of_scope_item")
        if iid in seen: fail("duplicate_item")
        seen.add(iid); by_item[iid]=[]
        capture=aware_time(item["captured_at"])
        if wall_start is not None and not wall_start<=capture<=wall_end: fail("item_outside_meeting")
        kind=item["kind"]
        item_meta[iid]={"kind":kind,"captured_at":capture.isoformat()}
        if kind=="audio":
            if iid in moments: fail("contradictory_source_timing")
            w=audio.get(iid)
            segs=sequence(item.get("segments"),MAX_SPANS)
            span_count+=len(segs)
            if span_count>MAX_SPANS: fail("source_budget")
            for index,span in enumerate(segs):
                # Ignore any provider speaker label: it is not an identity
                # and never becomes an owner or a field in the catalog.
                if not isinstance(span,dict) or not {"start_seconds","end_seconds","text"}<=span.keys():
                    fail("invalid_span")
                start=milliseconds(span["start_seconds"]);end=milliseconds(span["end_seconds"])
                if end<=start or (w is not None and end>w.end_ms-w.start_ms): fail("invalid_span_bounds")
                content=span["text"]
                if not isinstance(content,str) or len(content)>20_000: fail("invalid_text")
                if content.strip():
                    add(Source(iid,"transcript",index,content,"exact" if w else "approximate",
                               start,end,w.epoch if w else None))
        elif kind in ("photo","note","highlight","break"):
            if iid in audio or item.get("segments"): fail("contradictory_source_timing")
            if kind=="photo" and item.get("media_id",iid)!=iid: fail("contradictory_source_item")
            w=moments.get(iid)
            timing=_moment_timing(w,breaks)
            # A break event is not recorded speech even when the legacy
            # manifest has no monotonic event window.
            if kind=="break": timing="break"
            source="ocr" if kind=="photo" else kind
            content=item.get("ocr_text") if kind=="photo" else item.get("text")
            if content is not None and (not isinstance(content,str) or len(content)>20_000):
                fail("invalid_text")
            if content and content.strip(): add(Source(iid,source,None,content,timing,epoch=w.epoch if w else None,event_window=w))
        else: fail("invalid_item_kind")
    if seen!=allowed: fail("incomplete_scope")
    # Immutable projection digest, including the exact permitted item set;
    # private report provenance only, not a log or external signal.
    digest_data={"allowed":sorted(allowed),"items":item_meta,"item_order":[x["id"] for x in timeline],
                 "audio_windows":{k:asdict(w) for k,w in audio.items()},
                 "moment_windows":{k:asdict(w) for k,w in moments.items()},
                 "break_windows":[asdict(w) for w in sorted(breaks,key=lambda w:(w.epoch,w.start_ms,w.end_ms))],
                 "meeting_wall_bounds":[wall_start.isoformat(),wall_end.isoformat()] if wall_start else None,
                 "sources":[asdict(v) for _,v in sorted(sources.items(),key=lambda kv:repr(kv[0]))]}
    digest=hashlib.sha256(json.dumps(digest_data,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    return Catalog(MappingProxyType(sources),MappingProxyType({k:tuple(v) for k,v in by_item.items()}),digest)

def canonical(source: Source, quote: str | None):
    result={"item_id":source.item_id,"source":source.source,"span_index":source.span_index,
            "quote":quote,"timing":source.timing,"start_ms":source.start_ms,"end_ms":source.end_ms,
            "epoch":source.epoch,"event_window":asdict(source.event_window) if source.event_window else None,
            "audio_link":None}
    # Only a trusted exact transcript span has an exact replay pointer. Audio
    # and photo/note linking is separate; an image's capture timestamp is not
    # proof that any particular person spoke.
    if source.source=="transcript" and source.timing=="exact":
        result["audio_link"]={"item_id":source.item_id,"start_ms":source.start_ms,"end_ms":source.end_ms}
    return result

def rich_ref(ref, catalog: Catalog):
    present_keys(ref,{"item_id","source"},{"span_index","quote","timing","start_ms","end_ms","epoch"})
    iid=identifier(ref["item_id"]); source=ref["source"]
    if not isinstance(source,str) or source not in {"transcript","ocr","note","highlight","break"}:
        fail("invalid_source")
    index=ref.get("span_index")
    if source=="transcript":
        if type(index) is not int or not 0<=index<MAX_SPANS: fail("missing_transcript_span")
    elif index is not None: fail("contradictory_source_timing")
    actual=catalog.sources.get((iid,source,index))
    if actual is None: fail("unknown_or_out_of_scope_evidence")
    quote=ref.get("quote")
    if quote is not None:
        text(quote,maximum=2000)
        if quote not in actual.content: fail("fabricated_quote")
    result=canonical(actual,quote)
    for k in ("timing","start_ms","end_ms","epoch"):
        if k in ref:
            supplied=ref[k]
            if k in {"start_ms","end_ms"} and supplied is not None: integer(supplied)
            if supplied!=result[k]: fail("contradictory_citation_timing")
    return result

def item_ref(iid, catalog):
    """Legacy ID-only citations never imply a particular span/quote/replay."""
    iid=identifier(iid); records=catalog.item_sources.get(iid)
    if not records: fail("unknown_or_empty_evidence")
    if records[0].source=="transcript":
        return canonical(Source(iid,"transcript",None,"","unknown"),None)
    return canonical(records[0],None)

def refs(claim, catalog):
    ids=claim.get("evidence_ids")
    if ids is not None:
        ids=[identifier(x) for x in sequence(ids,MAX_REFS,minimum=1)]
        if len(set(ids))!=len(ids): fail("duplicate_evidence")
    if "evidence" in claim:
        citations=[rich_ref(x,catalog) for x in sequence(claim["evidence"],MAX_REFS,minimum=1)]
        if len({(x["item_id"],x["source"],x["span_index"],x["quote"]) for x in citations})!=len(citations):
            fail("duplicate_evidence")
        actual_ids=list(dict.fromkeys(x["item_id"] for x in citations))
        if ids is not None and set(ids)!=set(actual_ids): fail("contradictory_evidence_ids")
    elif ids is not None:
        citations=[item_ref(x,catalog) for x in ids];actual_ids=ids
    else: fail("missing_evidence")
    if all(x["source"]=="break" for x in citations): fail("missing_substantive_evidence")
    return actual_ids,citations

def status(claim):
    value=claim.get("status","unknown")
    if value not in ("proposed","agreed","unknown"): fail("invalid_claim_status")
    return value

def _token_char(ch):
    # Unicode combining marks can belong to the same visible word as a
    # preceding letter; a quote must not trim them off to create a new token.
    return bool(re.fullmatch(r"\w",ch)) or unicodedata.category(ch).startswith("M")

def _quote_supports_literal(source_text, quote, value):
    """Check token boundaries in original source, not a clipped model quote.

    A quote without offsets can occur more than once. If any exact occurrence
    fails to contain a full token, it is ambiguous and the provider must
    choose a more specific quote. Repeated unambiguous full tokens are OK.
    """
    relative=[];pos=quote.find(value)
    while pos>=0:
        relative.append(pos);pos=quote.find(value,pos+1)
    if not relative: return False
    occurrence=source_text.find(quote)
    if occurrence<0: return False
    while occurrence>=0:
        def full_token(offset):
            start=occurrence+offset;end=start+len(value)
            return ((start==0 or not _token_char(source_text[start-1])) and
                    (end==len(source_text) or not _token_char(source_text[end])))
        if not any(full_token(offset) for offset in relative): return False
        occurrence=source_text.find(quote,occurrence+1)
    return True

def cited_field(value, ref, citations, catalog, *, owner=False):
    if value is None:
        if ref is not None: fail("null_field_has_evidence")
        return None
    text(value,maximum=240)
    if value.strip()!=value or value.casefold() in _UNKNOWN or (owner and _SPEAKER_LABEL.fullmatch(value)):
        fail("unknown_field_must_be_null")
    if ref is None: fail("missing_field_evidence")
    support=rich_ref(ref,catalog)
    if not support["quote"] or support["source"]=="break": fail("missing_field_quote")
    if not any(c["item_id"]==support["item_id"] and c["source"]==support["source"] and
               (c["span_index"]==support["span_index"] or c["span_index"] is None) for c in citations):
        fail("field_evidence_not_in_claim")
    # Literal support only (no inferred dates/names/speaker identity).
    # Check against the original trusted source at every exact occurrence
    # of the provider's quote, including its external neighbors.
    actual=catalog.sources[(support["item_id"],support["source"],support["span_index"])]
    if not _quote_supports_literal(actual.content,support["quote"],value): fail("unquoted_field_value")
    return support

def validate_summary(summary: dict, catalog: Catalog) -> dict:
    """Return canonical v1-shaped summary + review receipt; never mutate input.

    decision objects require decision/evidence; actions require task, owner/due
    (nullable) and evidence. Non-null owner/due needs separate verbatim
    supporting citation. Legacy evidence_ids are accepted as item-level,
    unquoted citations. No speaker identity or executable side effects.
    """
    present_keys(summary,{"overview","decisions","actions","open_questions","uncertainty"})
    overview=text(summary["overview"],maximum=8000)
    decisions=[];actions=[]
    for claim in sequence(summary["decisions"],MAX_CLAIMS):
        present_keys(claim,{"decision"},{"status","evidence_ids","evidence"})
        ids,citations=refs(claim,catalog)
        decisions.append({"decision":text(claim["decision"]),"status":status(claim),"review_required":True,
                          "evidence_ids":ids,"evidence":citations})
    for claim in sequence(summary["actions"],MAX_CLAIMS):
        present_keys(claim,{"task","owner","due"},{"status","evidence_ids","evidence","owner_evidence","due_evidence"})
        ids,citations=refs(claim,catalog)
        owner_ref=cited_field(claim["owner"],claim.get("owner_evidence"),citations,catalog,owner=True)
        due_ref=cited_field(claim["due"],claim.get("due_evidence"),citations,catalog)
        actions.append({"task":text(claim["task"]),"status":status(claim),"review_required":True,"owner":claim["owner"],"due":claim["due"],
                        "owner_evidence":owner_ref,"due_evidence":due_ref,"evidence_ids":ids,"evidence":citations})
    questions=[text(x) for x in sequence(summary["open_questions"],MAX_CLAIMS)]
    uncertainty=[text(x) for x in sequence(summary["uncertainty"],MAX_CLAIMS)]
    result={"overview":overview,"decisions":decisions,"actions":actions,"open_questions":questions,"uncertainty":uncertainty,
            "validation":{"schema_version":1,"status":"structurally_valid","review_required":True,
                          "speaker_identity_verified":False,"source_digest":catalog.digest}}
    if len(json.dumps(result,ensure_ascii=False,separators=(",",":")).encode())>MAX_REPORT_BYTES:
        fail("report_budget")
    return result
