package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.sql.*;
import java.security.*;
import java.security.spec.X509EncodedKeySpec;
import java.util.*;
import java.util.concurrent.TimeUnit;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Synthetic real SQLite host test. No model data, Android or production authority. */
public final class VoiceModelSqliteCoreTest {
    private static final Scope S=scope("owner","install","epoch","he");
    private static final Scope FOREIGN=scope("foreign","install","epoch","he");
    private static final String INSTALL1=hash("install1"),INSTALL2=hash("install2");
    static int checks;
    static Scope scope(String o,String i,String e,String lang){try{return new Scope(o,i,e,Kind.ASR,lang);}catch(Exception x){throw new AssertionError(x);}}
    static String hash(String s){try{return digest(s);}catch(Exception x){throw new AssertionError(x);}}
    static void yes(boolean b){if(!b)throw new AssertionError("check "+checks);checks++;}
    interface Attempt {void run()throws Exception;}
    static void deny(Attempt a)throws Exception{try{a.run();throw new AssertionError("expected HOLD");}catch(IOException|SQLException expected){checks++;}}
    static final class Jdbc implements VoiceModelSqliteCore.Driver,AutoCloseable{
        final Connection c;boolean tx,dirty,crashBefore,crashAfter,lose,rollback;
        Jdbc(Path p,boolean existing)throws Exception{
            if(existing!=Files.isRegularFile(p))throw new IOException("fixture file");
            c=DriverManager.getConnection("jdbc:sqlite:"+p);
            sql("PRAGMA journal_mode=DELETE");sql("PRAGMA synchronous=FULL");sql("PRAGMA foreign_keys=ON");
        }
        void sql(String q)throws SQLException{try(Statement s=c.createStatement()){s.execute(q);}}
        @Override public void begin()throws Exception{need(!tx,"nested");sql("BEGIN IMMEDIATE");tx=true;dirty=false;}
        @Override public void finish(boolean commit)throws Exception{
            need(tx,"no transaction");
            if(commit&&dirty&&crashBefore)java.lang.Runtime.getRuntime().halt(73);
            if(commit&&dirty&&rollback){sql("ROLLBACK");tx=false;throw new IOException("rollback");}
            try{sql(commit?"COMMIT":"ROLLBACK");}finally{tx=false;}
            if(commit&&dirty&&crashAfter)java.lang.Runtime.getRuntime().halt(73);
            if(commit&&dirty&&lose)throw new IOException("lost commit response");
        }
        private PreparedStatement prep(String sql,Object[] a)throws Exception{PreparedStatement p=c.prepareStatement(sql);for(int i=0;i<a.length;i++)p.setObject(i+1,a[i]);return p;}
        @Override public int exec(String sql,Object... a)throws Exception{
            need(tx,"no transaction");dirty=true;try(PreparedStatement p=prep(sql,a)){p.execute();}
            try(Statement s=c.createStatement();ResultSet r=s.executeQuery("SELECT changes()")){r.next();return r.getInt(1);}
        }
        @Override public List<Object[]> query(String sql,int max,Object... a)throws Exception{
            List<Object[]> out=new ArrayList<>();
            try(PreparedStatement p=prep(sql,a);ResultSet r=p.executeQuery()){
                int cols=r.getMetaData().getColumnCount();
                while(r.next()){need(out.size()<max&&cols<=5,"query bound");Object[] row=new Object[cols];for(int i=0;i<cols;i++){Object o=r.getObject(i+1);if(o instanceof Integer||o instanceof Long)o=((Number)o).longValue();row[i]=o;}out.add(row);}
            }return out;
        }
        @Override public void close()throws Exception{c.close();}
    }
    static final class Host implements VoiceModelSqliteCore.Host,Authority,AssetStore{
        PublicKey key;long now=100;boolean revoked,skip,loseOwner;int check,verifyCount,expireOnVerify;
        VoiceModelSqliteCore core;
        Host(PublicKey k){key=k;}
        @Override public synchronized <T>T withOwner(Scope s,Work<T> a)throws Exception{
            current(s);if(skip)return null;T r=a.run();if(loseOwner)throw new IOException("lost fence acknowledgement");return r;
        }
        @Override public void current(Scope s)throws Exception{need(!revoked&&S.digest.equals(s.digest),"fixture scope");check++;}
        @Override public void verifyInstalled(Scope s,Descriptor d,VoiceModelReleaseApproval.Approval a,String i)throws Exception{
            current(s);if(++verifyCount==expireOnVerify)now=150;VoiceModelReleaseApproval.verify(a,s,d,key,now);
            need((i.equals(INSTALL1)&&d.revision.equals("v1"))||(i.equals(INSTALL2)&&d.revision.equals("v2")),"fixture install");
        }
        @Override public void verifyRelease(Scope s,Descriptor d,String receipt)throws Exception{
            State st=core.read(s);Installed i=st.active;
            // Registry fresh activation may use a different exact prepared record,
            // fixture is also checked via core CAS independently below.
            VoiceModelReleaseApproval.Approval a=byReceipt.get(receipt);
            need(a!=null&&receipt.equals(VoiceModelReleaseApproval.verify(a,s,d,key,now)),"fixture receipt");
        }
        final Map<String,VoiceModelReleaseApproval.Approval> byReceipt=new HashMap<>();
        @Override public Assets open(Scope s,String d,String i)throws Exception{
            Descriptor model=VoiceModelRegistryTest.model(i.equals(INSTALL1)?"v1":"v2",Kind.ASR,"he",Qualification.QUALIFIED);
            need(d.equals(model.digest),"fixture descriptor");
            return new Assets(){
                public String installSha(){return i;}
                public Set<String> inventory(){return model.assets.keySet();}
                public InputStream open(String role){return new ByteArrayInputStream(VoiceModelRegistryTest.DATA);}
                public void close(){}
            };
        }
    }
    static Descriptor model(String v)throws Exception{return VoiceModelRegistryTest.model(v,Kind.ASR,"he",Qualification.QUALIFIED);}
    static KeyPair key()throws Exception{KeyPairGenerator g=KeyPairGenerator.getInstance("RSA");g.initialize(2048);return g.generateKeyPair();}
    static VoiceModelReleaseApproval.Approval approve(KeyPair key,Descriptor d,long start,long end)throws Exception{
        String k=hex(MessageDigest.getInstance("SHA-256").digest(key.getPublic().getEncoded()));
        VoiceModelReleaseApproval.Approval draft=new VoiceModelReleaseApproval.Approval(S.digest,d.digest,k,start,end,new byte[256]);
        Signature signer=Signature.getInstance("SHA256withRSA");signer.initSign(key.getPrivate());signer.update(draft.body());
        return new VoiceModelReleaseApproval.Approval(S.digest,d.digest,k,start,end,signer.sign());
    }
    static VoiceModelSqliteCore open(Jdbc db,Host h,boolean fresh)throws Exception{
        VoiceModelSqliteCore c=new VoiceModelSqliteCore(db,S,h);if(fresh)c.initializeNew();c.verifyExisting();h.core=c;return c;
    }
    static State current(VoiceModelSqliteCore c)throws Exception{return c.within(S,()->c.read(S));}
    static State activate(VoiceModelSqliteCore c,Installed chosen,Installed previous)throws Exception{
        return c.within(S,()->{State old=c.read(S);State next=new State(old.generation+1,chosen,previous);need(c.compareAndSet(S,old,next),"fixture CAS");return next;});
    }
    static int child(Path db,Path pub,String mode,String approvalSha)throws Exception{
        String java=Paths.get(System.getProperty("java.home"),"bin","java").toString();
        Process p=new ProcessBuilder(java,"-cp",System.getProperty("java.class.path"),VoiceModelSqliteCoreTest.class.getName(),db.toString(),pub.toString(),mode,approvalSha).redirectErrorStream(true).start();
        if(!p.waitFor(20,TimeUnit.SECONDS)){p.destroyForcibly();throw new IOException("child timeout");}
        ByteArrayOutputStream output=new ByteArrayOutputStream();byte[] buf=new byte[1024];
        try(InputStream in=p.getInputStream()){for(int n;(n=in.read(buf))!=-1;){need(output.size()+n<=32768,"child output bound");output.write(buf,0,n);}}
        if(p.exitValue()!=73)throw new IOException("child did not halt "+output.toString("UTF-8"));return p.exitValue();
    }
    static void childMain(String[] args)throws Exception{
        PublicKey pub=KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(Files.readAllBytes(Paths.get(args[1]))));
        Host h=new Host(pub);try(Jdbc db=new Jdbc(Paths.get(args[0]),true)){
            VoiceModelSqliteCore c=open(db,h,false);State old=current(c);Installed i=new Installed(model("v2").digest,args[3],INSTALL2);
            db.crashBefore=args[2].equals("before");db.crashAfter=args[2].equals("after");
            activate(c,i,old.active);throw new AssertionError("must halt");
        }
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=0){childMain(args);return;}
        Path dir=Files.createTempDirectory("voice-model-sqlite-fixture-");Path file=dir.resolve("store.sqlite"),pub=dir.resolve("fixture-public.der");
        try{
            KeyPair key=key();Files.write(pub,key.getPublic().getEncoded());Host h=new Host(key.getPublic());Descriptor d1=model("v1"),d2=model("v2");
            VoiceModelReleaseApproval.Approval a1=approve(key,d1,50,150),a2=approve(key,d2,50,150);
            byte[] raw=VoiceModelRegistryMetadata.descriptor(d1);yes(VoiceModelRegistryMetadata.descriptor(raw).digest.equals(d1.digest));raw[raw.length-1]^=1;deny(()->VoiceModelRegistryMetadata.descriptor(raw));
            byte[] aRaw=VoiceModelRegistryMetadata.approval(a1);yes(VoiceModelRegistryMetadata.approval(aRaw).receipt().equals(a1.receipt()));aRaw[aRaw.length-1]^=1;deny(()->VoiceModelRegistryMetadata.approval(aRaw));
            Installed i1,i2;
            try(Jdbc db=new Jdbc(file,false)){
                VoiceModelSqliteCore c=open(db,h,true);
                yes(current(c).generation==0);
                deny(()->c.read(S));deny(()->c.within(FOREIGN,()->c.read(S)));
                i1=c.within(S,()->c.recordInstalled(S,d1,a1,INSTALL1));i2=c.within(S,()->c.recordInstalled(S,d2,a2,INSTALL2));
                yes(current(c).generation==0);yes(c.within(S,()->c.recordInstalled(S,d1,a1,INSTALL1)).canonical().equals(i1.canonical()));
                deny(()->c.within(S,()->c.recordInstalled(S,d2,a2,INSTALL1)));
                deny(()->c.within(S,()->{try{c.recordInstalled(S,d2,a2,INSTALL1);}catch(IOException expected){}return null;}));
                yes(current(c).generation==0);
                VoiceModelRegistry registry=new VoiceModelRegistry(Arrays.asList(d1,d2),Collections.singletonMap("adapter",(d,rt)->true),h,c,c,h);
                h.byReceipt.put(a1.receipt(),a1);h.byReceipt.put(a2.receipt(),a2);
                State initial=registry.activate(S,current(c),i1,VoiceModelRegistryTest.runtime("arm64-v8a"),Decision.INITIAL_INSTALL);
                yes(initial.generation==1&&initial.previous==null);
                Selection selection=registry.selection(S,d1.digest,VoiceModelRegistryTest.runtime("arm64-v8a"));
                Provenance result=registry.withSelected(S,selection,VoiceModelRegistryTest.runtime("arm64-v8a"),hash("source"),(d,a,p)->p);
                yes(result.generation==1&&result.descriptorSha.equals(d1.digest));
                h.revoked=true;deny(()->current(c));h.revoked=false;
                h.skip=true;deny(()->current(c));h.skip=false;yes(current(c).generation==1);
                h.now=150;deny(()->activate(c,i2,i1));h.now=100;yes(current(c).generation==1);
                h.expireOnVerify=h.verifyCount+3;deny(()->activate(c,i2,i1));h.now=100;h.expireOnVerify=0;
                yes(current(c).generation==1); // expiry after mutation, before actual commit rolls back
                db.rollback=true;deny(()->activate(c,i2,i1));db.rollback=false;deny(()->current(c)); // failed completion holds instance
            }
            try(Jdbc db=new Jdbc(file,true)){VoiceModelSqliteCore c=open(db,h,false);yes(current(c).generation==1&&current(c).active.canonical().equals(i1.canonical()));}
            yes(child(file,pub,"before",a2.receipt())==73);
            try(Jdbc db=new Jdbc(file,true)){VoiceModelSqliteCore c=open(db,h,false);yes(current(c).generation==1);}
            yes(child(file,pub,"after",a2.receipt())==73);
            try(Jdbc db=new Jdbc(file,true)){
                VoiceModelSqliteCore c=open(db,h,false);State upgraded=current(c);yes(upgraded.generation==2&&upgraded.active.canonical().equals(i2.canonical())&&upgraded.previous.canonical().equals(i1.canonical()));
            }
            try(Jdbc db=new Jdbc(file,true)){
                VoiceModelSqliteCore c=open(db,h,false);State old=current(c);
                yes(!c.within(S,()->c.compareAndSet(S,new State(1,i1,null),new State(2,i2,i1))));
                VoiceModelReleaseApproval.Approval renewed=approve(key,d2,60,160);
                Installed newReceipt=c.within(S,()->c.recordInstalled(S,d2,renewed,INSTALL2));yes(!newReceipt.approvalSha.equals(i2.approvalSha));
                State reauth=activate(c,newReceipt,old.previous);yes(reauth.generation==3&&reauth.previous.canonical().equals(i1.canonical()));
                db.lose=true;deny(()->activate(c,i1,reauth.active));db.lose=false;deny(()->current(c));
            }
            try(Jdbc db=new Jdbc(file,true)){
                VoiceModelSqliteCore c=open(db,h,false);State cold=current(c);yes(cold.generation==4&&cold.active.canonical().equals(i1.canonical()));
                yes(c.within(S,()->c.descriptor(S,i2)).digest.equals(d2.digest));yes(c.within(S,()->c.approval(S,i2)).receipt().equals(a2.receipt()));
                VoiceModelSqliteCore wrong=new VoiceModelSqliteCore(db,FOREIGN,h);deny(()->wrong.verifyExisting());
                h.loseOwner=true;deny(()->current(c));h.loseOwner=false;deny(()->current(c));
                VoiceModelSqliteCore recovered=open(db,h,false);yes(current(recovered).generation==4);
                // App-level schema prevents accidental UPDATE/DELETE of immutable rows.
                deny(()->db.sql("UPDATE model_install SET descriptor=zeroblob(length(descriptor))"));
                deny(()->db.sql("DELETE FROM release_approval"));
                deny(()->db.sql("DELETE FROM model_selection"));
                // Simulate storage corruption outside app API in the disposable fixture only:
                // restore exact trigger so metadata decoder, not missing schema, proves HOLD.
                db.sql("DROP TRIGGER model_install_update_hold");
                db.sql("UPDATE model_install SET descriptor=zeroblob(length(descriptor))");
                db.sql("CREATE TRIGGER model_install_update_hold BEFORE UPDATE ON model_install BEGIN SELECT RAISE(ABORT,'immutable_registry'); END");
                deny(()->current(recovered));
            }
            // A legal user table beginning sqliteX was falsely invisible to a
            // LIKE 'sqlite_%' filter: '_' is a one-character wildcard. Exact
            // non-null inventory must HOLD both warm and cold, preserve table.
            Path foreignSchema=dir.resolve("foreign-schema.sqlite");
            try(Jdbc db=new Jdbc(foreignSchema,false)){
                VoiceModelSqliteCore c=open(db,h,true);yes(current(c).generation==0);
                db.sql("CREATE TABLE sqliteXextra(id INTEGER)");
                yes(db.query("SELECT sql FROM sqlite_master WHERE name='sqliteXextra' AND sql IS NOT NULL",2).size()==1);
                yes(db.query("SELECT sql FROM sqlite_master WHERE name='sqliteXextra' AND name NOT LIKE 'sqlite_%'",2).isEmpty());
                deny(()->current(c));
                yes(db.query("SELECT sql FROM sqlite_master WHERE name='sqliteXextra'",2).size()==1);
            }
            try(Jdbc db=new Jdbc(foreignSchema,true)){
                deny(()->open(db,h,false));
                yes(db.query("SELECT sql FROM sqlite_master WHERE name='sqliteXextra'",2).size()==1);
            }
        }finally{
            try(java.util.stream.Stream<Path> paths=Files.walk(dir)){for(Path p:(Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator)Files.deleteIfExists(p);}
        }
        System.out.println("VOICE_MODEL_SQLITE_PASS:"+checks);
    }
}
