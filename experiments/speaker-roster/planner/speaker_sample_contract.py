"""Synthetic-only representative speaker sample plan; never reads or plays audio."""
from dataclasses import dataclass
import re
from bisect import bisect_right

RATE=16000
MIN=3*RATE
MAX=8*RATE
COLLAR=RATE//5
MAX_SEGMENTS=2048
MAX_SPANS=50000
MAX_GROUPS=100000
MAX_LABELS=128
MAX_TEXT_CHARS=2000000
MAX_TOTAL_TOKENS=100000
MAX_EXCERPT=4096
MAX_TOKENS=256
ID=re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
LABEL=re.compile(r"speaker_(0|[1-9][0-9]{0,3})\Z")
HASH=re.compile(r"[0-9a-f]{64}\Z")
class Denied(ValueError):pass
def require(ok):
    if not ok:raise Denied("speaker_sample_denied")
def ident(v):return isinstance(v,str) and ID.fullmatch(v) and v not in (".","..")
def digest(v):return isinstance(v,str) and HASH.fullmatch(v)
def label(v):return isinstance(v,str) and LABEL.fullmatch(v)
def int_ok(v):return type(v) is int and v>=0

@dataclass(frozen=True)
class Version:
    # Trusted current owner/meeting/capture source and immutable selected artifacts.
    owner:str
    meeting:str
    source:str
    seal_revision:int
    seal_digest:str
    transcript_version:str
    transcript_digest:str
    alignment_version:str
    alignment_digest:str
    pcm_map_digest:str
    def __post_init__(self):
        require(all(ident(x) for x in (self.owner,self.meeting,self.source,self.transcript_version,self.alignment_version)))
        require(int_ok(self.seal_revision) and self.seal_revision>0)
        require(all(digest(x) for x in (self.seal_digest,self.transcript_digest,self.alignment_digest,self.pcm_map_digest)))

@dataclass(frozen=True)
class Segment:
    id:str
    media_id:str
    media_sha:str
    pcm_lo:int
    pcm_hi:int
    active_ms:int
    # Epoch wall time is absent unless separately verified; no global clock inference.

@dataclass(frozen=True)
class Span:
    speaker:str
    lo:int
    hi:int

@dataclass(frozen=True)
class Group:
    # Trusted projection of speaker_alignment.Group, preserving exact text/token IDs.
    speaker:str|None
    lo:int|None
    hi:int|None
    segment_ids:tuple
    text:str
    token_ids:tuple
    attribution:str
    coverage:int|None
    reasons:tuple=()

@dataclass(frozen=True)
class Sample:
    version:Version
    speaker:str
    segment_id:str
    media_id:str
    media_sha:str
    segment_frame_lo:int
    segment_frame_hi:int
    active_start_ms:int
    active_end_ms:int
    text:str
    token_ids:tuple
    # Exact decoded selected PCM frame interval, display milliseconds rounded.
    # A future qualified decoder must check its frame map before local playback.

def safe_regions(spans,total):
    # Partition exact anonymous contiguous speech; overlapping *different* labels
    # are never eligible. Duplicate/same-label spans union via counts.
    ev={};labels=set()
    for s in spans:
        require(type(s) is Span and label(s.speaker) and int_ok(s.lo) and int_ok(s.hi) and s.lo<s.hi<=total)
        labels.add(s.speaker);require(len(labels)<=MAX_LABELS)
        ev.setdefault(s.lo,[]).append((s.speaker,1))
        ev.setdefault(s.hi,[]).append((s.speaker,-1))
    out=[];active={};prev=None
    for pos,changes in sorted(ev.items()):
        if prev is not None and prev<pos and len(active)==1:
            who=next(iter(active))
            if out and out[-1][1]==prev and out[-1][2]==who:out[-1]=(out[-1][0],pos,who)
            else:out.append((prev,pos,who))
        for who,delta in changes:
            n=active.get(who,0)+delta
            require(n>=0)
            if n:active[who]=n
            else:active.pop(who,None)
        prev=pos
    require(not active)
    return out

def select_samples(expected,current,segments,spans,groups):
    """Return at most one local-only sample per genuine speaker, no identity claim.
    Authority and all exact immutable payload checks belong to the caller, not
    to objects supplied by user or a model. Revalidate expected==current on play.
    """
    require(type(expected) is Version and expected==current)
    require(type(segments) is tuple and 0<len(segments)<=MAX_SEGMENTS and type(spans) is tuple and len(spans)<=MAX_SPANS and type(groups) is tuple and len(groups)<=MAX_GROUPS)
    end=0;last_active=0;seen=set();media=set()
    for s in segments:
        require(type(s) is Segment and ident(s.id) and ident(s.media_id) and digest(s.media_sha) and s.id not in seen and s.media_id not in media)
        require(all(int_ok(x) for x in (s.pcm_lo,s.pcm_hi,s.active_ms)) and s.pcm_lo==end and s.pcm_hi>s.pcm_lo and s.active_ms>=last_active)
        require((s.pcm_hi-s.pcm_lo)%16==0)
        end=s.pcm_hi;last_active=s.active_ms+(s.pcm_hi-s.pcm_lo)//16
        seen.add(s.id);media.add(s.media_id)
    require(end<=RATE*24*3600)
    regions=safe_regions(spans,end)
    region_starts=[x[0] for x in regions];segment_starts=[s.pcm_lo for s in segments]
    found={};run=None;prev_token=-1;prev_end=0;total_chars=total_tokens=0
    for g in groups:
        require(type(g) is Group and type(g.text) is str and type(g.token_ids) is tuple and 0<len(g.token_ids)<=MAX_TOKENS and len(g.text)<=MAX_EXCERPT)
        require(all(int_ok(t) for t in g.token_ids) and tuple(sorted(set(g.token_ids)))==g.token_ids and g.token_ids[0]>prev_token)
        prev_token=g.token_ids[-1]
        total_chars+=len(g.text);total_tokens+=len(g.token_ids)
        require(total_chars<=MAX_TEXT_CHARS and total_tokens<=MAX_TOTAL_TOKENS)
        if not(int_ok(g.lo) and int_ok(g.hi) and 0<=g.lo<g.hi<=end):
            run=None;continue
        # Invalid or overlapping timings anywhere cannot bridge a clip.
        if g.lo<prev_end:
            # Whole reference rejected for unexpected ordering; alignment normally marks
            # both conflicting groups unknown; no clip could survive contradiction.
            raise Denied("speaker_sample_denied")
        prev_end=g.hi
        if not(label(g.speaker) and g.attribution=="heuristic" and g.coverage==1000 and g.text.strip() and g.reasons in ((),("word_boundary_approximate",))):
            run=None;continue
        if g.speaker in found:run=None;continue
        si=bisect_right(segment_starts,g.lo)-1;ri=bisect_right(region_starts,g.lo)-1
        if si<0 or ri<0:run=None;continue
        s=segments[si];lo,hi,who=regions[ri]
        if not(g.segment_ids==(s.id,) and who==g.speaker and
               max(lo,s.pcm_lo)+COLLAR<=g.lo<g.hi<=min(hi,s.pcm_hi)-COLLAR and g.hi-g.lo<=MAX):
            run=None;continue
        # Start over on any unknown group, changed region, segment, label or cap.
        # Entire run is within same uncontested region, including inter-word gaps.
        if run is None or run[0]!=(si,ri,who) or g.hi-run[1]>MAX or len(run[3])+len(g.text)>MAX_EXCERPT or len(run[4])+len(g.token_ids)>MAX_TOKENS:
            run=((si,ri,who),g.lo,g.hi,g.text,g.token_ids)
        else:run=(run[0],run[1],g.hi,run[3]+g.text,run[4]+g.token_ids)
        if run[2]-run[1]>=MIN:
            a,b=run[1]-s.pcm_lo,run[2]-s.pcm_lo
            found[who]=Sample(current,who,s.id,s.media_id,s.media_sha,a,b,s.active_ms+a//16,s.active_ms+(b+15)//16,run[3],run[4])
            run=None
    return tuple(found[k] for k in sorted(found))

def validate_playback(sample,expected,current,segments,spans,groups):
    require(type(sample) is Sample and sample.version==expected==current)
    # Exact plan re-derived from authoritative selected snapshot; no arbitrary offsets.
    require(sample in select_samples(expected,current,segments,spans,groups))
    return sample

import unittest
from dataclasses import replace
class Tests(unittest.TestCase):
    def setUp(self):
        self.v=Version("o","m","s",1,"a"*64,"t","b"*64,"a","c"*64,"d"*64)
        self.seg=Segment("seg","file","e"*64,0,12*RATE,10000)
        self.span=Span("speaker_0",0,12*RATE)
        self.g=tuple(Group("speaker_0",i*RATE,(i+1)*RATE,("seg",),f" word{i}",(i,),"heuristic",1000) for i in range(1,6))
    def choose(self,segs=None,spans=None,groups=None,version=None):
        return select_samples(self.v,version or self.v,segs if segs is not None else (self.seg,),spans if spans is not None else (self.span,),groups if groups is not None else self.g)
    def test_exact(self):
        x,=self.choose();self.assertEqual((x.segment_frame_lo,x.segment_frame_hi,x.active_start_ms,x.active_end_ms),(RATE,4*RATE,11000,14000))
        self.assertEqual(x.token_ids,(1,2,3));self.assertEqual(x.text," word1 word2 word3")
        self.assertEqual(validate_playback(x,self.v,self.v,(self.seg,),(self.span,),self.g),x)
    def test_overlap_between_words(self):
        groups=(self.g[0],self.g[2],self.g[3])
        self.assertEqual(self.choose(spans=(self.span,Span("speaker_1",2*RATE,3*RATE)),groups=groups),())
    def test_overlap_within_group(self):
        self.assertEqual(self.choose(spans=(self.span,Span("speaker_1",2*RATE,4*RATE)),groups=self.g[:3]),())
    def test_coverage_gap(self):
        self.assertEqual(self.choose(spans=(Span("speaker_0",0,2*RATE),Span("speaker_0",3*RATE,8*RATE)),groups=self.g[:3]),())
    def test_unknown_break(self):
        g=replace(self.g[1],speaker=None,attribution="unknown",coverage=None)
        self.assertEqual(self.choose(groups=(self.g[0],g,self.g[2],self.g[3])),())
    def test_segment_break(self):
        a=replace(self.seg,pcm_hi=3*RATE)
        b=Segment("seg2","file2","f"*64,3*RATE,12*RATE,22000)
        g=(self.g[0],replace(self.g[1],lo=2*RATE,hi=3*RATE),replace(self.g[2],segment_ids=("seg2",)),replace(self.g[3],segment_ids=("seg2",)))
        self.assertEqual(self.choose(segs=(a,b),groups=g),())
    def test_short_and_oversized(self):
        self.assertEqual(self.choose(groups=self.g[:2]),())
        self.assertEqual(self.choose(groups=(replace(self.g[0],hi=10*RATE),)),())
    def test_collar(self):
        self.assertEqual(self.choose(groups=(replace(self.g[0],lo=0,hi=3*RATE),)),())
    def test_stale(self):
        for v in (replace(self.v,alignment_digest="f"*64),replace(self.v,transcript_digest="f"*64),replace(self.v,seal_revision=2),replace(self.v,meeting="different")):
            with self.assertRaises(Denied):self.choose(version=v)
    def test_tampered_playback(self):
        x,=self.choose()
        with self.assertRaises(Denied):validate_playback(replace(x,segment_frame_hi=x.segment_frame_hi+1),self.v,self.v,(self.seg,),(self.span,),self.g)
    def test_candidate_not_confidence(self):
        self.assertEqual(self.choose(groups=tuple(replace(g,coverage=999) for g in self.g)),())
    def test_duplicate_spans(self):
        self.assertEqual(self.choose(spans=(self.span,self.span)),self.choose())
    def test_label_bound(self):
        with self.assertRaises(Denied):self.choose(spans=tuple(Span("speaker_"+str(i),0,RATE) for i in range(129)))
    def test_timing_anomaly(self):
        with self.assertRaises(Denied):self.choose(groups=(self.g[0],replace(self.g[1],lo=RATE)))
if __name__=="__main__":unittest.main(verbosity=2)
