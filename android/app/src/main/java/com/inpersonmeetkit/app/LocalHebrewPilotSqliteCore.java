package com.inpersonmeetkit.app;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Pure transactional engine for the unregistered Android adapter and actual
 * host SQLite reference. Evidence must be independently trusted, not raw
 * user input, display names, package strings, credentials or test gate.
 * No production caller, microphone, upload, agent or UI. */
final class LocalHebrewPilotSqliteCore implements Authority,Journal,ProductLocalAudioWitness.Store {
    static final int MAX_EVENTS=2048,MAX_PAYLOAD=8192;
    private static final int MAGIC=0x4d4d5351,SCHEMA=1,NONE=0,DISCONNECT=1,RETIRE=2;
    interface Driver {
        void begin()throws Exception;
        void finish(boolean commit)throws Exception;
        int exec(String sql,Object... args)throws Exception;
        List<Object[]> query(String sql,int max,Object... args)throws Exception;
    }
    interface Evidence {
        Environment current()throws Exception;
        /** Read-only authenticated, fresh exact local event; driver consumes nonce. */
        boolean authenticLocal(Gesture gesture,Identity expected)throws Exception;
        Witness originalWitness(String meeting)throws Exception;
    }
    interface Work<T>{T run()throws Exception;}
    private final Driver db;private final Evidence evidence;private final Identity bound;
    LocalHebrewPilotSqliteCore(Driver driver,Evidence evidence,Identity expected){
        db=Objects.requireNonNull(driver);this.evidence=Objects.requireNonNull(evidence);bound=Objects.requireNonNull(expected);
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("local_pilot_sqlite_held");}
    /** Existing SQLite file must already be rollback-journal format. A WAL
     * header is held BEFORE read-write open/config; never convert prior mode.
     * This is only the header gate; native schema/quick/fk checks still apply. */
    static void requireRollbackHeader(byte[] header,long fileBytes)throws IOException{
        byte[] magic=new byte[]{83,81,76,105,116,101,32,102,111,114,109,97,116,32,51,0};
        need(header!=null&&header.length==100&&header[18]==1&&header[19]==1);
        for(int i=0;i<magic.length;i++)need(header[i]==magic[i]);
        int page=((header[16]&255)<<8)|(header[17]&255);if(page==1)page=65536;
        need(page>=512&&page<=65536&&(page&(page-1))==0&&fileBytes>=page&&fileBytes%page==0);
    }
    private static boolean binding(Identity a,Identity b){return a!=null&&b!=null&&a.owner.equals(b.owner)&&a.installation.equals(b.installation)&&a.packageName.equals(b.packageName)&&a.artifactSha.equals(b.artifactSha)&&a.signerSha.equals(b.signerSha);}
    private Object[] one(String sql,Object... args)throws Exception{List<Object[]> rows=db.query(sql,2,args);need(rows.size()==1);return rows.get(0);}
    private long number(String sql,Object... args)throws Exception{Object[] r=one(sql,args);need(r.length==1&&r[0] instanceof Long);return (Long)r[0];}
    private String text(String sql,Object... args)throws Exception{Object[] r=one(sql,args);need(r.length==1&&r[0] instanceof String);return (String)r[0];}
    private static long num(Object o)throws IOException{need(o instanceof Long);return (Long)o;}
    private static String txt(Object o)throws IOException{need(o instanceof String);return (String)o;}
    private static byte[] bytes(Object o,int max)throws IOException{need(o instanceof byte[]&&((byte[])o).length>0&&((byte[])o).length<=max);return (byte[])o;}
    private void durability()throws Exception{
        need(number("PRAGMA synchronous")==2&&number("PRAGMA foreign_keys")==1&&"delete".equalsIgnoreCase(text("PRAGMA journal_mode")));
    }
    private Set<String> schema()throws Exception{
        Set<String>s=new HashSet<>();for(Object[] r:db.query("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'",32)){need(r.length==1&&s.add(txt(r[0])));}return s;
    }
    private void verifySchema()throws Exception{
        need(number("PRAGMA user_version")==LocalHebrewPilotSqliteSchema.VERSION&&number("PRAGMA application_id")==LocalHebrewPilotSqliteSchema.APPLICATION_ID&&schema().equals(new HashSet<>(Arrays.asList(LocalHebrewPilotSqliteSchema.DDL))));
    }
    private Thread commitReader;
    private <T>T tx(boolean existing,Work<T> work)throws Exception{
        need(commitReader==null); // no nested mutation/transaction while publication fence owns DB
        durability();db.begin();boolean success=false;
        try{durability();if(existing)verifySchema();T value=work.run();durability();success=true;return value;}
        finally{db.finish(success);}
    }
    private <T>T readTx(Work<T> work)throws Exception{
        if(commitReader!=null){need(commitReader==Thread.currentThread());return work.run();}
        return tx(true,work);
    }
    /** Existing SQLite IMMEDIATE/exclusive transaction fences other writers
     * through a synchronous sidecar commit. Only explicit read APIs may
     * re-enter on this exact thread; no mutation can nest in the fence. */
    synchronized <T>T withCurrentReadFence(State expected,ProductLocalAudioWitness packet,Work<T> work)throws Exception{
        need(expected!=null&&packet!=null&&work!=null&&expected.phase==Phase.ACTIVE);
        return tx(true,()->{
            checkCommit(expected,packet);commitReader=Thread.currentThread();
            try{T result=work.run();checkCommit(expected,packet);return result;}
            finally{commitReader=null;}
        });
    }
    private void checkCommit(State expected,ProductLocalAudioWitness packet)throws Exception{
        Header h=header();usable(h);Environment e=allowed(h);need(e.idle&&h.state!=null&&expected.same(h.state)&&expected.identity.same(e.identity)&&expected.pack.same(e.pack));
        ProductLocalAudioWitness recorded=readPacket(h,packet.original.meeting);
        need(recorded!=null&&Arrays.equals(recorded.bytes(),packet.bytes())&&expected.identity.sameLocalOwner(recorded.original));
    }
    private static String digest(byte[] b)throws Exception{
        StringBuilder s=new StringBuilder(64);for(byte x:MessageDigest.getInstance("SHA-256").digest(b))s.append(String.format(Locale.ROOT,"%02x",x&255));return s.toString();
    }
    private static void identity(DataOutputStream o,Identity i)throws IOException{
        o.writeUTF(i.owner);o.writeUTF(i.installation);o.writeUTF(i.packageName);o.writeUTF(i.artifactSha);o.writeUTF(i.signerSha);o.writeLong(i.authorityEpoch);
    }
    private static Identity identity(DataInputStream i)throws IOException{return new Identity(i.readUTF(),i.readUTF(),CHANNEL,i.readUTF(),i.readUTF(),i.readUTF(),i.readLong());}
    private static String bindingSha(Identity i)throws Exception{
        ByteArrayOutputStream b=new ByteArrayOutputStream();try(DataOutputStream o=new DataOutputStream(b)){o.writeUTF(i.owner);o.writeUTF(i.installation);o.writeUTF(i.packageName);o.writeUTF(i.artifactSha);o.writeUTF(i.signerSha);}return digest(b.toByteArray());
    }
    private static void state(DataOutputStream o,State s)throws IOException{
        o.writeBoolean(s!=null);if(s==null)return;o.writeLong(s.revision);o.writeUTF(s.phase.name());o.writeBoolean(s.identity!=null);if(s.identity!=null)identity(o,s.identity);
        o.writeBoolean(s.pack!=null);if(s.pack!=null){o.writeUTF(s.pack.packInstallId);o.writeUTF(s.pack.receiptSha);}
    }
    private static State state(DataInputStream i)throws IOException{
        if(!i.readBoolean())return null;long r=i.readLong();Phase p;try{p=Phase.valueOf(i.readUTF());}catch(IllegalArgumentException bad){throw new IOException("local_pilot_sqlite_held");}
        Identity owner=i.readBoolean()?identity(i):null;Pack pack=i.readBoolean()?new Pack(owner,i.readUTF(),i.readUTF(),MODEL,AAR):null;
        need(r>0);return decodeJournalMetadata(r,p,owner,pack);
    }
    private static final class Header {
        final Identity binding;final long sequence,observed,retired;final boolean held;final State state;final int pending;final long pendingEpoch,pendingRevision;final String pendingNonce;
        Header(Identity b,long seq,long seen,long closed,boolean held,State s,int pending,long epoch,long rev,String nonce)throws Exception{
            need(b!=null&&seq>=0&&seen>=b.authorityEpoch&&closed>=0&&closed<=seen&&(s==null||s.revision>0&&(s.identity==null||binding(b,s.identity)&&s.identity.authorityEpoch<=seen)));
            need(pending>=NONE&&pending<=RETIRE);
            if(pending==NONE)need(epoch==0&&rev==0&&"".equals(nonce));
            else {need(epoch>closed&&epoch<=seen&&rev==(s==null?0:s.revision));if(pending==DISCONNECT)id(nonce);else need("".equals(nonce));}
            binding=b;sequence=seq;observed=seen;retired=closed;this.held=held;state=s;this.pending=pending;pendingEpoch=epoch;pendingRevision=rev;pendingNonce=nonce;
        }
        long rev(){return state==null?0:state.revision;}
        Header next(long seen,long closed,boolean hold,State s,int kind,long epoch,long rev,String nonce)throws Exception{
            need(seen>=observed&&closed>=retired&&(!held||hold));return new Header(binding,Math.addExact(sequence,1),seen,closed,hold,s,kind,epoch,rev,nonce);
        }
        Header steady(long seen,long closed,boolean hold,State s)throws Exception{return next(seen,closed,hold,s,NONE,0,0,"");}
    }
    private static byte[] encode(Header h)throws Exception{
        ByteArrayOutputStream b=new ByteArrayOutputStream();try(DataOutputStream o=new DataOutputStream(b)){
            o.writeInt(MAGIC);o.writeInt(SCHEMA);identity(o,h.binding);o.writeLong(h.sequence);o.writeLong(h.observed);o.writeLong(h.retired);o.writeBoolean(h.held);state(o,h.state);
            o.writeInt(h.pending);o.writeLong(h.pendingEpoch);o.writeLong(h.pendingRevision);o.writeUTF(h.pendingNonce);
        }byte[] out=b.toByteArray();need(out.length>0&&out.length<=MAX_PAYLOAD);return out;
    }
    private static Header decode(byte[] raw)throws Exception{
        need(raw!=null&&raw.length>0&&raw.length<=MAX_PAYLOAD);
        try(DataInputStream i=new DataInputStream(new ByteArrayInputStream(raw))){
            need(i.readInt()==MAGIC&&i.readInt()==SCHEMA);Header h=new Header(identity(i),i.readLong(),i.readLong(),i.readLong(),i.readBoolean(),state(i),i.readInt(),i.readLong(),i.readLong(),i.readUTF());
            need(i.read()==-1&&Arrays.equals(raw,encode(h)));return h;
        }
    }
    private Header header()throws Exception{
        Object[] r=one("SELECT sequence,observed_epoch,retired_epoch,held,pending_kind,journal_revision,binding_sha,length(payload),payload,payload_sha FROM pilot_owner WHERE id=1 AND length(payload)<=8192");
        need(r.length==10);byte[] raw=bytes(r[8],MAX_PAYLOAD);need(num(r[7])==raw.length&&digest(raw).equals(txt(r[9])));
        Header h=decode(raw);need(binding(bound,h.binding)&&h.sequence==num(r[0])&&h.observed==num(r[1])&&h.retired==num(r[2])&&(h.held?1:0)==num(r[3])&&h.pending==num(r[4])&&h.rev()==num(r[5])&&bindingSha(h.binding).equals(txt(r[6])));return h;
    }
    private void update(Header old,Header next)throws Exception{
        byte[] raw=encode(next);need(db.exec("UPDATE pilot_owner SET sequence=?,observed_epoch=?,retired_epoch=?,held=?,pending_kind=?,journal_revision=?,payload=?,payload_sha=? WHERE id=1 AND sequence=?",next.sequence,next.observed,next.retired,next.held?1:0,next.pending,next.rev(),raw,digest(raw),old.sequence)==1);
        need(Arrays.equals(raw,encode(header())));
    }
    synchronized void initializeNew()throws Exception{
        tx(false,()->{
            need(number("PRAGMA user_version")==0&&number("PRAGMA application_id")==0&&schema().isEmpty());
            Environment e=evidence.current();need(e!=null&&bound.same(e.identity)&&e.idle);
            for(String ddl:LocalHebrewPilotSqliteSchema.DDL)db.exec(ddl);
            db.exec("PRAGMA application_id="+LocalHebrewPilotSqliteSchema.APPLICATION_ID);db.exec("PRAGMA user_version="+LocalHebrewPilotSqliteSchema.VERSION);
            Header h=new Header(bound,0,bound.authorityEpoch,0,false,null,NONE,0,0,"");byte[] raw=encode(h);
            need(db.exec("INSERT INTO pilot_owner VALUES(1,0,?,0,0,0,0,?,?,?)",h.observed,bindingSha(bound),raw,digest(raw))==1);
            verifySchema();need(Arrays.equals(raw,encode(header())));return null;
        });
    }
    private static boolean meetingAction(Action a){return a==Action.NORMAL_CAPTURE_START||a==Action.TRANSCRIBE_LOCAL||a==Action.REOPEN_LOCAL;}
    private static final class Event {
        final String nonce,meeting;final Action action;final long epoch,rev;
        Event(String n,Action a,String m,long e,long r)throws Exception{nonce=id(n);need(a!=null&&e>0&&r>=0);action=a;need(meetingAction(a)==(m!=null));meeting=m==null?"":id(m);epoch=e;rev=r;}
        String sha()throws Exception{ByteArrayOutputStream b=new ByteArrayOutputStream();try(DataOutputStream o=new DataOutputStream(b)){o.writeUTF(nonce);o.writeUTF(action.name());o.writeUTF(meeting);o.writeLong(epoch);o.writeLong(rev);}return digest(b.toByteArray());}
        boolean capture(CaptureAdmission a){return a!=null&&action==Action.NORMAL_CAPTURE_START&&nonce.equals(a.beginNonce)&&meeting.equals(a.meeting)&&epoch==a.authorityEpoch&&rev==a.activationRevision;}
    }
    private static Event event(Object[] r,Header h)throws Exception{
        need(r.length==6);Action a;try{a=Action.valueOf(txt(r[1]));}catch(IllegalArgumentException e){throw new IOException("local_pilot_sqlite_held");}
        String m=txt(r[2]);Event x=new Event(txt(r[0]),a,m.isEmpty()?null:m,num(r[3]),num(r[4]));
        need(x.epoch>=h.binding.authorityEpoch&&x.epoch<=h.observed&&x.rev<=h.rev()&&x.sha().equals(txt(r[5])));return x;
    }
    private Event event(Header h,String nonce)throws Exception{
        List<Object[]> rows=db.query("SELECT nonce,action,meeting,epoch,state_revision,event_sha FROM pilot_event WHERE nonce=?",2,nonce);need(rows.size()<=1);return rows.isEmpty()?null:event(rows.get(0),h);
    }
    private boolean setupAt(Header h,long epoch,long rev)throws Exception{
        List<Object[]> rows=db.query("SELECT nonce,action,meeting,epoch,state_revision,event_sha FROM pilot_event WHERE action='ENABLE_LOCAL' AND epoch=? AND state_revision=? LIMIT 2049",MAX_EVENTS+1,epoch,rev);
        need(rows.size()<=MAX_EVENTS);for(Object[] r:rows)event(r,h);return !rows.isEmpty();
    }
    private void insert(Header h,Event e)throws Exception{
        need(number("SELECT count(*) FROM pilot_event")<MAX_EVENTS&&event(h,e.nonce)==null);
        need(db.exec("INSERT INTO pilot_event VALUES(?,1,?,?,?,?,?)",e.nonce,e.action.name(),e.meeting,e.epoch,e.rev,e.sha())==1);
    }
    synchronized void verifyExisting()throws Exception{
        tx(true,()->{
            need("ok".equals(text("PRAGMA quick_check"))&&db.query("PRAGMA foreign_key_check",1).isEmpty());
            Header h=header();List<Object[]> rows=db.query("SELECT nonce,action,meeting,epoch,state_revision,event_sha FROM pilot_event LIMIT 2049",MAX_EVENTS+1);need(rows.size()<=MAX_EVENTS);
            for(Object[] r:rows)event(r,h);
            List<Object[]> finishes=db.query("SELECT meeting FROM pilot_finish LIMIT 2049",MAX_EVENTS+1);need(finishes.size()<=MAX_EVENTS);
            for(Object[] r:finishes){need(r.length==1);need(readPacket(h,txt(r[0]))!=null);}return null;
        });
    }
    private void usable(Header h)throws Exception{need(!h.held&&h.pending==NONE);}
    private Environment allowed(Header h)throws Exception{
        Environment e=evidence.current();need(e!=null&&binding(bound,e.identity)&&e.identity.authorityEpoch>=Math.max(bound.authorityEpoch,h.observed)&&e.identity.authorityEpoch>h.retired);return e;
    }
    private static boolean sameEnv(Environment a,Environment b){return a.identity.same(b.identity)&&a.idle==b.idle&&(a.pack==null?b.pack==null:a.pack.same(b.pack));}
    /** Read-only durable bootstrap evidence; never grants owner or pack. */
    static final class EpochStatus {
        final Identity binding;final long observed,retired;final boolean held;final int pending;final State state;
        private EpochStatus(Header h){binding=h.binding;observed=h.observed;retired=h.retired;held=h.held;pending=h.pending;state=h.state;}
    }
    synchronized EpochStatus epochStatus()throws Exception{return readTx(()->new EpochStatus(header()));}
    @Override public synchronized Environment current()throws Exception{return readTx(()->{Header h=header();usable(h);Environment a=allowed(h),b=allowed(h);need(sameEnv(a,b));return b;});}
    @Override public synchronized State read()throws Exception{return readTx(()->{Header h=header();usable(h);return h.state;});}
    private boolean authentic(Header h,Gesture g,Identity expected)throws Exception{
        usable(h);Environment e=allowed(h);need(expected.same(e.identity)&&meetingAction(g.action)==(g.meeting!=null));
        if(meetingAction(g.action)){
            need(h.state!=null&&h.state.phase==Phase.ACTIVE&&h.state.identity.same(e.identity)&&h.state.pack.same(e.pack));
            if(g.action!=Action.NORMAL_CAPTURE_START)need(e.idle);
        }else if(g.action==Action.ENABLE_LOCAL)need(e.idle);
        if(event(h,g.nonce)!=null||g.action==Action.NORMAL_CAPTURE_START&&number("SELECT count(*) FROM pilot_event WHERE action='NORMAL_CAPTURE_START' AND meeting=?",g.meeting)!=0||!evidence.authenticLocal(g,expected))return false;
        need(sameEnv(e,allowed(h)));return true;
    }
    @Override public synchronized boolean consumeCapture(Gesture g,Identity expected,CaptureFence fence)throws Exception{
        if(g==null||g.source!=Source.LOCAL_OWNER_UI||g.action!=Action.NORMAL_CAPTURE_START||expected==null||fence==null||!fence.current())return false;
        return tx(true,()->{
            Header h=header();if(!fence.current()||!authentic(h,g,expected))return false;
            need(fence.current());Event e=new Event(g.nonce,g.action,g.meeting,expected.authorityEpoch,h.rev());insert(h,e);
            update(h,h.steady(Math.max(h.observed,e.epoch),h.retired,false,h.state));
            need(fence.current()&&fence.claim());return true;
        });
    }
    @Override public synchronized boolean consume(Gesture g,Identity expected)throws Exception{
        if(g==null||g.source!=Source.LOCAL_OWNER_UI||expected==null)return false;
        if(g.action!=Action.DISCONNECT_LOCAL)return tx(true,()->{
            Header h=header();if(!authentic(h,g,expected))return false;
            Event e=new Event(g.nonce,g.action,g.meeting,expected.authorityEpoch,h.rev());insert(h,e);
            update(h,h.steady(Math.max(h.observed,e.epoch),h.retired,false,h.state));return true;
        });
        // Durable pending intent precedes an authenticated disconnect consumption.
        // Cold pending denies; only this live exact continuation can clear it.
        Header staged=tx(true,()->{
            Header h=header();if(!authentic(h,g,expected))return null;
            Header p=h.next(Math.max(h.observed,expected.authorityEpoch),h.retired,false,h.state,DISCONNECT,expected.authorityEpoch,h.rev(),g.nonce);
            update(h,p);return p;
        });
        if(staged==null)return false;
        return tx(true,()->{
            Header h=header();need(!h.held&&Arrays.equals(encode(h),encode(staged))&&h.pending==DISCONNECT&&expected.same(allowed(h).identity));
            Event e=new Event(g.nonce,g.action,null,h.pendingEpoch,h.pendingRevision);insert(h,e);
            // Nonce receipt and epoch retirement atomically committed together.
            update(h,h.steady(h.observed,Math.max(h.retired,e.epoch),false,h.state));return true;
        });
    }
    @Override public synchronized void retire(Identity previous)throws Exception{
        Header staged=tx(true,()->{
            Header h=header();usable(h);need(binding(bound,previous)&&previous.authorityEpoch<=h.observed);
            if(previous.authorityEpoch<=h.retired)return null;
            Header p=h.next(h.observed,h.retired,false,h.state,RETIRE,previous.authorityEpoch,h.rev(),"");update(h,p);return p;
        });
        if(staged!=null)tx(true,()->{Header h=header();need(!h.held&&h.pending==RETIRE&&Arrays.equals(encode(h),encode(staged)));update(h,h.steady(h.observed,h.pendingEpoch,false,h.state));return null;});
    }
    @Override public synchronized void holdUnknownPilot()throws Exception{
        tx(true,()->{Header h=header();if(!h.held)update(h,h.next(h.observed,h.retired,true,h.state,h.pending,h.pendingEpoch,h.pendingRevision,h.pendingNonce));return null;});
    }
    @Override public synchronized boolean compareAndSet(long rev,State next)throws Exception{
        return tx(true,()->{
            Header h=header();usable(h);if(h.rev()!=rev)return false;
            need(next!=null&&next.revision==Math.addExact(rev,1));
            long seen=h.observed;
            switch(next.phase){
                case PREPARING:{Environment e=allowed(h);need(next.identity.same(e.identity)&&next.pack==null&&e.idle&&setupAt(h,e.identity.authorityEpoch,rev));seen=Math.max(seen,e.identity.authorityEpoch);break;}
                case ACTIVE:{Environment e=allowed(h);need(h.state!=null&&h.state.phase==Phase.PREPARING&&h.state.identity.same(next.identity)&&next.identity.same(e.identity)&&next.pack.same(e.pack)&&e.idle&&setupAt(h,e.identity.authorityEpoch,rev-1));seen=Math.max(seen,e.identity.authorityEpoch);break;}
                case REVOKED:{need(next.identity==null&&next.pack==null);if(h.state!=null&&h.state.phase==Phase.ACTIVE)need(h.state.identity.authorityEpoch<=h.retired);break;}
                default:throw new IOException("local_pilot_sqlite_held");
            }
            update(h,h.steady(seen,h.retired,false,next));return true;
        });
    }
    private void checkOriginalEvent(Header h,CaptureAdmission a)throws Exception{
        need(a!=null&&bound.sameLocalOwner(a)&&bound.artifactSha.equals(a.artifactSha)&&bound.signerSha.equals(a.signerSha));Event begin=event(h,a.beginNonce);need(begin!=null&&begin.capture(a));
    }
    private void checkOriginalCurrent(Header h,CaptureAdmission a)throws Exception{
        usable(h);checkOriginalEvent(h,a);Environment e=allowed(h);
        need(e.identity.sameLocalOwner(a)&&e.identity.authorityEpoch==a.authorityEpoch&&h.state!=null&&h.state.phase==Phase.ACTIVE&&h.state.identity.same(e.identity));
    }
    @Override public synchronized boolean currentOriginal(CaptureAdmission a)throws Exception{return readTx(()->{checkOriginalCurrent(header(),a);return true;});}
    private ProductLocalAudioWitness readPacket(Header h,String mid)throws Exception{
        List<Object[]> rows=db.query("SELECT begin_nonce,manifest_sha,audio_seal_sha,witness_sha,length(payload),payload FROM pilot_finish WHERE meeting=? AND length(payload)<=32768",2,id(mid));need(rows.size()<=1);
        if(rows.isEmpty()){need(number("SELECT count(*) FROM pilot_finish WHERE meeting=?",mid)==0);return null;}
        Object[] r=rows.get(0);need(r.length==6);byte[] raw=bytes(r[5],ProductLocalAudioWitness.MAX);need(num(r[4])==raw.length);
        ProductLocalAudioWitness w=ProductLocalAudioWitness.decode(raw);need(mid.equals(w.original.meeting)&&w.original.beginNonce.equals(txt(r[0]))&&w.manifestSha.equals(txt(r[1]))&&w.audioSealSha.equals(txt(r[2]))&&w.witnessSha.equals(txt(r[3])));checkOriginalEvent(h,w.original);return w;
    }
    @Override public synchronized void publish(ProductLocalAudioWitness w)throws Exception{
        tx(true,()->{need(w!=null&&w.writerProduced);Header h=header();checkOriginalCurrent(h,w.original);
            need(readPacket(h,w.original.meeting)==null&&number("SELECT count(*) FROM pilot_finish")<MAX_EVENTS);
            need(db.exec("INSERT INTO pilot_finish VALUES(?,1,?,?,?,?,?)",w.original.meeting,w.original.beginNonce,w.manifestSha,w.audioSealSha,w.witnessSha,w.bytes())==1);
            ProductLocalAudioWitness persisted=readPacket(h,w.original.meeting);need(persisted!=null&&Arrays.equals(w.bytes(),persisted.bytes()));checkOriginalCurrent(h,w.original);return null;});
    }
    @Override public synchronized ProductLocalAudioWitness readOriginal(String mid)throws Exception{
        return readTx(()->{Header h=header();usable(h);Environment e=allowed(h);
            need(e.idle&&h.state!=null&&h.state.phase==Phase.ACTIVE&&h.state.identity.same(e.identity)&&h.state.pack.same(e.pack));
            ProductLocalAudioWitness w=readPacket(h,mid);need(w==null||e.identity.sameLocalOwner(w.original));need(sameEnv(e,allowed(h)));return w;});
    }
    @Override public synchronized Witness originalWitness(String meeting)throws Exception{
        Environment before=current();Witness w=evidence.originalWitness(id(meeting));
        return readTx(()->{Header h=header();usable(h);Environment e=allowed(h);need(sameEnv(before,e)&&w!=null&&meeting.equals(w.original.meeting)&&e.identity.sameLocalOwner(w.original));
            Event begin=event(h,w.original.beginNonce);need(begin!=null&&begin.capture(w.original)&&bound.artifactSha.equals(w.original.artifactSha)&&bound.signerSha.equals(w.original.signerSha));return w;});
    }
}
