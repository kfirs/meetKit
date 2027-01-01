package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.sql.*;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;
import static com.inpersonmeetkit.app.NormalSelectedResultStore.*;

/** Actual Xerial SQLite on disposable synthetic files. No Android, credential,
 * network/provider, user data or automatic schema provisioning. */
public final class NormalSelectedResultStoreTest {
    static int checks;
    static void yes(boolean b){checks++;if(!b)throw new AssertionError("normal_store_"+checks);}
    interface Call{void run()throws Exception;}
    static void deny(Call c)throws Exception{boolean denied=false;try{c.run();}catch(IOException|SQLException expected){denied=true;}yes(denied);}
    static String id(int n){return String.format(java.util.Locale.ROOT,"00000000-0000-4000-8000-%012d",n);}
    static String hex(char c){char[] a=new char[64];Arrays.fill(a,c);return new String(a);}
    static final class Sqlite implements NormalSelectedResultStore.Driver {
        final java.sql.Connection db;boolean transaction,closed,loseCommit;Runnable afterWrite;
        Sqlite(Path path)throws Exception{
            db=DriverManager.getConnection("jdbc:sqlite:"+path);
            try(Statement s=db.createStatement()){s.execute("PRAGMA journal_mode=DELETE");s.execute("PRAGMA synchronous=FULL");s.execute("PRAGMA foreign_keys=ON");s.execute("PRAGMA secure_delete=ON");}
        }
        void provision()throws Exception{try(Statement s=db.createStatement()){
            for(String ddl:NormalSelectedResultSchema.DDL)s.execute(ddl);
            s.execute("PRAGMA application_id="+NormalSelectedResultSchema.APPLICATION_ID);s.execute("PRAGMA user_version="+NormalSelectedResultSchema.VERSION);
        }}
        public void begin()throws Exception{yes(!transaction);try(Statement s=db.createStatement()){s.execute("BEGIN IMMEDIATE");}transaction=true;}
        public void finish(boolean commit)throws Exception{yes(transaction);try(Statement s=db.createStatement()){s.execute(commit?"COMMIT":"ROLLBACK");}finally{transaction=false;}if(commit&&loseCommit){loseCommit=false;throw new IOException("synthetic commit acknowledgement lost");}}
        PreparedStatement statement(String sql,Object... args)throws Exception{PreparedStatement s=db.prepareStatement(sql);for(int i=0;i<args.length;i++)s.setObject(i+1,args[i]);return s;}
        public int exec(String sql,Object... args)throws Exception{yes(transaction);try(PreparedStatement s=statement(sql,args)){int n=s.executeUpdate();if(afterWrite!=null)afterWrite.run();return n;}}
        public List<Object[]> query(String sql,int max,Object... args)throws Exception{
            List<Object[]> out=new ArrayList<>();try(PreparedStatement s=statement(sql,args);ResultSet r=s.executeQuery()){
                while(r.next()){if(out.size()>=max)throw new IOException("host_fixture_query_bound");Object[] row=new Object[r.getMetaData().getColumnCount()];for(int i=0;i<row.length;i++)row[i]=r.getObject(i+1);out.add(row);}
            }return out;
        }
        public void close()throws Exception{if(!closed){closed=true;db.close();}}
    }
    static final class Qualified implements Lease {
        final Scope exact;boolean live=true,closed;
        Qualified(Scope exact){this.exact=exact;}
        public boolean current(Scope s){return s==exact&&live&&!closed;}
        public void close(){closed=true;}
    }
    static final class Revocation implements WithdrawalAuthority {
        final Scope exact;boolean approved=true,worker=true,remote=true;int admits,proofs;
        Revocation(Scope s){exact=s;}
        public boolean admit(Scope s){admits++;return s==exact&&approved;}
        public boolean current(Scope s){return s==exact&&worker;}
        public boolean confirmed(Scope s,byte[] cancellation,byte[] response){proofs++;return s==exact&&remote;}
    }
    static final class Lane implements AutoCloseable {
        final Selection selected;final AgentTranscriptHandoff.Connection recipient;final Scope scope;final LocalFence fence;final Qualified lease;final Sqlite sql;final NormalSelectedResultStore store;final Authority auth;
        Lane(Path path,Selection s,AgentTranscriptHandoff.Connection c,String installation,String enrollment,long revision)throws Exception{
            selected=s;recipient=c;scope=new Scope(installation,enrollment,revision,s,c);fence=new LocalFence(scope);lease=new Qualified(scope);
            sql=new Sqlite(path);store=new NormalSelectedResultStore(sql,lease,scope,fence,s,c);auth=(x,y)->x==s&&y==c&&fence.current(scope);store.initialize();
        }
        public void close()throws Exception{store.close();}
    }
    static Selection selection(int meeting,char version)throws Exception{return new Selection(id(meeting),hex('a'),hex(version),"en","Synthetic exact selected section");}
    static AgentTranscriptHandoff.Connection connection(int config,String principal)throws Exception{return new AgentTranscriptHandoff.Connection(id(1),id(config),principal,"Synthetic agent");}
    static JSONObject receipt(Selection s,AgentTranscriptHandoff.Connection c,int req)throws Exception{
        return new JSONObject().put("request_id",id(req)).put("owner_id",c.owner).put("agent_config_id",c.config).put("agent_principal",c.principal)
          .put("meeting_id",s.meeting).put("seal_digest",s.seal).put("transcript_version_digest",s.version).put("envelope_digest",NativeTimeline.digest(envelope(s,c)));
    }
    static JSONObject result(JSONObject receipt,int res,String text)throws Exception{
        JSONObject v=new JSONObject(canonicalString(receipt));v.remove("envelope_digest");v.put("result_id",id(res)).put("result_revision",1).put("summary",text)
          .put("entries",new JSONArray().put(new JSONObject().put("kind","observation").put("text","Review synthetic evidence.").put("transcript_version_digest",v.getString("transcript_version_digest")))).put("review_required",true);
        v.put("result_digest",NativeTimeline.digest(v));return v;
    }
    static String canonicalString(JSONObject j)throws Exception{return new String(canonicalBytes(j),java.nio.charset.StandardCharsets.UTF_8);}
    static final class SyntheticTransport implements Transport{
        final JSONObject accepted;JSONObject returned;int sends,reads;boolean lose;
        SyntheticTransport(JSONObject accepted){this.accepted=accepted;}
        public byte[] prepare(JSONObject e)throws Exception{sends++;yes(NativeTimeline.digest(e).equals(accepted.getString("envelope_digest")));if(lose)throw new IOException("lost_synthetic_ack");return canonicalBytes(accepted);}
        public byte[] result(JSONObject r)throws Exception{reads++;yes(Arrays.equals(canonicalBytes(r),canonicalBytes(accepted)));return returned==null?null:canonicalBytes(returned);}
    }
    static JSONObject send(Lane l,SyntheticTransport t)throws Exception{return AgentTranscriptHandoff.send(l.selected,l.recipient,Consent.explicit(l.selected,l.recipient,true),l.auth,t,l.store);}
    static void equal(JSONObject a,JSONObject b)throws Exception{yes(Arrays.equals(canonicalBytes(a),canonicalBytes(b)));}
    static Withdrawal withdrawal(Path db,Scope scope,LocalFence fence,Revocation auth,Runnable clear)throws Exception{
        WithdrawalTicket t=beginWithdrawal(scope,fence,auth,true,clear);
        return Withdrawal.open(new Sqlite(db),new Qualified(scope),t);
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("normal-selected-sqlite-");
        try{
            Selection s=selection(10,'b');AgentTranscriptHandoff.Connection c=connection(20,"fixture:alpha");
            Scope emptyScope=new Scope(id(2),id(3),1,s,c);Path empty=root.resolve("empty.sqlite");
            try(Sqlite sql=new Sqlite(empty)){
                Qualified lease=new Qualified(emptyScope);NormalSelectedResultStore store=new NormalSelectedResultStore(sql,lease,emptyScope,new LocalFence(emptyScope),s,c);
                deny(store::initialize);yes(sql.query("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'",1).isEmpty());store.close();yes(lease.closed);
            }
            Path wrongSchema=root.resolve("wrong.sqlite");try(Sqlite sql=new Sqlite(wrongSchema)){sql.provision();try(Statement x=sql.db.createStatement()){x.execute("PRAGMA user_version=2");}
                Qualified l=new Qualified(emptyScope);NormalSelectedResultStore bad=new NormalSelectedResultStore(sql,l,emptyScope,new LocalFence(emptyScope),s,c);deny(bad::initialize);bad.close();}
            Path extra=root.resolve("extra.sqlite");try(Sqlite sql=new Sqlite(extra)){sql.provision();try(Statement x=sql.db.createStatement()){x.execute("CREATE TABLE sqliteXextra(unknown TEXT)");} Qualified l=new Qualified(emptyScope);NormalSelectedResultStore bad=new NormalSelectedResultStore(sql,l,emptyScope,new LocalFence(emptyScope),s,c);deny(bad::initialize);bad.close();}
            Path db=root.resolve("normal.sqlite");try(Sqlite sql=new Sqlite(db)){sql.provision();}
            // Actual consent, durable intent, one receipt, immutable result, no duplicate prepare.
            JSONObject accepted=receipt(s,c,100),returned=result(accepted,101,"Synthetic review marker");
            SyntheticTransport transport=new SyntheticTransport(accepted);
            try(Lane l=new Lane(db,s,c,id(2),id(3),1)){
                deny(()->AgentTranscriptHandoff.send(s,c,null,l.auth,transport,l.store));yes(transport.sends==0&&l.store.readReceipt(s,c,l.auth)==null);
                equal(send(l,transport),accepted);yes(transport.sends==1&&!l.store.pending(s,c,l.auth));
                deny(()->send(l,transport));yes(transport.sends==1);
                yes(pull(s,c,accepted,l.auth,transport,l.store)==null);
                transport.returned=returned;equal(pull(s,c,accepted,l.auth,transport,l.store),returned);
                equal(pull(s,c,accepted,l.auth,transport,l.store),returned);
                deny(()->l.store.put(s,c,accepted,result(accepted,102,"Conflicting result"),l.auth));
                equal(l.store.read(s,c,accepted,l.auth),returned);
                deny(()->l.store.requireReceipt(s,c,receipt(s,c,999),l.auth));
                try(Statement x=l.sql.db.createStatement()){deny(()->x.executeUpdate("DELETE FROM normal_selected"));deny(()->x.executeUpdate("UPDATE normal_selected SET envelope_digest='"+hex('f')+"'"));}
            }
            // Cold exact lookup: revision changes do not rewrite immutable stable enrollment key.
            Selection cold=selection(10,'b');AgentTranscriptHandoff.Connection same=connection(20,"fixture:alpha");
            try(Lane l=new Lane(db,cold,same,id(2),id(3),2)){
                equal(l.store.readReceipt(cold,same,l.auth),accepted);equal(l.store.read(cold,same,accepted,l.auth),returned);
                deny(()->send(l,transport));yes(transport.sends==1);
            }
            // Other install, enrollment, principal, config, source version and owner cannot recover receipt.
            for(int mode=0;mode<6;mode++){
                Selection distinct=mode==4?selection(10,'c'):selection(10,'b');
                AgentTranscriptHandoff.Connection other=mode==2?connection(20,"fixture:beta"):mode==3?connection(21,"fixture:alpha"):mode==5?new AgentTranscriptHandoff.Connection(id(7),id(20),"fixture:alpha","Other"):same;
                try(Lane l=new Lane(db,distinct,other,mode==0?id(99):id(2),mode==1?id(98):id(3),2)){
                    yes(l.store.readReceipt(distinct,other,l.auth)==null);deny(()->l.store.requireReceipt(distinct,other,accepted,l.auth));
                }
            }
            Selection other=selection(11,'b');AgentTranscriptHandoff.Connection beta=connection(21,"fixture:beta");
            JSONObject second=receipt(other,beta,200),secondResult=result(second,201,"Other result must remain");
            SyntheticTransport t2=new SyntheticTransport(second);
            try(Lane l=new Lane(db,other,beta,id(2),id(4),1)){send(l,t2);t2.returned=secondResult;equal(pull(other,beta,second,l.auth,t2,l.store),secondResult);}
            // Explicit verified old owner revoke immediately stops local publication.
            Scope revokedScope;byte[] cancel;
            try(Lane l=new Lane(db,cold,same,id(2),id(3),3)){
                revokedScope=l.scope;int[] shown={0},cleared={0};yes(l.fence.publish(l.scope,()->shown[0]++));
                Revocation denied=new Revocation(l.scope);denied.approved=false;
                deny(()->beginWithdrawal(l.scope,l.fence,denied,true,()->cleared[0]++));yes(l.fence.current(l.scope)&&cleared[0]==0);
                Revocation auth=new Revocation(l.scope);WithdrawalTicket ticket=beginWithdrawal(l.scope,l.fence,auth,true,()->cleared[0]++);
                yes(cleared[0]==1&&!l.fence.publish(l.scope,()->shown[0]++)&&shown[0]==1);deny(()->l.store.read(cold,same,accepted,l.auth));
                try(Withdrawal x=Withdrawal.open(new Sqlite(db),new Qualified(l.scope),ticket)){
                    cancel=x.markPending();yes("cancel_pending".equals(x.status()));yes(Arrays.equals(cancel,x.cancellation()));
                    try(Sqlite inspect=new Sqlite(db)){Object[] row=inspect.query("SELECT receipt,result,request_id,result_id FROM normal_selected WHERE scope_key=?",1,l.scope.key).get(0);yes(row[0]==null&&row[1]==null&&id(100).equals(row[2])&&id(101).equals(row[3]));}
                    auth.remote=false;deny(()->x.confirmed(cancel,canonicalBytes(new JSONObject().put("state","canceled"))));yes("cancel_pending".equals(x.status()));
                }
                deny(()->Withdrawal.open(new Sqlite(db),new Qualified(l.scope),ticket));
            }
            // Cold canceled/uncertain owner can reauthorize metadata only (no Selection text).
            Scope meta=new Scope(id(2),id(3),4,id(1),id(20),"fixture:alpha",id(10),hex('a'),hex('b'),"en");
            yes(revokedScope.key.equals(meta.key));Revocation auth=new Revocation(meta);
            try(Withdrawal x=withdrawal(db,meta,new LocalFence(meta),auth,()->{})){
                yes("cancel_pending".equals(x.status())&&Arrays.equals(cancel,x.cancellation()));
                byte[] wrong=canonicalBytes(parseCanonical(cancel,4096).put("agent_principal","fixture:beta"));
                byte[] ack=canonicalBytes(new JSONObject().put("state","canceled"));deny(()->x.confirmed(wrong,ack));yes(auth.proofs==0);
                x.confirmed(cancel,ack);x.confirmed(cancel,ack);yes("canceled".equals(x.status())&&x.markPending()==null);deny(x::cancellation);
            }
            try(Lane l=new Lane(db,cold,same,id(2),id(3),5)){deny(()->l.store.read(cold,same,accepted,l.auth));deny(()->send(l,transport));yes(transport.sends==1);}
            try(Lane l=new Lane(db,other,beta,id(2),id(4),2)){equal(l.store.read(other,beta,second,l.auth),secondResult);}
            // Lost prepare response reserves exactly once; no auto retry; metadata cancellation without receipt.
            Selection lost=selection(12,'b');SyntheticTransport lostTransport=new SyntheticTransport(receipt(lost,c,300));lostTransport.lose=true;
            Scope lostScope;
            try(Lane l=new Lane(db,lost,c,id(2),id(3),5)){lostScope=l.scope;deny(()->send(l,lostTransport));yes(l.store.pending(lost,c,l.auth));deny(()->send(l,lostTransport));yes(lostTransport.sends==1);}
            Scope missing=new Scope(id(2),id(3),6,id(1),id(20),"fixture:alpha",id(12),hex('a'),hex('b'),"en");yes(lostScope.key.equals(missing.key));
            try(Withdrawal x=withdrawal(db,missing,new LocalFence(missing),new Revocation(missing),()->{})){byte[] m=x.markPending();yes(m!=null);x.confirmed(m,canonicalBytes(new JSONObject().put("state","canceled")));yes("canceled".equals(x.status()));}
            // Revocation fence races a write; transaction rolls back before commit.
            Selection race=selection(13,'b');
            try(Lane l=new Lane(db,race,c,id(2),id(3),7)){
                l.sql.afterWrite=l.fence::retire;deny(()->l.store.reserve(race,c,envelope(race,c),l.auth));
                yes(l.sql.query("SELECT 1 FROM normal_selected WHERE scope_key=?",1,l.scope.key).isEmpty());
            }
            // Same key with malformed scope bytes is a hold, never mistaken for absent.
            Scope malformed=new Scope(id(2),id(3),1,selection(14,'b'),c);
            try(Sqlite sql=new Sqlite(db)){sql.begin();sql.exec("INSERT INTO normal_selected(scope_key,scope,envelope_digest,state) VALUES(?,?,?,'reserved')",malformed.key,new byte[]{1},hex('f'));sql.finish(true);}
            try(Lane l=new Lane(db,selection(14,'b'),c,id(2),id(3),1)){deny(()->l.store.readReceipt(l.selected,l.recipient,l.auth));}
            // Commit succeeded but acknowledgment was lost: cold sees reserved
            // and does not re-disclose transcript, even if UI offers retry.
            Selection uncertain=selection(15,'b');SyntheticTransport t3=new SyntheticTransport(receipt(uncertain,c,400));
            try(Lane l=new Lane(db,uncertain,c,id(2),id(3),1)){l.sql.loseCommit=true;deny(()->send(l,t3));yes(t3.sends==0);deny(()->l.store.pending(uncertain,c,l.auth));}
            try(Lane l=new Lane(db,uncertain,c,id(2),id(3),2)){yes(l.store.pending(uncertain,c,l.auth));deny(()->send(l,t3));yes(t3.sends==0);}
            Selection lostResult=selection(16,'b');JSONObject rr=receipt(lostResult,c,500),res=result(rr,501,"Durable result after lost ack");
            SyntheticTransport t4=new SyntheticTransport(rr);
            try(Lane l=new Lane(db,lostResult,c,id(2),id(3),1)){send(l,t4);l.sql.loseCommit=true;deny(()->l.store.put(lostResult,c,rr,res,l.auth));deny(()->l.store.read(lostResult,c,rr,l.auth));}
            try(Lane l=new Lane(db,lostResult,c,id(2),id(3),2)){equal(l.store.read(lostResult,c,rr,l.auth),res);l.store.put(lostResult,c,rr,res,l.auth);}
            // Expired/retired independent qualified lease must deny before normal use.
            try(Lane l=new Lane(db,lostResult,c,id(2),id(3),2)){l.lease.live=false;deny(()->l.store.read(lostResult,c,rr,l.auth));}
            // A different installation cannot cancel an existing recipient request.
            Scope foreignCancel=new Scope(id(98),id(3),2,id(1),id(20),"fixture:alpha",id(16),hex('a'),hex('b'),"en");
            try(Withdrawal x=withdrawal(db,foreignCancel,new LocalFence(foreignCancel),new Revocation(foreignCancel),()->{})){deny(x::markPending);}
            try(Lane l=new Lane(db,lostResult,c,id(2),id(3),2)){equal(l.store.read(lostResult,c,rr,l.auth),res);}
            // Explicit provisioning/row budget is finite; no silently evicted tombstones.
            try(Sqlite sql=new Sqlite(db)){
                int count=((Number)sql.query("SELECT count(*) FROM normal_selected",1).get(0)[0]).intValue();sql.begin();
                try(PreparedStatement insert=sql.statement("INSERT INTO normal_selected(scope_key,scope,envelope_digest,state) VALUES(?,?,?,'reserved')")){
                    for(int i=count;i<NormalSelectedResultSchema.MAX_ROWS;i++){insert.setString(1,String.format(java.util.Locale.ROOT,"%064x",i));insert.setBytes(2,new byte[]{1});insert.setString(3,hex('f'));insert.addBatch();}
                    yes(insert.executeBatch().length==NormalSelectedResultSchema.MAX_ROWS-count);
                }sql.finish(true);
            }
            Selection full=selection(17,'b');SyntheticTransport deniedAtLimit=new SyntheticTransport(receipt(full,c,600));
            try(Lane l=new Lane(db,full,c,id(2),id(3),1)){deny(()->send(l,deniedAtLimit));yes(deniedAtLimit.sends==0);}

        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){for(Path p:(Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator)Files.deleteIfExists(p);}}
        System.out.println("NORMAL_SELECTED_RESULT_STORE actual SQLite checks="+checks);
    }
}
