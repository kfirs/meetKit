"""Disabled, local private selected-transcript reference, no listener or provider.
Only synthetic data and externally verified test bindings. The trusted owner
client attests explicit consent/current local source; server does not attest ASR.
"""
from contextlib import contextmanager
from dataclasses import dataclass,field
import hashlib,hmac,json,os,re,sqlite3,stat,time
from pathlib import Path
from uuid import UUID,uuid4
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from .local_selected_transcript_boundary import _LocalOnly,_strict_json_object,_invalid_json_constant

PREFIX='/v1/selected-transcript'
MAX_WIRE=128*1024
MAX_TEXT=MAX_RESULT=64*1024
IDENT=('owner_id','agent_config_id','agent_principal','meeting_id','seal_digest','transcript_version_digest')
RECEIPT=IDENT+('request_id','envelope_digest')
ENVELOPE=IDENT+('schema','scope','language','transcript','review_required')
RESULT=IDENT+('request_id','result_id','result_revision','result_digest','summary','entries','review_required')
PAIR=('owner_id','agent_config_id','agent_principal')
RECONCILE=IDENT+('envelope_digest',)
TOKEN=re.compile(r'[A-Za-z0-9_-]{43,128}\Z',re.ASCII)
APPLICATION_ID=0x4D4B5354
VERSION=2
# Exact schema created by explicit initialize only. Never migrate or auto-create.
DDL=(
    "CREATE TABLE bindings(config TEXT PRIMARY KEY, owner TEXT NOT NULL, principal TEXT NOT NULL, owner_hash TEXT NOT NULL, agent_hash TEXT NOT NULL UNIQUE, expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN(0,1)))",
    "CREATE TABLE requests(id TEXT PRIMARY KEY, config TEXT NOT NULL REFERENCES bindings(config), selection_key TEXT NOT NULL UNIQUE, receipt BLOB NOT NULL, envelope BLOB, result BLOB, claimed INTEGER NOT NULL DEFAULT 0 CHECK(claimed IN(0,1)), expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN(0,1)))",
    "CREATE TABLE clock_state(id INTEGER PRIMARY KEY CHECK(id=1), latest INTEGER NOT NULL CHECK(latest>0))",
    "CREATE TABLE cancellations(selection_key TEXT PRIMARY KEY, config TEXT NOT NULL REFERENCES bindings(config), consent_digest TEXT NOT NULL)",
)

class Denied(ValueError): pass
def require(ok):
    if not ok: raise Denied('selected_transcript_denied')
def exact(o,keys): require(type(o) is dict and set(o)==set(keys))
def canonical(o):
    return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8','strict')
def digest(o): return hashlib.sha256(canonical(o)).hexdigest()
def token_hash(t):
    require(type(t) is str and TOKEN.fullmatch(t) is not None)
    return hashlib.sha256(t.encode('ascii')).hexdigest()
def parse(raw,limit=MAX_WIRE):
    try:
        require(type(raw) is bytes and 0<len(raw)<=limit)
        o=json.loads(raw.decode('utf8','strict'),object_pairs_hook=_strict_json_object,parse_constant=_invalid_json_constant)
        require(type(o) is dict and hmac.compare_digest(canonical(o),raw));return o
    except (ValueError,UnicodeError,RecursionError,TypeError,OverflowError):
        raise Denied('selected_transcript_denied') from None
def uid(s):
    require(type(s) is str and UUID(s).int!=0 and str(UUID(s))==s)
def sha(s): require(type(s) is str and re.fullmatch('[0-9a-f]{64}',s) is not None)
def text(s,n):
    # Match Java UTF8 limit and String.trim's <= U+0020 semantics.
    require(type(s) is str and any(ord(c)>32 for c in s) and 0<len(s.encode('utf8','strict'))<=n)
def identity(o):
    for k in ('owner_id','agent_config_id','meeting_id'):uid(o[k])
    for k in ('seal_digest','transcript_version_digest'):sha(o[k])
    text(o['agent_principal'],256)
def validate_envelope(o):
    exact(o,ENVELOPE);identity(o)
    require(o['schema']=='meetmekit.selected-transcript-handoff.v1' and o['scope']=='transcript_only'
            and o['review_required'] is True and o['language'] in ('he','en'))
    text(o['transcript'],MAX_TEXT)
def validate_receipt(o):
    exact(o,RECEIPT);identity(o);uid(o['request_id']);sha(o['envelope_digest'])
def validate_result(o,r):
    exact(o,RESULT);identity(o);uid(o['request_id']);uid(o['result_id'])
    require(all(o[k]==r[k] for k in IDENT+('request_id',)))
    require(type(o['result_revision']) is int and o['result_revision']==1 and o['review_required'] is True)
    text(o['summary'],4000)
    require(type(o['entries']) is list and len(o['entries'])<=32)
    for x in o['entries']:
        exact(x,('kind','text','transcript_version_digest'))
        require(x['kind'] in ('decision','observation','question','action_draft') and x['transcript_version_digest']==r['transcript_version_digest'])
        text(x['text'],2000)
    sha(o['result_digest']);require(len(canonical(o))<=MAX_RESULT)
    require(hmac.compare_digest(o['result_digest'],digest({k:v for k,v in o.items() if k!='result_digest'})))

@dataclass(frozen=True)
class LocalBinding:
    owner_id:str
    agent_config_id:str
    agent_principal:str
    owner_token:str=field(repr=False)
    agent_token:str=field(repr=False)
    expires_at:int

class LocalSelectedTranscriptStore:
    """Explicit local single-owner database, not a hosted data/identity store.
    Expiry/revoke remove payloads, retain receipt tombstone, never grant from
    request data. SQLite secure_delete on; encryption and backup retention are
    separate production gates.
    """
    def __init__(self,path,*,clock=time.time):
        self.path=Path(path).absolute();self.clock=clock
        with self._db() as db:self._schema(db)
    def _check_directory(self):
        p=self.path.parent
        for x in (p,*p.parents):require(not x.is_symlink())
        s=p.stat();require(stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o077)
    def _now(self):
        v=self.clock();require(type(v) in (int,float) and 0<v<2**53);return int(v)
    @staticmethod
    def _schema(db):
        require(db.execute('PRAGMA application_id').fetchone()[0]==APPLICATION_ID
                and db.execute('PRAGMA user_version').fetchone()[0]==VERSION)
        rows=db.execute("SELECT type,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'").fetchall()
        require(len(rows)==len(DDL) and {r['sql'] for r in rows}==set(DDL) and all(r['type']=='table' for r in rows))
        require(db.execute('PRAGMA foreign_keys').fetchone()[0]==1
                and db.execute('PRAGMA synchronous').fetchone()[0]==2
                and db.execute('PRAGMA secure_delete').fetchone()[0]==1)
        clock=db.execute('SELECT id,latest FROM clock_state').fetchall()
        require(len(clock)==1 and clock[0]['id']==1 and type(clock[0]['latest']) is int
                and 0<clock[0]['latest']<2**53)
    @classmethod
    def initialize(cls,path,bindings,*,clock=time.time):
        self=object.__new__(cls);self.path=Path(path).absolute();self.clock=clock;self._check_directory()
        bindings=tuple(bindings);require(0<len(bindings)<=32)
        require(len({b.owner_id for b in bindings})==1)
        now=self._now();rows=[];configs=set();owners=set();agents=set()
        for b in bindings:
            uid(b.owner_id);uid(b.agent_config_id);text(b.agent_principal,256)
            require(type(b.expires_at) is int and now<b.expires_at<=now+7*86400)
            oh,ah=token_hash(b.owner_token),token_hash(b.agent_token)
            require(b.agent_config_id not in configs and ah not in agents)
            configs.add(b.agent_config_id);owners.add(oh);agents.add(ah)
            rows.append((b.agent_config_id,b.owner_id,b.agent_principal,oh,ah,b.expires_at))
        require(len(owners)==1 and not owners&agents)
        fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
        with self._db(schema=False) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                for statement in DDL:db.execute(statement)
                db.execute('PRAGMA application_id='+str(APPLICATION_ID))
                db.execute('PRAGMA user_version='+str(VERSION))
                db.execute('INSERT INTO clock_state VALUES(1,?)',(now,))
                db.executemany('INSERT INTO bindings(config,owner,principal,owner_hash,agent_hash,expires) VALUES(?,?,?,?,?,?)',rows)
                self._schema(db);db.commit()
            except BaseException:db.rollback();raise
        return cls(path,clock=clock)
    @contextmanager
    def _db(self,*,schema=True):
        self._check_directory();s=self.path.lstat()
        require(stat.S_ISREG(s.st_mode) and not s.st_mode&0o077 and s.st_uid==os.getuid() and s.st_nlink==1)
        db=sqlite3.connect(self.path,timeout=5,isolation_level=None);db.row_factory=sqlite3.Row
        try:
            require(db.execute('PRAGMA journal_mode').fetchone()[0]=='delete')
            db.execute('PRAGMA secure_delete=ON');db.execute('PRAGMA synchronous=FULL');db.execute('PRAGMA foreign_keys=ON')
            if schema:self._schema(db)
            yield db
        finally:db.close()
    def _qualified_now(self,db):
        now=self._now();latest=db.execute('SELECT latest FROM clock_state WHERE id=1').fetchone()[0]
        # A rollback cannot extend a previously observed expiry or re-grant.
        # A trusted clock is still required; time between observations cannot be attested.
        require(type(latest) is int and now>=latest)
        require(db.execute('UPDATE clock_state SET latest=? WHERE id=1',(now,)).rowcount==1)
        return now
    @staticmethod
    def _purge(db,now):
        db.execute("""UPDATE requests SET envelope=NULL,result=NULL,revoked=1 WHERE revoked=0 AND
                     (expires<=? OR config IN (SELECT config FROM bindings WHERE revoked=1 OR expires<=?))""",(now,now))
    @contextmanager
    def transaction(self):
        with self._db() as db:
            # Retention commits independently: even a denied read cannot revive expiry.
            db.execute('BEGIN IMMEDIATE')
            try:self._purge(db,self._qualified_now(db));db.commit()
            except BaseException:db.rollback();raise
            db.execute('BEGIN IMMEDIATE')
            try:yield db,self._qualified_now(db)
            except BaseException:db.rollback();raise
            else:db.commit()
    def expire(self):
        """Trusted local maintenance: host must schedule it, no public route."""
        with self.transaction():pass
    def revoke_config(self,config):
        uid(config)
        with self.transaction() as (db,now):
            require(db.execute('UPDATE bindings SET revoked=1 WHERE config=?',(config,)).rowcount==1)
            self._purge(db,now)
    @staticmethod
    def _binding(db,config,candidate,role,now):
        b=db.execute('SELECT * FROM bindings WHERE config=?',(config,)).fetchone()
        require(b is not None and not b['revoked'] and b['expires']>now)
        require(role in ('owner','agent') and hmac.compare_digest(b[role+'_hash'],candidate));return b
    @classmethod
    def _request(cls,db,rid,candidate,role,now):
        uid(rid);row=db.execute('SELECT * FROM requests WHERE id=?',(rid,)).fetchone()
        require(row is not None and not row['revoked'] and row['expires']>now and row['envelope'] is not None)
        b=cls._binding(db,row['config'],candidate,role,now)
        r=parse(row['receipt'],4096);validate_receipt(r)
        e=parse(row['envelope']);validate_envelope(e)
        require(r['request_id']==rid and r['envelope_digest']==digest(e) and all(r[k]==e[k] for k in IDENT)
                and r['owner_id']==b['owner'] and r['agent_principal']==b['principal'] and r['agent_config_id']==b['config'])
        return row,r,e
    def action(self,op,candidate,body):
        # Serialize grant checks with result write/revocation; previously disclosed bytes cannot be recalled.
        with self.transaction() as (db,now):
            if op=='pairing':
                exact(body,PAIR)
                uid(body['owner_id']);uid(body['agent_config_id']);text(body['agent_principal'],256)
                b=self._binding(db,body['agent_config_id'],candidate,'owner',now)
                require(body['owner_id']==b['owner'] and body['agent_principal']==b['principal'])
                return {**body,'state':'active','expires_at':b['expires']}
            if op in ('reconcile','cancel'):
                exact(body,RECONCILE);identity(body);sha(body['envelope_digest'])
                b=self._binding(db,body['agent_config_id'],candidate,'owner',now)
                require(body['owner_id']==b['owner'] and body['agent_principal']==b['principal'])
                key=digest({k:body[k] for k in IDENT})
                prior=db.execute('SELECT * FROM requests WHERE selection_key=?',(key,)).fetchone()
                canceled=db.execute('SELECT * FROM cancellations WHERE selection_key=?',(key,)).fetchone()
                if canceled is not None:
                    require(canceled['config']==b['config'] and hmac.compare_digest(canceled['consent_digest'],body['envelope_digest']))
                    return {'state':'canceled'}
                if op=='cancel':
                    # Owner-explicit exact metadata cancellation is linearized with
                    # first prepare. Even an uncertain unseen request cannot later
                    # create a grant for this canceled selection.
                    if prior is not None:
                        r=parse(prior['receipt'],4096);validate_receipt(r)
                        require(prior['config']==b['config'] and prior['id']==r['request_id']
                                and all(body[k]==r[k] for k in RECONCILE))
                    require(db.execute('SELECT COUNT(*) FROM cancellations').fetchone()[0]<2048)
                    db.execute('INSERT INTO cancellations VALUES(?,?,?)',(key,b['config'],body['envelope_digest']))
                    if prior is not None:db.execute('UPDATE requests SET envelope=NULL,result=NULL,revoked=1 WHERE id=?',(prior['id'],))
                    return {'state':'canceled'}
                # No positive proof of absence: an earlier in-flight prepare
                # may still arrive. The owner must keep the local pending hold.
                if prior is None:return {'state':'unknown'}
                _,r,_=self._request(db,prior['id'],candidate,'owner',now)
                require(all(body[k]==r[k] for k in RECONCILE))
                return {'state':'accepted','receipt':r}
            if op=='prepare':
                validate_envelope(body);b=self._binding(db,body['agent_config_id'],candidate,'owner',now)
                require(body['owner_id']==b['owner'] and body['agent_principal']==b['principal'])
                key=digest({k:body[k] for k in IDENT})
                require(db.execute('SELECT 1 FROM cancellations WHERE selection_key=?',(key,)).fetchone() is None)
                prior=db.execute('SELECT id FROM requests WHERE selection_key=?',(key,)).fetchone()
                if prior:
                    _,r,e=self._request(db,prior['id'],candidate,'owner',now)
                    require(canonical(e)==canonical(body));return r
                require(db.execute('SELECT COUNT(*) FROM requests').fetchone()[0]<2048)
                r={**{k:body[k] for k in IDENT},'request_id':str(uuid4()),'envelope_digest':digest(body)}
                db.execute('INSERT INTO requests(id,config,selection_key,receipt,envelope,expires) VALUES(?,?,?,?,?,?)',
                           (r['request_id'],b['config'],key,canonical(r),canonical(body),min(now+86400,b['expires'])))
                return r
            if op=='resolve':
                exact(body,('request_id',));row,r,e=self._request(db,body['request_id'],candidate,'agent',now)
                db.execute('UPDATE requests SET claimed=1 WHERE id=?',(row['id'],));return e
            if op=='return':
                exact(body,RESULT);row,r,_=self._request(db,body['request_id'],candidate,'agent',now)
                require(row['claimed']==1);validate_result(body,r);raw=canonical(body)
                require(row['result'] is None or hmac.compare_digest(row['result'],raw))
                if row['result'] is None:db.execute('UPDATE requests SET result=? WHERE id=?',(raw,row['id']))
                return {'accepted':True,'request_id':r['request_id'],'result_digest':body['result_digest']}
            if op in ('result','revoke'):
                validate_receipt(body);row,r,_=self._request(db,body['request_id'],candidate,'owner',now)
                require(hmac.compare_digest(canonical(r),canonical(body)))
                if op=='revoke':
                    db.execute('UPDATE requests SET envelope=NULL,result=NULL,revoked=1 WHERE id=?',(row['id'],))
                    return {'revoked':True,'request_id':r['request_id']}
                if row['result'] is None:return {'pending':True}
                result=parse(row['result'],MAX_RESULT);validate_result(result,r);return result
            raise Denied('selected_transcript_denied')
def create_local_selected_transcript_app(store,*,enabled=False):
    """Not mounted; only loopback opt-in synthetic tests. No generic route dispatch."""
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None);app.add_middleware(_LocalOnly,max_body=MAX_WIRE)
    @app.post(PREFIX+'/{operation}')
    async def run(operation:str,request:Request):
        headers=request.headers.getlist('authorization')
        if not enabled or not isinstance(store,LocalSelectedTranscriptStore):raise HTTPException(404,'selected_transcript_unavailable')
        if len(headers)!=1 or not headers[0].startswith('Bearer '):
            raise HTTPException(401,'authentication_required',headers={'WWW-Authenticate':'Bearer'})
        try:
            candidate=token_hash(headers[0][7:]);body=parse(await request.body())
            # Exact mobile R2 wire header binds each canonical operation. It
            # is not authorization. Prepare is transactionally deduped by
            # exact selection identity and canonical body, not header alone.
            keys=request.headers.getlist('idempotency-key')
            require(len(keys)==1);sha(keys[0]);require(hmac.compare_digest(keys[0],digest(body)))
            require(operation in ('pairing','prepare','reconcile','cancel','resolve','return','result','revoke'))
            result=await run_in_threadpool(store.action,operation,candidate,body)
            return Response(canonical(result),media_type='application/json')
        except (ValueError,TypeError,KeyError,sqlite3.Error,OSError,RecursionError,UnicodeError):
            raise HTTPException(403,'selected_transcript_denied') from None
    return app
