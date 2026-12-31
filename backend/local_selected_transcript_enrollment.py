"""Explicit, disabled local pairing enrollment and metadata-only availability.

Trusted host must separately authenticate owner and agent subjects *before*
initialization. These bearer bindings are synthetic local credentials, not an
OIDC/login system. Never register this app publicly or send notifications.
"""
from dataclasses import dataclass,field
import hmac,os,re,sqlite3,time
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException,Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from .selected_transcript_transport import (LocalSelectedTranscriptStore,DDL,APPLICATION_ID,
    PAIR,RECEIPT,MAX_WIRE,canonical,digest,parse,token_hash,uid,sha,exact,text,require,
    validate_receipt,validate_result,create_local_selected_transcript_app)

PREFIX='/v1/selected-transcript-enrollment'
VERSION=3
MAX_CONFIGS=32
MAX_GRANTS=128
MAX_TERM=7*86400
CONFIRM_WINDOW=600
PAGE=16
GRANT=PAIR+('enrollment_id',)
STATES=('pending_agent','pending_owner','active','canceled','expired')
ENROLLMENT_DDL=DDL+(
    "CREATE TABLE enrollment_owner(owner TEXT PRIMARY KEY, bearer_hash TEXT NOT NULL UNIQUE)",
    "CREATE TABLE enrollment_agents(principal TEXT PRIMARY KEY, bearer_hash TEXT NOT NULL UNIQUE)",
    "CREATE TABLE enrollment(config TEXT PRIMARY KEY, enrollment_id TEXT NOT NULL UNIQUE, owner TEXT NOT NULL REFERENCES enrollment_owner(owner), principal TEXT NOT NULL REFERENCES enrollment_agents(principal), duration INTEGER NOT NULL CHECK(duration BETWEEN 60 AND 604800), confirm_by INTEGER NOT NULL, expires INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL CHECK(state IN('pending_agent','pending_owner','active','canceled','expired')))",
)

@dataclass(frozen=True)
class VerifiedAgent:
    principal:str
    token:str=field(repr=False)

def principal(value):
    # Stable, already authenticated connector subject, not display-name authority.
    text(value,256);require(re.fullmatch(r'[A-Za-z0-9_.:@-]+',value,re.ASCII) is not None)

class LocalEnrollmentStore(LocalSelectedTranscriptStore):
    """Version 3 has explicit fresh initialization; no migration of v2.
    Same transaction and clock guard as selected-transcript grants.
    All pairing state is metadata, not a meeting or model result.
    """
    @staticmethod
    def _schema(db):
        require(db.execute('PRAGMA application_id').fetchone()[0]==APPLICATION_ID
                and db.execute('PRAGMA user_version').fetchone()[0]==VERSION)
        rows=db.execute("SELECT type,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'").fetchall()
        require(len(rows)==len(ENROLLMENT_DDL) and {r['sql'] for r in rows}==set(ENROLLMENT_DDL)
                and all(r['type']=='table' for r in rows))
        require(db.execute('PRAGMA foreign_keys').fetchone()[0]==1
                and db.execute('PRAGMA synchronous').fetchone()[0]==2
                and db.execute('PRAGMA secure_delete').fetchone()[0]==1)
        clock=db.execute('SELECT id,latest FROM clock_state').fetchall()
        require(len(clock)==1 and clock[0]['id']==1 and type(clock[0]['latest']) is int and 0<clock[0]['latest']<2**53)
        owner=db.execute('SELECT owner,bearer_hash FROM enrollment_owner').fetchall()
        agents=db.execute('SELECT principal,bearer_hash FROM enrollment_agents').fetchall()
        require(len(owner)==1 and 0<len(agents)<=MAX_CONFIGS)
        uid(owner[0]['owner']);sha(owner[0]['bearer_hash'])
        for a in agents:principal(a['principal']);sha(a['bearer_hash'])
        require(all(not hmac.compare_digest(a['bearer_hash'],owner[0]['bearer_hash']) for a in agents))
    @classmethod
    def initialize(cls,*_a,**_kw):
        # Cannot use the legacy prebound initializer for this schema.
        raise ValueError('explicit_verified_enrollment_required')
    @classmethod
    def initialize_unpaired(cls,path,owner_id,owner_token,agents,*,clock=time.time):
        self=object.__new__(cls);self.path=Path(path).absolute();self.clock=clock;self._check_directory()
        uid(owner_id);oh=token_hash(owner_token);agents=tuple(agents);require(0<len(agents)<=MAX_CONFIGS)
        rows=[];subjects=set();hashes={oh}
        for a in agents:
            require(type(a) is VerifiedAgent);principal(a.principal);ah=token_hash(a.token)
            require(a.principal not in subjects and ah not in hashes)
            rows.append((a.principal,ah));subjects.add(a.principal);hashes.add(ah)
        now=self._now()
        fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
        with self._db(schema=False) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                for statement in ENROLLMENT_DDL:db.execute(statement)
                db.execute('PRAGMA application_id='+str(APPLICATION_ID))
                db.execute('PRAGMA user_version='+str(VERSION))
                db.execute('INSERT INTO clock_state VALUES(1,?)',(now,))
                db.execute('INSERT INTO enrollment_owner VALUES(?,?)',(owner_id,oh))
                db.executemany('INSERT INTO enrollment_agents VALUES(?,?)',rows)
                self._schema(db);db.commit()
            except BaseException:db.rollback();raise
        return cls(path,clock=clock)
    @staticmethod
    def _purge(db,now):
        LocalSelectedTranscriptStore._purge(db,now)
        db.execute("UPDATE enrollment SET state='expired' WHERE state IN ('pending_agent','pending_owner') AND confirm_by<=?",(now,))
        db.execute("UPDATE enrollment SET state='expired' WHERE state='active' AND expires<=?",(now,))
        db.execute("UPDATE enrollment SET state='canceled' WHERE state='active' AND config IN (SELECT config FROM bindings WHERE revoked=1)")
    @staticmethod
    def _owner(db,owner,candidate):
        uid(owner);row=db.execute('SELECT bearer_hash FROM enrollment_owner WHERE owner=?',(owner,)).fetchone()
        require(row is not None and hmac.compare_digest(row['bearer_hash'],candidate));return row['bearer_hash']
    @staticmethod
    def _agent(db,subject,candidate=None):
        principal(subject);row=db.execute('SELECT bearer_hash FROM enrollment_agents WHERE principal=?',(subject,)).fetchone()
        require(row is not None and (candidate is None or hmac.compare_digest(row['bearer_hash'],candidate)))
        return row['bearer_hash']
    @classmethod
    def _binding(cls,db,config,candidate,role,now):
        b=LocalSelectedTranscriptStore._binding(db,config,candidate,role,now)
        slot=db.execute("SELECT * FROM enrollment WHERE config=?",(config,)).fetchone()
        require(slot is not None and slot['state']=='active' and slot['owner']==b['owner']
                and slot['principal']==b['principal'] and slot['expires']==b['expires'])
        require(hmac.compare_digest(cls._owner(db,b['owner'],b['owner_hash']),b['owner_hash'])
                and hmac.compare_digest(cls._agent(db,b['principal']),b['agent_hash']))
        return b
    @staticmethod
    def _pair(body):
        uid(body['owner_id']);uid(body['agent_config_id']);principal(body['agent_principal'])
    @classmethod
    def _slot(cls,db,body):
        exact(body,GRANT);cls._pair(body);uid(body['enrollment_id'])
        row=db.execute('SELECT * FROM enrollment WHERE config=?',(body['agent_config_id'],)).fetchone()
        require(row is not None and row['enrollment_id']==body['enrollment_id'] and row['owner']==body['owner_id'] and row['principal']==body['agent_principal'])
        return row
    @staticmethod
    def _status(row):
        return {'owner_id':row['owner'],'agent_config_id':row['config'],'agent_principal':row['principal'],
                'enrollment_id':row['enrollment_id'],'state':row['state'],'confirm_by':row['confirm_by'],
                'expires_at':row['expires'],'duration_seconds':row['duration']}
    def enrollment_action(self,op,candidate,body):
        with self.transaction() as (db,now):
            if op in ('lookup','cancel-proposal'):
                exact(body,PAIR+('duration_seconds',));self._pair(body)
                self._owner(db,body['owner_id'],candidate);self._agent(db,body['agent_principal'])
                duration=body['duration_seconds'];require(type(duration) is int and 60<=duration<=MAX_TERM)
                cfg=body['agent_config_id'];old=db.execute('SELECT * FROM enrollment WHERE config=?',(cfg,)).fetchone()
                if old is not None:
                    require(old['owner']==body['owner_id'] and old['principal']==body['agent_principal'] and old['duration']==duration)
                    if op=='lookup':return {'state':'found','slot':self._status(old)}
                    if old['state']=='active':
                        require(db.execute('UPDATE bindings SET revoked=1 WHERE config=?',(cfg,)).rowcount==1)
                        self._purge(db,now)
                    if old['state']!='canceled':db.execute("UPDATE enrollment SET state='canceled' WHERE config=?",(cfg,))
                else:
                    if op=='lookup':return {'state':'unknown'}
                    # Explicit owner cancellation may win before a delayed
                    # initial begin reaches the server. Persist a metadata-only
                    # immutable tombstone; exact late begin returns canceled.
                    require(db.execute('SELECT COUNT(*) FROM enrollment').fetchone()[0]<MAX_GRANTS)
                    require(db.execute('SELECT 1 FROM bindings WHERE config=?',(cfg,)).fetchone() is None)
                    db.execute("INSERT INTO enrollment(config,enrollment_id,owner,principal,duration,confirm_by,state) VALUES(?,?,?,?,?,?,'canceled')",
                               (cfg,str(uuid4()),body['owner_id'],body['agent_principal'],duration,now+CONFIRM_WINDOW))
                return self._status(db.execute('SELECT * FROM enrollment WHERE config=?',(cfg,)).fetchone())
            if op=='begin':
                exact(body,PAIR+('duration_seconds',));self._pair(body)
                self._owner(db,body['owner_id'],candidate);self._agent(db,body['agent_principal'])
                duration=body['duration_seconds'];require(type(duration) is int and 60<=duration<=MAX_TERM)
                cfg=body['agent_config_id'];old=db.execute('SELECT * FROM enrollment WHERE config=?',(cfg,)).fetchone()
                if old is not None:
                    require(old['owner']==body['owner_id'] and old['principal']==body['agent_principal'] and old['duration']==duration)
                    return self._status(old)
                require(db.execute('SELECT COUNT(*) FROM enrollment').fetchone()[0]<MAX_GRANTS)
                # One pending/active configuration per trusted agent credential;
                # a revoked/expired active binding may never be re-used.
                require(db.execute("SELECT 1 FROM enrollment WHERE principal=? AND state IN ('pending_agent','pending_owner','active')",(body['agent_principal'],)).fetchone() is None)
                ah=self._agent(db,body['agent_principal'])
                require(db.execute('SELECT 1 FROM bindings WHERE agent_hash=? OR config=?',(ah,cfg)).fetchone() is None)
                db.execute("INSERT INTO enrollment(config,enrollment_id,owner,principal,duration,confirm_by,state) VALUES(?,?,?,?,?,?,'pending_agent')",
                           (cfg,str(uuid4()),body['owner_id'],body['agent_principal'],duration,now+CONFIRM_WINDOW))
                return self._status(db.execute('SELECT * FROM enrollment WHERE config=?',(cfg,)).fetchone())
            if op=='invitations':
                exact(body,('agent_principal',));self._agent(db,body['agent_principal'],candidate)
                rows=db.execute("SELECT * FROM enrollment WHERE principal=? AND state IN ('pending_agent','pending_owner') AND confirm_by>? ORDER BY config LIMIT ?",(body['agent_principal'],now,PAGE+1)).fetchall()
                return {'invitations':[self._status(r) for r in rows[:PAGE]],'more':len(rows)>PAGE}
            if op in ('accept','confirm','status','cancel'):
                row=self._slot(db,body);state=row['state'];cfg=row['config']
                if op=='accept':
                    self._agent(db,row['principal'],candidate)
                    require(state in ('pending_agent','pending_owner') and row['confirm_by']>now)
                    if state=='pending_agent':db.execute("UPDATE enrollment SET state='pending_owner' WHERE config=? AND state='pending_agent'",(cfg,))
                else:
                    oh=self._owner(db,row['owner'],candidate)
                    if op=='confirm':
                        if state=='active':self._binding(db,cfg,candidate,'owner',now)
                        else:
                            require(state=='pending_owner' and row['confirm_by']>now)
                            ah=self._agent(db,row['principal']);expire=now+row['duration']
                            require(db.execute('SELECT COUNT(*) FROM bindings').fetchone()[0]<MAX_CONFIGS)
                            db.execute('INSERT INTO bindings(config,owner,principal,owner_hash,agent_hash,expires) VALUES(?,?,?,?,?,?)',(cfg,row['owner'],row['principal'],oh,ah,expire))
                            require(db.execute("UPDATE enrollment SET state='active',expires=? WHERE config=? AND state='pending_owner'",(expire,cfg)).rowcount==1)
                    elif op=='cancel':
                        if state=='active':
                            require(db.execute('UPDATE bindings SET revoked=1 WHERE config=?',(cfg,)).rowcount==1)
                            self._purge(db,now)
                        if state!='canceled':
                            db.execute("UPDATE enrollment SET state='canceled' WHERE config=?",(cfg,))
                return self._status(db.execute('SELECT * FROM enrollment WHERE config=?',(cfg,)).fetchone())
            if op=='agent-available':
                exact(body,PAIR);self._pair(body)
                b=self._binding(db,body['agent_config_id'],candidate,'agent',now)
                require(b['owner']==body['owner_id'] and b['principal']==body['agent_principal'])
                rows=db.execute("SELECT id FROM requests WHERE config=? AND revoked=0 AND expires>? AND envelope IS NOT NULL AND result IS NULL ORDER BY id LIMIT ?",(b['config'],now,PAGE+1)).fetchall()
                handles=[]
                for row in rows[:PAGE]:
                    _,r,_=self._request(db,row['id'],candidate,'agent',now);handles.append(r)
                return {'requests':handles,'more':len(rows)>PAGE}
            if op=='owner-result-available':
                validate_receipt(body);row,r,_=self._request(db,body['request_id'],candidate,'owner',now)
                require(hmac.compare_digest(canonical(r),canonical(body)))
                if row['result'] is None:return {'request_id':r['request_id'],'state':'pending'}
                result=parse(row['result']);validate_result(result,r)
                return {'request_id':r['request_id'],'state':'ready','result_digest':result['result_digest']}
            require(False)

def create_local_enrollment_app(store,*,enabled=False):
    """Unmounted local-only app; existing selected wire retained exactly."""
    app=create_local_selected_transcript_app(store,enabled=enabled is True and isinstance(store,LocalEnrollmentStore))
    @app.post(PREFIX+'/{operation}')
    async def run(operation:str,request:Request):
        if enabled is not True or not isinstance(store,LocalEnrollmentStore):raise HTTPException(404,'selected_transcript_unavailable')
        headers=request.headers.getlist('authorization')
        if len(headers)!=1 or not headers[0].startswith('Bearer '):
            raise HTTPException(401,'authentication_required',headers={'WWW-Authenticate':'Bearer'})
        try:
            candidate=token_hash(headers[0][7:]);body=parse(await request.body())
            keys=request.headers.getlist('idempotency-key');require(len(keys)==1);sha(keys[0]);require(hmac.compare_digest(keys[0],digest(body)))
            require(operation in ('begin','lookup','cancel-proposal','invitations','accept','confirm','status','cancel','agent-available','owner-result-available'))
            value=await run_in_threadpool(store.enrollment_action,operation,candidate,body)
            return Response(canonical(value),media_type='application/json')
        except (ValueError,TypeError,KeyError,sqlite3.Error,OSError,RecursionError,UnicodeError):
            raise HTTPException(403,'selected_transcript_denied') from None
    return app
