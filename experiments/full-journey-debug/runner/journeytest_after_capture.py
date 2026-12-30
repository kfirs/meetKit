"""Test-only extension for the isolated .journeytest actual Android lane.
No adb launch, input source, HTTP service, or credential provisioning here.
The reviewed outer runner supplies exact own-window stable controls, bounded
private reads and a disposable synthetic loopback fixture in its namespace.
Never use with real phones or real meeting data. No transcript/token output.
"""
import hashlib, json, re, struct, uuid
from dataclasses import dataclass

PACKAGE='com.inpersonmeetkit.app.journeytest'
ACTIVITY='com.inpersonmeetkit.app.MainActivity'
HEX=re.compile('[0-9a-f]{64}')
class Hold(Exception): pass

def need(ok,code):
    if not ok: raise Hold(code)

def sha(b): return hashlib.sha256(b).hexdigest()
def hexid(x): return type(x) is str and HEX.fullmatch(x) is not None

def uid(x):
    try:return type(x) is str and str(uuid.UUID(x))==x and uuid.UUID(x).int!=0
    except (ValueError,AttributeError,TypeError):return False

def canonical(o): return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
def strict_json(raw,maxlen):
    need(type(raw) is bytes and 0<len(raw)<=maxlen,'JSON_BOUND')
    def pairs(items):
        d={}
        for k,v in items:
            need(k not in d,'JSON_DUPLICATE');d[k]=v
        return d
    try:
        value=json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(Hold('JSON_CONSTANT')))
    except (UnicodeError,ValueError,TypeError): raise Hold('JSON_FORMAT') from None
    need(type(value) is dict,'JSON_OBJECT');return value

@dataclass(frozen=True)
class Segment:
    id:str; source_frames:int; rate:int; channels:int; frames:int; text:str
@dataclass(frozen=True)
class Transcript:
    key:str;source:str;install:str;meeting:str;seal:str;segments:tuple;frames:int

def sidecar(raw,manifest_raw,meeting,install):
    need(type(raw) is bytes and 32<len(raw)<=300032,'SIDECAR_BOUND')
    body,digest=raw[:-32],raw[-32:];need(hashlib.sha256(body).digest()==digest,'SIDECAR_DIGEST')
    pos=0
    def take(n):
        nonlocal pos
        need(type(n) is int and 0<=n<=len(body)-pos,'SIDECAR_PARSE');v=body[pos:pos+n];pos+=n;return v
    def integer():return struct.unpack('>i',take(4))[0]
    def long():return struct.unpack('>q',take(8))[0]
    def string(cap):
        b=take(integer());need(len(b)<=cap*4,'SIDECAR_TEXT_BOUND')
        try:v=b.decode('utf-8','strict')
        except UnicodeError:raise Hold('SIDECAR_TEXT') from None
        need(len(v.encode('utf-16-le'))//2<=cap and '\x00' not in v and '\ufffd' not in v,'SIDECAR_TEXT_BOUND');return v
    need(integer()==0x4d4b4c32,'SIDECAR_MAGIC')
    key,source,inst,mid,seal=string(64),string(64),string(36),string(36),string(64)
    need(all(hexid(x) for x in (key,source,seal)) and source==sha(manifest_raw) and uid(mid) and uid(inst) and mid==meeting and inst==install,'SIDECAR_IDENTITY')
    manifest=strict_json(manifest_raw,1024*1024);need(manifest.get('meeting_id')==mid and manifest.get('state')=='finished' and manifest.get('consent') is True and manifest.get('automatic_upload') is False and 'open_segment' not in manifest and 'open_photo' not in manifest,'MANIFEST_NOT_SEALED')
    proof=manifest.get('audio_completion_v1');need(type(proof) is dict and proof.get('meeting_id')==mid and proof.get('installation_id')==inst and proof.get('audio_seal_sha256')==seal,'SEAL_IDENTITY')
    rows=proof.get('ordered_audio');n=integer();need(type(rows) is list and 1<=n<=16 and len(rows)==n,'SEGMENT_COUNT')
    segments=[];ids=set();total=chars=0
    for item in rows:
        sid,frames,rate,channels,resampled,txt=string(36),long(),integer(),integer(),long(),string(12000)
        need(uid(sid) and sid not in ids and item.get('id')==sid and item.get('filename')==sid+'.m4a' and item.get('decoded_frames')==frames and rate==44100 and channels==1 and item.get('sample_rate')==rate and item.get('channels')==channels and 0<frames<=900*rate and resampled==frames*16000//rate and resampled>0,'SEGMENT_BINDING')
        ids.add(sid);total+=resampled;chars+=len(txt.encode('utf-16-le'))//2;need(total<=14400000 and chars<=60000,'SEGMENT_BOUNDS');segments.append(Segment(sid,frames,rate,channels,resampled,txt))
    need(long()==total and pos==len(body),'SIDECAR_TRAILING');return Transcript(key,source,inst,mid,seal,tuple(segments),total)

def field(s):
    b=s.encode('utf-8');return struct.pack('>i',len(b))+b

def projection(t,selected):
    need(type(selected) is tuple and 0<len(selected)<=16 and len(set(selected))==len(selected),'PROJECTION_IDS')
    rows=[r for r in t.segments if r.id in selected]
    need(tuple(r.id for r in rows)==selected and all(r.text.strip() for r in rows),'PROJECTION_ORDER')
    seal=sha(b''.join(field(x) for x in ('meetmekit.selected-transcript-source.v1',t.meeting,t.source,t.seal)))
    text='\n\n'.join(r.text for r in rows);need(len(text.encode('utf-8'))<=65536,'PROJECTION_BOUND')
    payload=b''.join(field(x) for x in ('meetmekit.explicit-transcript-projection.v1',seal,t.key,'he'))+struct.pack('>i',len(rows))
    payload+=b''.join(field(r.id)+field(sha(r.text.encode('utf-8'))) for r in rows)+field(text)
    version=sha(payload)
    return dict(schema='meetmekit.synthetic-journey-selection.v2',installation_id=t.install,meeting_id=t.meeting,seal_digest=seal,transcript_version_digest=version,language='he',synthetic_text_sha256=sha(text.encode('utf-8')),selected_segment_ids=list(selected),review_required=True)

class JourneyExtension:
    """Adapter methods are mandatory exact wrappers from isolated runner:
    boundary() verifies exact temporary package, no physical devices, private
    host namespace; tap(label) unique current own app target >=48dp, fresh
    repeated bounds; wait(label, first_line=False, enabled=None) bounded wait
    with owned window; dialog(title,button) exact visible owned modal and action;
    choose_rows(title,labels,button) exact checkbox visible/unchecked then checked;
    private_read(relative,max) exact package run-as regular file bound; cold_reopen
    uses actual fresh process and opens same meeting. Pairing callbacks only run
    isolated local fixture, verify no outbound route, stage exact canonical pairing
    owner token into fixed private path; never log it. All outputs finite enums.
    """
    def __init__(self,ui,stage):self.ui=ui;self.stage=stage
    def mark(self,name):self.ui.boundary();self.stage(name)
    def install_model(self):
        u=self.ui;u.boundary();u.tap('Settings');u.tap('Install Hebrew offline model (72.3 MB)');u.dialog('Install Hebrew offline model?','Install');u.wait('Hebrew offline model verified. Record a new meeting.');self.mark('MODEL_INSTALLED');u.tap('Capture')
    def run(self,meeting,manifest_raw,expected_literals,pairer):
        u=self.ui;need(uid(meeting) and expected_literals and all(type(x) is str and x for x in expected_literals),'FIXTURE_SCOPE');u.boundary()
        install=u.private_read('no_backup/legacy-audio-installation-v1',36).decode('ascii');need(uid(install),'INSTALL_ID')
        u.tap('Transcribe saved audio (Hebrew)');u.dialog('Transcribe saved audio locally in Hebrew?','Transcribe')
        status=u.wait('Verified saved-audio result (Hebrew) · local only',first_line=True).get('text','');need('Transcription may be inaccurate' in status,'TRANSCRIPT_DISCLOSURE')
        versions=re.findall(r'(?m)^Transcript version: ([0-9a-f]{64})$',status);need(len(versions)==1,'TRANSCRIPT_UI_VERSION')
        path='no_backup/legacy-transcript-v2/'+install+'/'+meeting+'/'+versions[0]+'.ready';raw=u.private_read(path,300032);t=sidecar(raw,manifest_raw,meeting,install);need(t.key==versions[0],'TRANSCRIPT_VERSION')
        witness=strict_json(u.private_read('no_backup/legacy-audio-proof-v1/'+meeting+'.json',16384),16384);need(witness==dict(schema=1,installation=install,meeting=meeting,manifest_sha256=sha(manifest_raw),audio_seal_sha256=t.seal),'WRITER_PROVENANCE')
        nonempty=[(i,r) for i,r in enumerate(t.segments,1) if r.text.strip()];need(nonempty and all(term in '\n'.join(r.text for _,r in nonempty) for term in expected_literals),'FIXTURE_CRITICAL_LITERALS');self.mark('NATIVE_TRANSCRIPT_READY')
        # First explicit nonempty segment only; no raw audio, notes or photos. For
        # a multiple-segment fixture expected_literals must be in the chosen one.
        index,row=nonempty[0];need(all(term in row.text for term in expected_literals),'SELECTED_SEGMENT_CRITICAL_LITERALS');selected=(row.id,);meta=projection(t,selected)
        label=f'Saved audio segment {index} · {row.frames//16000} seconds'
        def select_and_check():
            u.tap('Choose transcript segments for test agent');u.choose_rows('Choose transcript segments (synthetic test only)',[label],'Prepare selected text')
            u.wait('Exact selected text ready for synthetic pairing. Nothing shared. Selection version: '+meta['transcript_version_digest']);actual=u.private_read('no_backup/journeytest-selection-'+meta['transcript_version_digest']+'.json',4096);need(actual==canonical(meta),'PROJECTION_METADATA')
        select_and_check();self.mark('PROJECTION_READY')
        pairer.provision(meta);u.tap('Open synthetic agent pairing');u.wait('Exact synthetic test pairing verified. Explicit consent required.');u.wait('Ready to share selected transcript only');self.mark('PAIR_VERIFIED')
        u.tap('Send transcript to agent');u.dialog('Share this transcript only','Cancel');pairer.assert_no_request();self.mark('CONSENT_CANCEL_NO_REQUEST')
        u.tap('Send transcript to agent');u.dialog('Share this transcript only','Share transcript');u.wait('Request accepted · check for agent insights')
        receipt=pairer.resolve_and_return(meta);need(receipt.get('scope')=='transcript_only' and receipt.get('transcript_version_digest')==meta['transcript_version_digest'] and receipt.get('seal_digest')==meta['seal_digest'] and receipt.get('meeting_id')==meeting and hexid(receipt.get('result_digest')),'RETURN_RECEIPT');self.mark('AGENT_SCOPED_RETURN')
        u.tap('Check agent insights');u.wait('Agent-returned insights · review required');u.verify_rendered_and_persisted_result(receipt);self.mark('INSIGHTS_DISPLAYED')
        u.tap('Close test agent session');u.cold_reopen(meeting);u.tap('Reopen verified Hebrew transcript');u.wait('Verified saved-audio result (Hebrew) · local only',first_line=True)
        need(u.private_read(path,300032)==raw,'TRANSCRIPT_CHANGED');select_and_check();u.tap('Open synthetic agent pairing');u.wait('Exact synthetic test pairing verified. Explicit consent required.');u.wait('Agent-returned insights · review required');u.verify_rendered_and_persisted_result(receipt);pairer.assert_same_request_and_result(receipt);self.mark('COLD_INSIGHTS_REOPEN')
        need(u.private_read('files/meetings/'+meeting+'/meeting.json',1024*1024)==manifest_raw,'SOURCE_MANIFEST_CHANGED');u.verify_original_audio_bytes();self.mark('ORIGINALS_UNCHANGED')
        return {'meeting_id':meeting,'seal_digest':meta['seal_digest'],'transcript_version_digest':meta['transcript_version_digest'],'result_digest':receipt['result_digest']}
