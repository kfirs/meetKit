package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Unregistered normal-package private result store. Requires an independently
 * qualified, already open exclusive DB lease and current exact source/route.
 * No constructor or initialization path provisions a database or grants trust. */
final class NormalSelectedResultStore implements DurableStore {
    interface Driver extends AutoCloseable {
        void begin()throws Exception;
        void finish(boolean commit)throws Exception;
        int exec(String sql,Object... args)throws Exception;
        List<Object[]> query(String sql,int max,Object... args)throws Exception;
        @Override void close()throws Exception;
    }
    interface Lease extends AutoCloseable {
        /** Cheap worker check: exact owner/install/enrollment/revision/selection,
         * pre-opened private DB, current lease. No I/O/remote call under SQL lock. */
        boolean current(Scope exact);
        @Override void close()throws Exception;
    }
    static final class Scope {
        final String owner,installation,enrollment,config,principal,meeting,seal,version,language,key;
        final long pairingRevision;
        private final byte[] encoded;
        Scope(String installation,String enrollment,long revision,Selection s,Connection c)throws Exception{
            this(installation,enrollment,revision,c.owner,c.config,c.principal,s.meeting,s.seal,s.version,s.language);
        }
        /** Metadata-only constructor for separately authorized cold cancellation.
         * Equality to supplied IDs is not proof of owner/recipient/selection. */
        Scope(String installation,String enrollment,long revision,String owner,String config,String principal,
                String meeting,String seal,String version,String language)throws Exception{
            this.installation=uuid(installation);this.enrollment=uuid(enrollment);this.owner=uuid(owner);this.config=uuid(config);this.meeting=uuid(meeting);
            need(revision>0&&principal!=null&&principal.matches("[A-Za-z0-9_.:@-]{1,256}")&&("en".equals(language)||"he".equals(language)));
            this.pairingRevision=revision;this.principal=principal;this.seal=digest(seal);this.version=digest(version);this.language=language;
            JSONObject bytes=new JSONObject().put("schema","meetmekit.normal-selected-result.v1").put("installation",this.installation)
                .put("enrollment_id",this.enrollment).put("owner_id",this.owner).put("agent_config_id",this.config)
                .put("agent_principal",principal).put("meeting_id",this.meeting).put("seal_digest",this.seal)
                .put("transcript_version_digest",this.version).put("language",language);
            encoded=canonicalBytes(bytes);need(encoded.length<=4096);key=NativeTimeline.digest(bytes);
        }
        boolean matches(Selection s,Connection c){return s!=null&&c!=null&&owner.equals(c.owner)&&config.equals(c.config)&&principal.equals(c.principal)&&meeting.equals(s.meeting)&&seal.equals(s.seal)&&version.equals(s.version)&&language.equals(s.language);}
        byte[] cancellation(String envelopeDigest)throws Exception{return canonicalBytes(new JSONObject().put("owner_id",owner).put("agent_config_id",config)
            .put("agent_principal",principal).put("meeting_id",meeting).put("seal_digest",seal).put("transcript_version_digest",version).put("envelope_digest",digest(envelopeDigest)));}
    }
    /** Scope-local fast publication fence. Actual selected UI host must invoke
     * publish() under its own exact current source/route publication guard. */
    static final class LocalFence {
        final Scope scope;private boolean retired;
        LocalFence(Scope scope){this.scope=Objects.requireNonNull(scope);}
        synchronized boolean current(Scope exact){return exact==scope&&!retired;}
        synchronized boolean publish(Scope exact,Runnable show){
            if(!current(exact)||show==null)return false;show.run();return current(exact);
        }
        synchronized void retire(){retired=true;}
    }
    interface WithdrawalAuthority {
        /** UI-only independently approved exact old owner/selection action.
         * Must not perform I/O, retarget, or infer approval from the receipt.
         * Host retires every outstanding selected presentation/dispatch lease for the same durable scope. */
        boolean admit(Scope exact);
        /** Cheap worker lease for the old exact scope, even after normal
         * presentation is retired. Never grants selected text access. */
        boolean current(Scope exact);
        /** External host must verify authenticated remote reply for this exact
         * canonical cancellation request and old pairing. No default proof. */
        boolean confirmed(Scope exact,byte[] cancellation,byte[] response)throws Exception;
    }
    static final class WithdrawalTicket {
        final Scope scope;final WithdrawalAuthority authority;private final AtomicBoolean used=new AtomicBoolean();
        private WithdrawalTicket(Scope s,WithdrawalAuthority a){scope=s;authority=a;}
    }
    /** Immediately retire local fast publication before handing a worker ticket
     * to the caller. clear runs synchronously; no DB or network on this path. */
    static WithdrawalTicket beginWithdrawal(Scope exact,LocalFence fence,WithdrawalAuthority authority,boolean explicit,Runnable clear)throws Exception{
        need(explicit&&exact!=null&&fence!=null&&fence.scope==exact&&authority!=null&&clear!=null&&authority.admit(exact));
        fence.retire();clear.run();return new WithdrawalTicket(exact,authority);
    }
    private interface Check {void run()throws Exception;}
    private interface Work<T>{T run()throws Exception;}
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("normal_selected_result_held");}
    private static String uuid(String s)throws IOException{
        try{need(s!=null&&UUID.fromString(s).toString().equals(s)&&!s.equals("00000000-0000-0000-0000-000000000000"));return s;}catch(IllegalArgumentException bad){throw new IOException("normal_selected_result_held");}
    }
    private static String digest(String s)throws IOException{need(s!=null&&s.matches("[a-f0-9]{64}"));return s;}
    private static final class Database implements AutoCloseable {
        final Scope scope;final Driver driver;final Lease lease;
        boolean initialized,closed,transactionHeld;
        Database(Scope s,Driver d,Lease l){scope=Objects.requireNonNull(s);driver=Objects.requireNonNull(d);lease=Objects.requireNonNull(l);}
        void current()throws Exception{need(!closed&&!transactionHeld&&lease.current(scope));}
        Object scalar(String sql)throws Exception{List<Object[]> rows=driver.query(sql,1);need(rows.size()==1&&rows.get(0).length==1);return rows.get(0)[0];}
        long number(String sql)throws Exception{Object n=scalar(sql);need(n instanceof Integer||n instanceof Long);return ((Number)n).longValue();}
        void durability()throws Exception{
            need(number("PRAGMA foreign_keys")==1&&number("PRAGMA synchronous")==2&&number("PRAGMA secure_delete")==1&&"delete".equals(scalar("PRAGMA journal_mode")));
        }
        void initialize(Check gate)throws Exception{
            need(!initialized);current();gate.run();durability();
            need(number("PRAGMA application_id")==NormalSelectedResultSchema.APPLICATION_ID&&number("PRAGMA user_version")==NormalSelectedResultSchema.VERSION);
            Set<String> schema=new HashSet<>();for(Object[] r:driver.query("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL",NormalSelectedResultSchema.DDL.length+1)){
                need(r.length==1&&r[0] instanceof String&&schema.add((String)r[0]));
            }
            need(schema.equals(new HashSet<>(Arrays.asList(NormalSelectedResultSchema.DDL))));
            need("ok".equals(scalar("PRAGMA quick_check"))&&driver.query("PRAGMA foreign_key_check",1).isEmpty());
            need(number("SELECT count(*) FROM normal_selected")<=NormalSelectedResultSchema.MAX_ROWS);
            current();gate.run();initialized=true;
        }
        <T>T transaction(Check gate,Work<T> work)throws Exception{
            need(initialized);current();gate.run();durability();try{driver.begin();}catch(Exception|LinkageError unknown){transactionHeld=true;throw unknown;}
            boolean commit=false;T result;
            try{current();gate.run();result=work.run();current();gate.run();durability();commit=true;}
            finally{try{driver.finish(commit);}catch(Exception|LinkageError unknown){transactionHeld=true;throw unknown;}}
            current();gate.run();return result;
        }
        /** Metadata only for cancellation, guarded bounded payloads for normal reads. */
        Object[] row(boolean payload)throws Exception{
            String fields=payload?"scope,envelope_digest,state,request_id,result_id,receipt,result":"scope,envelope_digest,state,request_id,result_id";
            String bounds=payload?" AND (receipt IS NULL OR length(receipt)<=4096) AND (result IS NULL OR length(result)<=65536)":"";
            List<Object[]> rows=driver.query("SELECT "+fields+" FROM normal_selected WHERE scope_key=? AND length(scope)<=4096"+bounds,1,scope.key);
            if(rows.isEmpty()){need(driver.query("SELECT 1 FROM normal_selected WHERE scope_key=?",1,scope.key).isEmpty());return null;}
            need(rows.size()==1);Object[] r=rows.get(0);need(r.length==(payload?7:5)&&r[0] instanceof byte[]&&Arrays.equals((byte[])r[0],scope.encoded)&&r[1] instanceof String&&r[2] instanceof String);
            digest((String)r[1]);need(Arrays.asList("reserved","accepted","cancel_pending","canceled").contains(r[2]));
            if(r[3]!=null){need(r[3] instanceof String);uuid((String)r[3]);}
            if(r[4]!=null){need(r[4] instanceof String&&r[3]!=null);uuid((String)r[4]);}
            if(payload){need(r[5]==null||r[5] instanceof byte[]);need(r[6]==null||r[6] instanceof byte[]);}
            return r;
        }
        @Override public void close()throws Exception{if(closed)return;closed=true;initialized=false;try{driver.close();}finally{lease.close();}}
    }
    private final Database db;private final Scope scope;private final LocalFence fence;private final Selection selected;private final Connection recipient;
    NormalSelectedResultStore(Driver driver,Lease lease,Scope scope,LocalFence fence,Selection s,Connection c)throws Exception{
        need(scope!=null&&fence!=null&&fence.scope==scope&&scope.matches(s,c));this.scope=scope;this.fence=fence;selected=s;recipient=c;db=new Database(scope,driver,lease);
    }
    private void fast()throws Exception{need(fence.current(scope));}
    private void exact(Selection s,Connection c,Authority a)throws Exception{need(s==selected&&c==recipient&&scope.matches(s,c));fast();check(s,c,a);fast();}
    private synchronized <T>T operation(Selection s,Connection c,Authority a,Work<T> work)throws Exception{
        // Full selected/source checks may involve read I/O. They are outside
        // the SQLite transaction; the qualified fast lease and fence guard it.
        exact(s,c,a);T out=db.transaction(this::fast,work);exact(s,c,a);return out;
    }
    @Override public synchronized void initialize()throws Exception{db.initialize(this::fast);}
    @Override public void note(Stage stage){}
    private static String state(Object[] r){return r==null?"absent":(String)r[2];}
    private Object[] liveRow()throws Exception{Object[] r=db.row(true);need(!"cancel_pending".equals(state(r))&&!"canceled".equals(state(r)));if(r!=null)need(NativeTimeline.digest(envelope(selected,recipient)).equals(r[1]));return r;}
    private JSONObject parsedReceipt(Object[] r)throws Exception{
        if(r==null||"reserved".equals(state(r)))return null;
        need("accepted".equals(state(r))&&r[5] instanceof byte[]);
        JSONObject actual=parseCanonical((byte[])r[5],4096);validateReceipt(actual,selected,recipient);need(actual.getString("request_id").equals(r[3]));return actual;
    }
    private JSONObject matching(Object[] r,JSONObject supplied)throws Exception{validateReceipt(supplied,selected,recipient);JSONObject prior=parsedReceipt(r);need(prior!=null&&Arrays.equals(canonicalBytes(prior),canonicalBytes(supplied)));return prior;}
    @Override public boolean pending(Selection s,Connection c,Authority a)throws Exception{return operation(s,c,a,()->"reserved".equals(state(liveRow())));}
    @Override public void reserve(Selection s,Connection c,JSONObject body,Authority a)throws Exception{
        JSONObject expected=envelope(s,c);need(body!=null&&body.length()==expected.length());
        java.util.Iterator<String> keys=expected.keys();while(keys.hasNext()){String k=keys.next();need(body.has(k)&&expected.get(k).equals(body.get(k)));}
        String approvedDigest=NativeTimeline.digest(expected);
        operation(s,c,a,()->{need(liveRow()==null&&db.number("SELECT count(*) FROM normal_selected")<NormalSelectedResultSchema.MAX_ROWS);
            need(db.driver.exec("INSERT INTO normal_selected(scope_key,scope,envelope_digest,state) VALUES(?,?,?,'reserved')",scope.key,scope.encoded.clone(),approvedDigest)==1);return null;});
    }
    @Override public void saveReceipt(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception{
        validateReceipt(receipt,s,c);byte[] raw=canonicalBytes(receipt);JSONObject frozen=parseCanonical(raw,4096);validateReceipt(frozen,s,c);
        operation(s,c,a,()->{Object[] r=liveRow();need(r!=null);JSONObject prior=parsedReceipt(r);
            if(prior!=null){need(Arrays.equals(raw,canonicalBytes(prior)));return null;}
            need(db.driver.exec("UPDATE normal_selected SET state='accepted',request_id=?,receipt=? WHERE scope_key=? AND state='reserved'",frozen.getString("request_id"),raw,scope.key)==1);return null;});
    }
    @Override public JSONObject readReceipt(Selection s,Connection c,Authority a)throws Exception{return operation(s,c,a,()->parsedReceipt(liveRow()));}
    @Override public JSONObject requireReceipt(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception{validateReceipt(receipt,s,c);JSONObject frozen=parseCanonical(canonicalBytes(receipt),4096);return operation(s,c,a,()->matching(liveRow(),frozen));}
    private JSONObject result(Object[] r,JSONObject receipt)throws Exception{
        if(r[6]==null){need(r[4]==null);return null;}
        JSONObject v=parseCanonical((byte[])r[6],MAX_RESULT);validateResult(v,receipt,selected,recipient);need(v.getString("result_id").equals(r[4]));return v;
    }
    @Override public JSONObject read(Selection s,Connection c,JSONObject receipt,Authority a)throws Exception{validateReceipt(receipt,s,c);JSONObject frozen=parseCanonical(canonicalBytes(receipt),4096);return operation(s,c,a,()->{Object[] r=liveRow();return result(r,matching(r,frozen));});}
    @Override public void put(Selection s,Connection c,JSONObject receipt,JSONObject result,Authority a)throws Exception{
        validateReceipt(receipt,s,c);validateResult(result,receipt,s,c);
        JSONObject frozenReceipt=parseCanonical(canonicalBytes(receipt),4096);byte[] raw=canonicalBytes(result);JSONObject frozen=parseCanonical(raw,MAX_RESULT);validateResult(frozen,frozenReceipt,s,c);
        operation(s,c,a,()->{Object[] r=liveRow();JSONObject exact=matching(r,frozenReceipt);JSONObject prior=result(r,exact);
            if(prior!=null){need(Arrays.equals(raw,canonicalBytes(prior)));return null;}
            need(db.driver.exec("UPDATE normal_selected SET result_id=?,result=? WHERE scope_key=? AND state='accepted' AND result_id IS NULL",frozen.getString("result_id"),raw,scope.key)==1);return null;});
    }
    @Override public synchronized void close()throws Exception{fence.retire();db.close();}

    /** Separately qualified metadata-only withdrawal worker. No selected
     * transcript, result text, model, network transport, or retry loop here. */
    static final class Withdrawal implements AutoCloseable {
        private final Database db;private final WithdrawalTicket ticket;
        private Withdrawal(Database db,WithdrawalTicket t){this.db=db;ticket=t;}
        static Withdrawal open(Driver driver,Lease lease,WithdrawalTicket t)throws Exception{
            if(t==null||!t.used.compareAndSet(false,true)){try{if(driver!=null)driver.close();}finally{if(lease!=null)lease.close();}throw new IOException("normal_selected_result_held");}Database db=new Database(t.scope,driver,lease);
            Withdrawal w=new Withdrawal(db,t);boolean ok=false;try{db.initialize(w::current);ok=true;return w;}finally{if(!ok)db.close();}
        }
        private void current()throws Exception{need(ticket.authority.current(ticket.scope));}
        /** Irreversible local durable cancellation, even if original prepare
         * response was lost. Never creates new intent on an absent row. */
        synchronized byte[] markPending()throws Exception{return db.transaction(this::current,()->{
            Object[] r=db.row(false);need(r!=null);
            if("reserved".equals(state(r))||"accepted".equals(state(r)))
                need(db.driver.exec("UPDATE normal_selected SET state='cancel_pending',receipt=NULL,result=NULL WHERE scope_key=? AND state IN ('reserved','accepted')",ticket.scope.key)==1);
            else need("cancel_pending".equals(state(r))||"canceled".equals(state(r)));
            return "canceled".equals(state(r))?null:ticket.scope.cancellation((String)r[1]);
        });}
        /** Explicit cold reconciliation only; no automatic retransmission. */
        synchronized String status()throws Exception{return db.transaction(this::current,()->{Object[] r=db.row(false);need(r!=null);return state(r);});}
        synchronized byte[] cancellation()throws Exception{return db.transaction(this::current,()->{Object[] r=db.row(false);need("cancel_pending".equals(state(r)));return ticket.scope.cancellation((String)r[1]);});}
        synchronized void confirmed(byte[] requested,byte[] reply)throws Exception{
            need(requested!=null&&requested.length<=4096&&reply!=null&&reply.length<=4096);byte[] exact=requested.clone(),raw=reply.clone();parseCanonical(exact,4096);JSONObject response=parseCanonical(raw,4096);
            need(response.length()==1&&"canceled".equals(response.get("state")));
            current();byte[] admitted=db.transaction(this::current,()->{Object[] r=db.row(false);need("cancel_pending".equals(state(r))||"canceled".equals(state(r)));return ticket.scope.cancellation((String)r[1]);});
            need(Arrays.equals(admitted,exact)&&ticket.authority.confirmed(ticket.scope,exact.clone(),raw.clone()));
            db.transaction(this::current,()->{Object[] r=db.row(false);need(("cancel_pending".equals(state(r))||"canceled".equals(state(r)))&&Arrays.equals(exact,ticket.scope.cancellation((String)r[1])));
                if("cancel_pending".equals(state(r)))need(db.driver.exec("UPDATE normal_selected SET state='canceled' WHERE scope_key=? AND state='cancel_pending'",ticket.scope.key)==1);return null;});
        }
        @Override public synchronized void close()throws Exception{db.close();}
    }
}
