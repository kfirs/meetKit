package com.inpersonmeetkit.app;

import java.io.*;
import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Private metadata journal only, not an asset installer or grant authority.
 * Append-only, fixed scope, explicit setup, no automatic migration/resend.
 * Same SQL core used by Android adapter and host real SQLite tests. */
final class VoiceModelSqliteCore implements Journal,Fence {
    static final int MAX_INSTALLS=32,MAX_APPROVALS=128,MAX_EVENTS=256,VERSION=1,APPLICATION_ID=0x564d5231;
    private static final String[] DDL={
        "CREATE TABLE registry_scope(id INTEGER PRIMARY KEY CHECK(id=1), scope_sha TEXT NOT NULL CHECK(length(scope_sha)=64))",
        "CREATE TABLE model_install(install_sha TEXT PRIMARY KEY NOT NULL CHECK(length(install_sha)=64), descriptor_sha TEXT NOT NULL CHECK(length(descriptor_sha)=64), descriptor BLOB NOT NULL CHECK(length(descriptor) BETWEEN 1 AND 16384))",
        "CREATE TABLE release_approval(install_sha TEXT NOT NULL REFERENCES model_install(install_sha), approval_sha TEXT NOT NULL CHECK(length(approval_sha)=64), approval BLOB NOT NULL CHECK(length(approval) BETWEEN 1 AND 2048), PRIMARY KEY(install_sha,approval_sha))",
        "CREATE TABLE model_selection(generation INTEGER PRIMARY KEY CHECK(generation BETWEEN 1 AND 256), active_install TEXT NOT NULL, active_approval TEXT NOT NULL, previous_install TEXT, previous_approval TEXT, CHECK((previous_install IS NULL)=(previous_approval IS NULL)), FOREIGN KEY(active_install,active_approval) REFERENCES release_approval(install_sha,approval_sha), FOREIGN KEY(previous_install,previous_approval) REFERENCES release_approval(install_sha,approval_sha))",
        "CREATE TRIGGER registry_scope_update_hold BEFORE UPDATE ON registry_scope BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER registry_scope_delete_hold BEFORE DELETE ON registry_scope BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER model_install_update_hold BEFORE UPDATE ON model_install BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER model_install_delete_hold BEFORE DELETE ON model_install BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER release_approval_update_hold BEFORE UPDATE ON release_approval BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER release_approval_delete_hold BEFORE DELETE ON release_approval BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER model_selection_update_hold BEFORE UPDATE ON model_selection BEGIN SELECT RAISE(ABORT,'immutable_registry'); END",
        "CREATE TRIGGER model_selection_delete_hold BEFORE DELETE ON model_selection BEGIN SELECT RAISE(ABORT,'immutable_registry'); END"
    };
    interface Driver {
        void begin()throws Exception;
        void finish(boolean commit)throws Exception;
        int exec(String sql,Object... args)throws Exception;
        List<Object[]> query(String sql,int max,Object... args)throws Exception;
    }
    /** Independently supplied current owner/epoch/pack and detached issuer trust.
     * withOwner executes exactly once, synchronously, exclusively against scope retirement and
     * asset replacement and issuer trust changes. Must not return normal success without invoking action.
     * verifyInstalled checks actual already-published immutable installation plus fresh release
     * authorization. It is NOT implemented by this metadata journal. */
    interface Host {
        <T>T withOwner(Scope scope,Work<T> action)throws Exception;
        void current(Scope scope)throws Exception;
        void verifyInstalled(Scope scope,Descriptor descriptor,VoiceModelReleaseApproval.Approval approval,String installationSha)throws Exception;
    }
    private static final class InstallRecord {
        final Descriptor descriptor;final byte[] raw;
        InstallRecord(Descriptor d,byte[] b){descriptor=d;raw=b;}
    }
    private static final class ApprovalRecord {
        final Installed installed;final Descriptor descriptor;final VoiceModelReleaseApproval.Approval approval;final byte[] bytes;
        ApprovalRecord(Installed i,Descriptor d,VoiceModelReleaseApproval.Approval a,byte[] b){installed=i;descriptor=d;approval=a;bytes=b;}
    }
    private static final class Snapshot {
        final Map<String,InstallRecord> installs=new HashMap<>();
        final Map<String,ApprovalRecord> approvals=new HashMap<>();
        State state;
        Snapshot()throws Exception{state=new State(0,null,null);}
    }
    private final Driver db;private final Scope scope;private final Host host;
    private Thread transaction;private boolean poisoned,held,verified;
    private final Map<String,ApprovalRecord> pending=new LinkedHashMap<>();
    VoiceModelSqliteCore(Driver db,Scope scope,Host host)throws Exception{
        need(db!=null&&scope!=null&&host!=null,"registry_store_binding");this.db=db;this.scope=scope;this.host=host;
    }
    private void bound(Scope s)throws Exception{need(s!=null&&scope.digest.equals(s.digest)&&!held,"registry_store_scope");host.current(scope);}
    private static String text(Object o)throws Exception{need(o instanceof String,"registry_store_type");return (String)o;}
    private static long number(Object o)throws Exception{need(o instanceof Long,"registry_store_type");return (Long)o;}
    private static byte[] bytes(Object o,int max)throws Exception{need(o instanceof byte[]&&((byte[])o).length>0&&((byte[])o).length<=max,"registry_store_blob");return (byte[])o;}
    private Object scalar(String sql)throws Exception{List<Object[]> rows=db.query(sql,2);need(rows.size()==1&&rows.get(0).length==1,"registry_store_scalar");return rows.get(0)[0];}
    private void modes()throws Exception{need("delete".equalsIgnoreCase(text(scalar("PRAGMA journal_mode")))&&number(scalar("PRAGMA synchronous"))==2&&number(scalar("PRAGMA foreign_keys"))==1,"registry_store_durability");}
    private Set<String> schema()throws Exception{
        Set<String> actual=new HashSet<>();
        // Exact complete non-null SQL inventory. SQLite's generated PRIMARY
        // KEY/UNIQUE indexes have NULL SQL; do not hide unknown objects via
        // a name-prefix wildcard, including unfamiliar internal SQL objects.
        for(Object[] row:db.query("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL",16)){
            need(row.length==1&&actual.add(text(row[0])),"registry_store_schema");
        }
        return actual;
    }
    private void schemaExact()throws Exception{
        need(number(scalar("PRAGMA user_version"))==VERSION&&number(scalar("PRAGMA application_id"))==APPLICATION_ID&&schema().equals(new HashSet<>(Arrays.asList(DDL))),"registry_store_schema");
        List<Object[]> rows=db.query("SELECT id,scope_sha FROM registry_scope",2);
        need(rows.size()==1&&rows.get(0).length==2&&number(rows.get(0)[0])==1&&scope.digest.equals(text(rows.get(0)[1])),"registry_store_scope");
    }
    private static boolean same(Installed a,Installed b){return a==null?b==null:b!=null&&a.canonical().equals(b.canonical());}
    /** Prevent malformed manual Journal callers from constructing invalid history.
     * Current release authority is checked separately at every fresh CAS. */
    private static void transition(State old,State next)throws Exception{
        need(old.generation<MAX_EVENTS&&next.generation==old.generation+1&&next.active!=null,"registry_store_generation");
        if(old.active==null)need(next.previous==null,"registry_store_initial");
        else if(old.active.descriptorSha.equals(next.active.descriptorSha)){
            need(old.active.installSha.equals(next.active.installSha)&&!old.active.approvalSha.equals(next.active.approvalSha)&&same(old.previous,next.previous),"registry_store_reauthorize");
        }else need(same(old.active,next.previous),"registry_store_previous");
    }
    private static String key(String i,String a){return fields(i,a);}
    private static Installed lookup(Snapshot s,Object i,Object a)throws Exception{
        if(i==null&&a==null)return null;
        String installation=sha(text(i)),approval=sha(text(a));ApprovalRecord r=s.approvals.get(key(installation,approval));
        need(r!=null,"registry_store_missing_approval");return r.installed;
    }
    private Snapshot snapshot()throws Exception{
        Snapshot s=new Snapshot();
        // CASE prevents oversized malformed cells from being allocated by driver.
        for(Object[] r:db.query("SELECT install_sha,descriptor_sha,CASE WHEN length(descriptor) BETWEEN 1 AND 16384 THEN descriptor ELSE NULL END FROM model_install ORDER BY install_sha",MAX_INSTALLS+1)){
            need(s.installs.size()<MAX_INSTALLS&&r.length==3,"registry_store_install_bound");
            String i=sha(text(r[0])),dsha=sha(text(r[1]));byte[] raw=bytes(r[2],VoiceModelRegistryMetadata.MAX_DESCRIPTOR);
            Descriptor d=VoiceModelRegistryMetadata.descriptor(raw);
            need(dsha.equals(d.digest)&&d.qualification==Qualification.QUALIFIED&&d.kind==scope.kind&&d.languages.contains(scope.language)&&s.installs.put(i,new InstallRecord(d,raw))==null,"registry_store_descriptor");
        }
        for(Object[] r:db.query("SELECT install_sha,approval_sha,CASE WHEN length(approval) BETWEEN 1 AND 2048 THEN approval ELSE NULL END FROM release_approval ORDER BY install_sha,approval_sha",MAX_APPROVALS+1)){
            need(s.approvals.size()<MAX_APPROVALS&&r.length==3,"registry_store_approval_bound");
            String i=sha(text(r[0])),a=sha(text(r[1]));InstallRecord installed=s.installs.get(i);
            need(installed!=null,"registry_store_install_missing");byte[] raw=bytes(r[2],VoiceModelRegistryMetadata.MAX_APPROVAL);
            VoiceModelReleaseApproval.Approval approval=VoiceModelRegistryMetadata.approval(raw);
            need(approval.scopeSha.equals(scope.digest)&&approval.descriptorSha.equals(installed.descriptor.digest)&&a.equals(approval.receipt()),"registry_store_approval_binding");
            need(s.approvals.put(key(i,a),new ApprovalRecord(new Installed(installed.descriptor.digest,a,i),installed.descriptor,approval,raw))==null,"registry_store_duplicate_approval");
        }
        Set<String> referenced=new HashSet<>();for(ApprovalRecord a:s.approvals.values())referenced.add(a.installed.installSha);need(referenced.equals(s.installs.keySet()),"registry_store_orphan_install");
        for(Object[] r:db.query("SELECT generation,active_install,active_approval,previous_install,previous_approval FROM model_selection ORDER BY generation",MAX_EVENTS+1)){
            need(r.length==5,"registry_store_event_shape");State next=new State(number(r[0]),lookup(s,r[1],r[2]),lookup(s,r[3],r[4]));transition(s.state,next);s.state=next;
        }
        return s;
    }
    private void requireTx()throws Exception{need(transaction==Thread.currentThread()&&!poisoned&&!held&&verified,"registry_store_transaction");bound(scope);}
    private synchronized <T>T transact(boolean existing,Work<T> action)throws Exception{
        need(transaction==null&&!held,"registry_store_busy");
        // The actual owner gate must enclose database, immutable assets and all
        // callbacks; SQLite alone cannot fence owner revocation.
        Thread caller=Thread.currentThread();boolean[] invoked={false},finished={false},accepting={true};Object[] returned={null};
        try{
            T supplied=host.withOwner(scope,()->{
                need(Thread.currentThread()==caller&&accepting[0]&&!invoked[0],"registry_store_owner_fence");invoked[0]=true;
                bound(scope);modes();db.begin();transaction=Thread.currentThread();poisoned=false;pending.clear();boolean commit=false;
                try{
                    modes();if(existing){schemaExact();snapshot();}
                    T result=action.run();
                    need(!poisoned,"registry_store_poisoned");bound(scope);modes();schemaExact();snapshot();
                    // Last pre-commit approval/pack check for every mutated record;
                    // no expired/revoked release may become fresh state merely because
                    // bounded validation took time. Host fence encloses issuer changes.
                    for(ApprovalRecord a:pending.values())host.verifyInstalled(scope,a.descriptor,a.approval,a.installed.installSha);
                    bound(scope);returned[0]=result;commit=true;return result;
                }finally{
                    try{db.finish(commit);if(commit)finished[0]=true;}
                    catch(Exception|Error failure){held=true;throw failure;}finally{transaction=null;poisoned=false;pending.clear();}
                }
            });
            need(invoked[0]&&finished[0]&&supplied==returned[0],"registry_store_owner_fence");return supplied;
        }catch(Exception|Error failure){
            // If owner fence fails after durable commit, outcome is uncertain;
            // this instance stays held until explicit cold verification.
            if(finished[0])held=true;throw failure;
        }finally{accepting[0]=false;}
    }
    /** Called only for an explicitly admitted fresh private database. */
    synchronized void initializeNew()throws Exception{
        need(!verified,"registry_store_initialized");
        transact(false,()->{
            need(schema().isEmpty()&&number(scalar("PRAGMA user_version"))==0&&number(scalar("PRAGMA application_id"))==0,"registry_store_not_new");
            for(String ddl:DDL)db.exec(ddl);
            db.exec("PRAGMA user_version="+VERSION);db.exec("PRAGMA application_id="+APPLICATION_ID);
            need(db.exec("INSERT INTO registry_scope(id,scope_sha) VALUES(1,?)",scope.digest)==1,"registry_store_init");return null;
        });
    }
    synchronized void verifyExisting()throws Exception{
        need(!verified,"registry_store_initialized");
        transact(true,()->{
            need("ok".equals(text(scalar("PRAGMA quick_check(1)")))&&db.query("PRAGMA foreign_key_check",1).isEmpty(),"registry_store_integrity");return null;
        });verified=true;
    }
    @Override public synchronized <T>T within(Scope s,Work<T> action)throws Exception{
        need(verified&&action!=null&&s!=null&&scope.digest.equals(s.digest),"registry_store_scope");return transact(true,action);
    }
    @Override public synchronized State read(Scope s)throws Exception{
        requireTx();bound(s);return snapshot().state;
    }
    /** Register only the metadata of an independently proven immutable installation;
     * the caller must have published assets atomically first. Never writes model files or activates. */
    synchronized Installed recordInstalled(Scope s,Descriptor d,VoiceModelReleaseApproval.Approval a,String install)throws Exception{
        requireTx();bound(s);
        try{
            sha(install);need(d!=null&&a!=null&&d.qualification==Qualification.QUALIFIED&&d.kind==scope.kind&&d.languages.contains(scope.language)&&a.descriptorSha.equals(d.digest)&&a.scopeSha.equals(scope.digest),"registry_store_record_scope");
            host.verifyInstalled(scope,d,a,install);bound(scope);
            Snapshot before=snapshot();byte[] descriptor=VoiceModelRegistryMetadata.descriptor(d),approval=VoiceModelRegistryMetadata.approval(a);String receipt=a.receipt();
            InstallRecord existing=before.installs.get(install);
            if(existing==null){need(before.installs.size()<MAX_INSTALLS&&db.exec("INSERT INTO model_install VALUES(?,?,?)",install,d.digest,descriptor)==1,"registry_store_insert_install");}
            else need(Arrays.equals(existing.raw,descriptor),"registry_store_install_conflict");
            ApprovalRecord prior=before.approvals.get(key(install,receipt));
            if(prior==null)need(before.approvals.size()<MAX_APPROVALS&&db.exec("INSERT INTO release_approval VALUES(?,?,?)",install,receipt,approval)==1,"registry_store_insert_approval");
            else need(Arrays.equals(prior.bytes,approval),"registry_store_approval_conflict");
            Snapshot after=snapshot();ApprovalRecord out=after.approvals.get(key(install,receipt));need(out!=null&&Arrays.equals(out.bytes,approval)&&same(before.state.active,after.state.active)&&before.state.generation==after.state.generation,"registry_store_readback");
            host.verifyInstalled(scope,d,a,install);bound(scope);pending.put(key(install,receipt),out);return out.installed;
        }catch(Exception|Error failure){poisoned=true;throw failure;}
    }
    @Override public synchronized boolean compareAndSet(Scope s,State expected,State next)throws Exception{
        requireTx();bound(s);
        try{
            need(expected!=null&&next!=null,"registry_store_cas");Snapshot before=snapshot();
            if(!before.state.canonical().equals(expected.canonical()))return false;
            transition(before.state,next);
            ApprovalRecord candidate=before.approvals.get(key(next.active.installSha,next.active.approvalSha));
            need(candidate!=null&&same(candidate.installed,next.active),"registry_store_cas_candidate");
            host.verifyInstalled(scope,candidate.descriptor,candidate.approval,candidate.installed.installSha);bound(scope);
            need(db.exec("INSERT INTO model_selection VALUES(?,?,?,?,?)",next.generation,next.active.installSha,next.active.approvalSha,
                next.previous==null?null:next.previous.installSha,next.previous==null?null:next.previous.approvalSha)==1,"registry_store_cas_insert");
            need(next.canonical().equals(snapshot().state.canonical()),"registry_store_cas_readback");
            host.verifyInstalled(scope,candidate.descriptor,candidate.approval,candidate.installed.installSha);bound(scope);pending.put(key(candidate.installed.installSha,candidate.installed.approvalSha),candidate);return true;
        }catch(Exception|Error failure){poisoned=true;throw failure;}
    }
    /** Historical descriptor/approval lookup is metadata only; never grants execution. */
    synchronized VoiceModelReleaseApproval.Approval approval(Scope s,Installed i)throws Exception{
        requireTx();bound(s);need(i!=null,"registry_store_lookup");ApprovalRecord a=snapshot().approvals.get(key(i.installSha,i.approvalSha));need(a!=null&&same(a.installed,i),"registry_store_lookup");return a.approval;
    }
    synchronized Descriptor descriptor(Scope s,Installed i)throws Exception{
        requireTx();bound(s);need(i!=null,"registry_store_lookup");ApprovalRecord a=snapshot().approvals.get(key(i.installSha,i.approvalSha));need(a!=null&&same(a.installed,i),"registry_store_lookup");return a.descriptor;
    }
}
