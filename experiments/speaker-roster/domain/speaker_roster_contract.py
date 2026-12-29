"""Pure synthetic speaker roster/mapping contract, not a storage/auth/ASR adapter."""
from dataclasses import dataclass, replace
import re, unicodedata as U

MAX_PARTICIPANTS=32
MAX_LABELS=128
MAX_NAME=80
ID=re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
HASH=re.compile(r"[0-9a-f]{64}\Z")
ANON=re.compile(r"speaker_(0|[1-9][0-9]{0,3})\Z")

class Denied(ValueError): pass
def require(ok):
    if not ok: raise Denied("speaker_roster_denied")
def valid_id(s): return type(s) is str and ID.fullmatch(s) and s not in {".",".."}
def hash_ok(s): return type(s) is str and HASH.fullmatch(s)
def clean_name(s):
    require(type(s) is str)
    s=U.normalize("NFC",s.strip())
    require(0<len(s)<=MAX_NAME and len(s.encode("utf8",errors="surrogatepass"))<=320)
    require(any(U.category(c).startswith("L") for c in s))
    # No newlines, bidi-control, tabs, arbitrary markup or invisible format chars.
    require(all(U.category(c)[0] in "LMN" or c in " -'’׳״.()" for c in s))
    return s
def speaker_id(s): return type(s) is str and ANON.fullmatch(s)
def default_label(s):
    if s is None: return "Unknown speaker"
    require(speaker_id(s))
    return "Speaker "+str(int(s[8:])+1)

@dataclass(frozen=True)
class Scope:
    owner:str
    meeting:str
    source:str
    def __post_init__(self): require(all(valid_id(x) for x in (self.owner,self.meeting,self.source)))

@dataclass(frozen=True)
class Alignment:
    """Created by a trusted selected-result adapter, never caller JSON/ASR guess."""
    scope:Scope
    seal_revision:int
    seal_digest:str
    transcript_version:str
    transcript_digest:str
    alignment_version:str
    alignment_digest:str
    labels:tuple  # exact IDs supplied as Group.speaker; candidate-only IDs excluded
    def __post_init__(self):
        require(type(self.scope) is Scope and type(self.seal_revision) is int and self.seal_revision>0)
        require(all(hash_ok(x) for x in (self.seal_digest,self.transcript_digest,self.alignment_digest)))
        require(valid_id(self.transcript_version) and valid_id(self.alignment_version))
        require(type(self.labels) is tuple and len(self.labels)<=MAX_LABELS and all(speaker_id(s) for s in self.labels))
        require(tuple(sorted(set(self.labels)))==self.labels)

@dataclass(frozen=True)
class Roster:
    scope:Scope
    revision:int=0
    people:tuple=()  # immutable (opaque meeting-local participant ID, NFC display name)
    alignment:Alignment|None=None
    assignments:tuple=()  # immutable (speaker ID, participant ID)
    def __post_init__(self):
        require(type(self.scope) is Scope and type(self.revision) is int and self.revision>=0)
        require(type(self.people) is tuple and len(self.people)<=MAX_PARTICIPANTS)
        require(all(type(x) is tuple and len(x)==2 and valid_id(x[0]) and clean_name(x[1])==x[1] for x in self.people))
        require(tuple(sorted(self.people))==self.people and len(dict(self.people))==len(self.people))
        require(len({U.normalize("NFC",name.casefold()) for _,name in self.people})==len(self.people))
        require(self.alignment is None or type(self.alignment) is Alignment and self.alignment.scope==self.scope)
        require(type(self.assignments) is tuple and len(self.assignments)<=MAX_LABELS)
        require(not self.assignments or self.alignment is not None)
        require(all(type(x) is tuple and len(x)==2 and x[0] in self.alignment.labels and x[1] in dict(self.people) for x in self.assignments))
        require(tuple(sorted(self.assignments))==self.assignments and len(dict(self.assignments))==len(self.assignments))
        # Several clusters may be the same human (over-segmentation), if owner manually assigns.
    def _guard(self,scope,expected):
        require(self.scope==scope and type(expected) is int and expected==self.revision)
    def change_person(self,scope,expected,pid,name,operation):
        self._guard(scope,expected)
        require(valid_id(pid) and operation in {"add","rename","delete"})
        people=dict(self.people); assignments=dict(self.assignments)
        if operation=="add":
            require(pid not in people);people[pid]=clean_name(name)
        elif operation=="rename":
            require(pid in people);people[pid]=clean_name(name)
        else:
            require(pid in people and name is None); del people[pid]
            assignments={sp:p for sp,p in assignments.items() if p!=pid}
        return replace(self,revision=self.revision+1,people=tuple(sorted(people.items())),assignments=tuple(sorted(assignments.items())))
    def select_alignment(self,scope,expected,current):
        self._guard(scope,expected);require(current is None or type(current) is Alignment and current.scope==scope)
        if current==self.alignment:return self
        # Every changed seal/transcript/alignment identity resets assignments, never carry names.
        return replace(self,revision=self.revision+1,alignment=current,assignments=())
    def map_speaker(self,scope,expected,current,speaker,participant):
        self._guard(scope,expected)
        require(type(current) is Alignment and current==self.alignment and speaker in current.labels)
        pairs=dict(self.assignments)
        if participant is None:pairs.pop(speaker,None)
        else:require(participant in dict(self.people));pairs[speaker]=participant
        return replace(self,revision=self.revision+1,assignments=tuple(sorted(pairs.items())))
    def display(self,scope,current,speaker):
        require(scope==self.scope)
        if speaker is None:return "Unknown speaker"
        require(type(current) is Alignment and current.scope==scope and speaker in current.labels)
        if current!=self.alignment:return default_label(speaker)  # stale names never shown
        pid=dict(self.assignments).get(speaker)
        return dict(self.people)[pid] if pid is not None else default_label(speaker)
    def snapshot(self,scope,expected,current,include_names=False):
        """Selected rendering/export reference only. Caller must separately authorize name inclusion."""
        self._guard(scope,expected)
        require(type(current) is Alignment and current==self.alignment and type(include_names) is bool)
        return tuple((s,self.display(scope,current,s) if include_names else default_label(s)) for s in current.labels)


import unittest
class ContractTests(unittest.TestCase):
    def setUp(self):
        self.s=Scope("owner1","meeting1","phone1"); self.other=Scope("owner1","meeting2","phone1")
        self.a=Alignment(self.s,1,"a"*64,"transcript","b"*64,"alignment","c"*64,("speaker_0","speaker_2"))
        self.r=Roster(self.s).change_person(self.s,0,"p1","דנה","add").change_person(self.s,1,"p2","Alex O’Neil","add")
        self.m=self.r.select_alignment(self.s,2,self.a).map_speaker(self.s,3,self.a,"speaker_0","p1")
    def test_empty_before_diarization(self):
        self.assertIsNone(self.r.alignment);self.assertEqual(self.r.assignments,())
        with self.assertRaises(Denied): self.r.map_speaker(self.s,2,self.a,"speaker_0","p1")
    def test_manual_mapping_and_unknown(self):
        self.assertEqual(self.m.display(self.s,self.a,"speaker_0"),"דנה")
        self.assertEqual(self.m.display(self.s,self.a,"speaker_2"),"Speaker 3")
        self.assertEqual(self.m.display(self.s,self.a,None),"Unknown speaker")
    def test_no_candidate_only(self):
        with self.assertRaises(Denied):self.m.map_speaker(self.s,4,self.a,"speaker_1","p1")
    def test_stale_cas(self):
        with self.assertRaises(Denied):self.m.map_speaker(self.s,3,self.a,"speaker_2","p1")
    def test_scope(self):
        with self.assertRaises(Denied):self.m.display(self.other,self.a,"speaker_0")
        with self.assertRaises(Denied):self.m.change_person(self.other,4,"p1","Fake","rename")
    def test_rename(self):
        n=self.m.change_person(self.s,4,"p1","Dana","rename"); self.assertEqual(n.display(self.s,self.a,"speaker_0"),"Dana")
        self.assertEqual(self.m.display(self.s,self.a,"speaker_0"),"דנה")
    def test_unassign(self):
        n=self.m.map_speaker(self.s,4,self.a,"speaker_0",None);self.assertEqual(n.display(self.s,self.a,"speaker_0"),"Speaker 1")
    def test_delete(self):
        n=self.m.change_person(self.s,4,"p1",None,"delete");self.assertEqual(n.assignments,());self.assertEqual(n.display(self.s,self.a,"speaker_0"),"Speaker 1")
    def test_same_name_different_clusters_if_manual(self):
        n=self.m.map_speaker(self.s,4,self.a,"speaker_2","p1");self.assertEqual(n.display(self.s,self.a,"speaker_2"),"דנה")
    def test_rerun_same_labels(self):
        a=replace(self.a,alignment_version="different",alignment_digest="d"*64)
        self.assertEqual(self.m.display(self.s,a,"speaker_0"),"Speaker 1")
        with self.assertRaises(Denied):self.m.snapshot(self.s,4,a,True)
        n=self.m.select_alignment(self.s,4,a);self.assertEqual(n.assignments,());self.assertEqual(n.people,self.m.people)
        with self.assertRaises(Denied):n.map_speaker(self.s,5,self.a,"speaker_0","p1")
    def test_new_transcript_seal(self):
        for a in (replace(self.a,seal_revision=2),replace(self.a,transcript_digest="d"*64)):
            self.assertEqual(self.m.select_alignment(self.s,4,a).assignments,())
    def test_default_export_anonymous(self):
        self.assertEqual(self.m.snapshot(self.s,4,self.a),(("speaker_0","Speaker 1"),("speaker_2","Speaker 3")))
        self.assertEqual(self.m.snapshot(self.s,4,self.a,True)[0],("speaker_0","דנה"))
        with self.assertRaises(Denied):self.m.snapshot(self.s,3,self.a,True)
    def test_valid_unicode(self):
        self.assertEqual(clean_name("  דָּנָה  "), "דָּנָה")
        self.assertEqual(clean_name("Cafe\u0301"),"Café")
    def test_invalid_names(self):
        for n in ("","   ","123","a\u202e b","Alex\nSmith","<script>","a\u200b","a"*81):
            with self.subTest(n=n),self.assertRaises(Denied):clean_name(n)
    def test_duplicate(self):
        with self.assertRaises(Denied):self.r.change_person(self.s,2,"p3","alex o’neil","add")
    def test_bounds(self):
        with self.assertRaises(Denied):Roster(self.s,people=tuple((str(i),"Person "+str(i)) for i in range(33)))
        with self.assertRaises(Denied):replace(self.a,labels=tuple(sorted("speaker_"+str(i) for i in range(129))))
    def test_no_spoofed_label(self):
        for s in ("speaker_00","speaker_-1","Speaker 1","Dana","speaker_0\n"):
            with self.assertRaises(Denied):replace(self.a,labels=(s,))
    def test_immutable_original(self):
        self.assertEqual(self.r.people,self.m.people);self.assertEqual(self.r.assignments,());self.assertEqual(self.a.labels,("speaker_0","speaker_2"))
if __name__=="__main__":unittest.main(verbosity=2)
