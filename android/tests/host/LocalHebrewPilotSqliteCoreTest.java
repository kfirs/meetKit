package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.sql.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.TimeUnit;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Actual host SQLite via pinned Xerial JDBC. Tests the SAME pure SQL engine
 * as Android driver; no Android device, account, recording, trust or agent. */
public final class LocalHebrewPilotSqliteCoreTest {
    static int checks;
    static final String OWNER="11111111-1111-4111-8111-111111111111",INSTALL="22222222-2222-4222-8222-222222222222",
        MID="33333333-3333-4333-8333-333333333333",PACK="44444444-4444-4444-8444-444444444444",SECOND="55555555-5555-4555-8555-555555555555";
    static String digest(char c){char[] b=new char[64];Arrays.fill(b,c);return new String(b);}
    static Identity identity(long epoch)throws Exception{return new Identity(OWNER,INSTALL,CHANNEL,"com.inpersonmeetkit.app",digest('a'),digest('b'),epoch);}
    static Gesture gesture(Action a,String mid)throws Exception{return new Gesture(Source.LOCAL_OWNER_UI,a,UUID.randomUUID().toString(),mid);}
    static void yes(boolean ok){checks++;if(!ok)throw new AssertionError("case "+checks);}
    interface Work{void run()throws Exception;}
    static void deny(Work w)throws Exception{boolean denied=false;try{w.run();}catch(IOException|SQLException e){denied=true;}yes(denied);}
    static final class F implements LocalHebrewPilotSqliteCore.Evidence{
        Identity i;Pack p;boolean idle=true,allow=true,uncertain;Witness witness;
        F(long epoch,boolean installed)throws Exception{i=identity(epoch);if(installed)p=new Pack(i,PACK,digest('c'),MODEL,AAR);}
        public Environment current()throws Exception{return new Environment(i,p,idle);}
        public boolean authenticLocal(Gesture g,Identity expected)throws Exception{
            if(uncertain)throw new IOException("synthetic uncertain");return allow&&i.same(expected)&&g.source==Source.LOCAL_OWNER_UI;
        }
        public Witness originalWitness(String mid){return witness!=null&&witness.original.meeting.equals(mid)?witness:null;}
    }
    static final class Jdbc implements LocalHebrewPilotSqliteCore.Driver,AutoCloseable{
        final Connection c;boolean tx,dirty;int dirtyCommits,crashAt,rollbackAt,loseAt;boolean beforeCrash;
        Jdbc(Path path,boolean existing)throws Exception{
            if(existing&&!Files.isRegularFile(path))throw new IOException();if(!existing&&Files.exists(path))throw new IOException();
            c=DriverManager.getConnection("jdbc:sqlite:"+path.toString());
            try(Statement s=c.createStatement()){s.execute("PRAGMA journal_mode=DELETE");s.execute("PRAGMA synchronous=FULL");s.execute("PRAGMA foreign_keys=ON");}
        }
        private void statement(String q)throws SQLException{try(Statement s=c.createStatement()){s.execute(q);}}
        @Override public void begin()throws Exception{if(tx)throw new IOException();statement("BEGIN IMMEDIATE");tx=true;dirty=false;}
        @Override public void finish(boolean commit)throws Exception{
            if(!tx)throw new IOException();
            int count=dirty&&commit?++dirtyCommits:0;
            if(count>0&&count==crashAt&&beforeCrash)Runtime.getRuntime().halt(77);
            if(count>0&&count==rollbackAt){statement("ROLLBACK");tx=false;throw new IOException("synthetic rollback");}
            try{statement(commit?"COMMIT":"ROLLBACK");}finally{tx=false;}
            if(count>0&&count==crashAt)Runtime.getRuntime().halt(77);
            if(count>0&&count==loseAt)throw new IOException("synthetic lost commit acknowledgement");
        }
        private PreparedStatement prep(String sql,Object[] args)throws SQLException{
            PreparedStatement p=c.prepareStatement(sql);for(int i=0;i<args.length;i++)p.setObject(i+1,args[i]);return p;
        }
        @Override public int exec(String sql,Object... args)throws Exception{
            if(!tx)throw new IOException();dirty=true;
            try(PreparedStatement p=prep(sql,args)){p.execute();}
            try(Statement s=c.createStatement();ResultSet r=s.executeQuery("SELECT changes()")){r.next();return r.getInt(1);}
        }
        @Override public List<Object[]> query(String sql,int max,Object... args)throws Exception{
            List<Object[]> rows=new ArrayList<>();
            try(PreparedStatement p=prep(sql,args);ResultSet r=p.executeQuery()){
                int len=r.getMetaData().getColumnCount();while(r.next()){
                    if(rows.size()>=max||len>16)throw new IOException();Object[] values=new Object[len];
                    for(int i=0;i<len;i++){Object o=r.getObject(i+1);if(o instanceof Integer||o instanceof Long)o=((Number)o).longValue();values[i]=o;}rows.add(values);
                }
            }return rows;
        }
        @Override public void close()throws Exception{c.close();}
    }
    static LocalHebrewPilotSqliteCore core(Jdbc d,F f,Identity expected,boolean create)throws Exception{
        LocalHebrewPilotSqliteCore s=new LocalHebrewPilotSqliteCore(d,f,expected);if(create)s.initializeNew();s.verifyExisting();return s;
    }
    static LocalHebrewPilotAuthorization ctrl(LocalHebrewPilotSqliteCore s)throws Exception{return new LocalHebrewPilotAuthorization(s,s);}
    static void setup(Path path)throws Exception{
        F f=new F(1,false);try(Jdbc db=new Jdbc(path,false)){
            LocalHebrewPilotSqliteCore s=core(db,f,f.i,true);LocalHebrewPilotAuthorization c=ctrl(s);
            State staged=c.beginSetup(gesture(Action.ENABLE_LOCAL,null));yes(staged.phase==Phase.PREPARING);
            f.p=new Pack(f.i,PACK,digest('c'),MODEL,AAR);yes(c.completeSetup(staged).phase==Phase.ACTIVE);
        }
    }
    static int child(Path path,String mode,String arg)throws Exception{
        String java=Paths.get(System.getProperty("java.home"),"bin","java").toString();
        Process p=new ProcessBuilder(java,"-cp",System.getProperty("java.class.path"),LocalHebrewPilotSqliteCoreTest.class.getName(),path.toString(),mode,arg).redirectErrorStream(true).start();
        if(!p.waitFor(20,TimeUnit.SECONDS)){p.destroyForcibly();throw new IOException("test timeout");}
        ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[1024];int n;
        while((n=p.getInputStream().read(b))!=-1){if(out.size()+n>32768)throw new IOException();out.write(b,0,n);}
        int code=p.exitValue();if(code!=0&&code!=77)throw new IOException("synthetic child: "+out.toString("UTF-8"));return code;
    }
    static void childMain(String[] args)throws Exception{
        F f=new F(1,true);try(Jdbc db=new Jdbc(Paths.get(args[0]),true)){
            LocalHebrewPilotAuthorization c=ctrl(core(db,f,f.i,false));
            if("active".equals(args[1])){if(c.snapshot().phase!=Phase.ACTIVE)throw new IOException();c.admitOriginalCapture(MID,new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,args[2],MID));return;}
            if("crash".equals(args[1])){db.crashAt=Integer.parseInt(args[2]);}
            else if("before".equals(args[1])){db.crashAt=Integer.parseInt(args[2]);db.beforeCrash=true;}
            else if(!"revoke".equals(args[1]))throw new IOException();
            c.revoke(gesture(Action.DISCONNECT_LOCAL,null));
        }
    }
    public static void main(String[] args)throws Exception{
        if(args.length>0){childMain(args);return;}
        Path root=Files.createTempDirectory("local-hebrew-sqlite-fixture-");
        try{
            Path p=root.resolve("normal.sqlite");setup(p);String nonce=UUID.randomUUID().toString();yes(child(p,"active",nonce)==0);
            F f=new F(1,true);try(Jdbc db=new Jdbc(p,true)){
                LocalHebrewPilotSqliteCore s=core(db,f,f.i,false);LocalHebrewPilotAuthorization c=ctrl(s);yes(c.snapshot().phase==Phase.ACTIVE);
                yes(!s.consume(new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,nonce,MID),f.i));
                deny(()->c.admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));
                CaptureAdmission a=c.admitOriginalCapture(SECOND,gesture(Action.NORMAL_CAPTURE_START,SECOND));f.witness=new Witness(a,digest('1'),digest('2'),digest('3'));
                LocalHebrewPilotAuthorization.Processing work=c.beginLocal(f.witness,gesture(Action.TRANSCRIBE_LOCAL,SECOND),false);yes(work.current());work.cancel();yes(!work.claim());work.release(true);
                State stale=s.read();yes(!s.compareAndSet(stale.revision-1,stale));
                f.p=new Pack(f.i,UUID.randomUUID().toString(),digest('d'),MODEL,AAR);deny(()->c.beginLocal(f.witness,gesture(Action.REOPEN_LOCAL,SECOND),true));f.p=new Pack(f.i,PACK,digest('c'),MODEL,AAR);
            }
            yes(child(p,"revoke","unused")==0);
            try(Jdbc db=new Jdbc(p,true)){
                LocalHebrewPilotSqliteCore s=core(db,f,f.i,false);yes(s.read().phase==Phase.REVOKED);deny(()->s.current());
                F newEpoch=new F(2,true);LocalHebrewPilotSqliteCore n=core(db,newEpoch,newEpoch.i,false);LocalHebrewPilotAuthorization c=ctrl(n);
                State stage=c.beginSetup(gesture(Action.ENABLE_LOCAL,null));yes(c.completeSetup(stage).phase==Phase.ACTIVE);deny(()->s.current());
            }
            Path minimum=root.resolve("minimum.sqlite");setup(minimum);
            try(Jdbc db=new Jdbc(minimum,true)){
                F stale=new F(1,true),fresh=new F(2,true);LocalHebrewPilotSqliteCore old=core(db,stale,fresh.i,false);
                deny(()->old.current());deny(()->ctrl(old).admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));
                LocalHebrewPilotSqliteCore newer=core(db,fresh,fresh.i,false);yes(newer.current().identity.authorityEpoch==2);
                deny(()->ctrl(newer).admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));
                Identity wrong=new Identity(MID,INSTALL,CHANNEL,"com.inpersonmeetkit.app",digest('a'),digest('b'),2);deny(()->core(db,fresh,wrong,false));
            }
            // Crash in actual SQLite: after pending commit, during atomic
            // consume+retire before commit (rollback recovery), after commit
            // before ack, and after revoke-journal commit.
            for(String mode:new String[]{"after1","before2","after2","after3"}){
                Path q=root.resolve(mode+".sqlite");setup(q);
                yes(child(q,mode.startsWith("before")?"before":"crash",mode.substring(mode.length()-1))==77);
                try(Jdbc db=new Jdbc(q,true)){
                    F fixture=new F(1,true);LocalHebrewPilotSqliteCore s=core(db,fixture,fixture.i,false);
                    if(mode.equals("after1")||mode.equals("before2")){deny(()->s.read());deny(()->s.current());}
                    else {yes(s.read().phase==(mode.equals("after2")?Phase.ACTIVE:Phase.REVOKED));deny(()->s.current());deny(()->ctrl(s).admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));}
                }
            }
            // Actual rollback during second disconnect transaction; durable
            // pending/unknown hold refuses cold. Definite false is not consume.
            Path rollback=root.resolve("rollback.sqlite");setup(rollback);
            try(Jdbc db=new Jdbc(rollback,true)){
                F fixture=new F(1,true);LocalHebrewPilotSqliteCore s=core(db,fixture,fixture.i,false);
                fixture.allow=false;yes(!s.consume(gesture(Action.DISCONNECT_LOCAL,null),fixture.i));fixture.allow=true;yes(s.current().identity.same(fixture.i));
                db.rollbackAt=2;deny(()->ctrl(s).revoke(gesture(Action.DISCONNECT_LOCAL,null)));deny(()->s.current());
            }
            try(Jdbc db=new Jdbc(rollback,true)){F fixture=new F(1,true);deny(()->core(db,fixture,fixture.i,false).read());}
            // Commit acknowledgement lost after atomic retirement; hold remains cold.
            Path lost=root.resolve("lost.sqlite");setup(lost);
            try(Jdbc db=new Jdbc(lost,true)){F fixture=new F(1,true);LocalHebrewPilotSqliteCore s=core(db,fixture,fixture.i,false);db.loseAt=2;deny(()->ctrl(s).revoke(gesture(Action.DISCONNECT_LOCAL,null)));deny(()->s.current());}
            try(Jdbc db=new Jdbc(lost,true)){F fixture=new F(1,true);deny(()->core(db,fixture,fixture.i,false).current());}
            Path direct=root.resolve("direct.sqlite");F d=new F(1,true);
            try(Jdbc db=new Jdbc(direct,false)){
                LocalHebrewPilotSqliteCore s=core(db,d,d.i,true);
                State fake=decodeJournalMetadata(1,Phase.PREPARING,d.i,null);deny(()->s.compareAndSet(0,fake));yes(s.read()==null);
                LocalHebrewPilotAuthorization c=ctrl(s);State pending=c.beginSetup(gesture(Action.ENABLE_LOCAL,null));
                LocalHebrewPilotAuthorization cold=ctrl(s);deny(()->cold.completeSetup(cold.snapshot()));State fresh=cold.beginSetup(gesture(Action.ENABLE_LOCAL,null));yes(cold.completeSetup(fresh).phase==Phase.ACTIVE);deny(()->c.completeSetup(pending));
                deny(()->{try(Statement x=db.c.createStatement()){x.execute("UPDATE pilot_owner SET observed_epoch=0,sequence=sequence+1 WHERE id=1");}});
                deny(()->{try(Statement x=db.c.createStatement()){x.execute("DELETE FROM pilot_event");}});
                try(Statement x=db.c.createStatement()){x.execute("PRAGMA synchronous=NORMAL");}deny(()->s.current());
            }
            Path foreign=root.resolve("foreign.sqlite");setup(foreign);
            F own=new F(1,true);try(Jdbc db=new Jdbc(foreign,true);Jdbc other=new Jdbc(minimum,true)){
                LocalHebrewPilotAuthorization otherCtrl=ctrl(core(other,own,own.i,false));CaptureAdmission a=otherCtrl.admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID));
                own.witness=new Witness(a,digest('1'),digest('2'),digest('3'));LocalHebrewPilotAuthorization thisCtrl=ctrl(core(db,own,own.i,false));
                deny(()->thisCtrl.beginLocal(own.witness,gesture(Action.TRANSCRIBE_LOCAL,MID),false));
            }
            // Real SQLite rollback header positive, actual WAL header and
            // sidecars negative. No mode conversion by the pure gate.
            byte[] rollbackHeader=Arrays.copyOf(Files.readAllBytes(direct),100);
            LocalHebrewPilotSqliteCore.requireRollbackHeader(rollbackHeader,Files.size(direct));yes(true);
            byte[] invalid=rollbackHeader.clone();invalid[0]=0;deny(()->LocalHebrewPilotSqliteCore.requireRollbackHeader(invalid,Files.size(direct)));
            deny(()->LocalHebrewPilotSqliteCore.requireRollbackHeader(rollbackHeader,Files.size(direct)+1));
            Path wal=root.resolve("wal.sqlite");setup(wal);
            try(Connection wdb=DriverManager.getConnection("jdbc:sqlite:"+wal.toString());Statement q=wdb.createStatement()){
                try(ResultSet mode=q.executeQuery("PRAGMA journal_mode=WAL")){yes(mode.next()&&"wal".equalsIgnoreCase(mode.getString(1)));}
                q.execute("CREATE TABLE wal_probe(v INTEGER)");q.execute("INSERT INTO wal_probe VALUES(1)");
                yes(Files.exists(root.resolve("wal.sqlite-wal"))&&Files.exists(root.resolve("wal.sqlite-shm")));
                byte[] actualWal=Arrays.copyOf(Files.readAllBytes(wal),100);yes(actualWal[18]==2&&actualWal[19]==2);
                deny(()->LocalHebrewPilotSqliteCore.requireRollbackHeader(actualWal,Files.size(wal)));
            }
            byte[] closedWal=Arrays.copyOf(Files.readAllBytes(wal),100);yes(closedWal[18]==2&&closedWal[19]==2);
            deny(()->LocalHebrewPilotSqliteCore.requireRollbackHeader(closedWal,Files.size(wal)));
            Path corrupt=root.resolve("corrupt.sqlite");setup(corrupt);
            try(Jdbc db=new Jdbc(corrupt,true)){
                F fixture=new F(1,true);try(Statement x=db.c.createStatement()){x.execute("UPDATE pilot_owner SET sequence=sequence+1,payload=x'01' WHERE id=1");}
                deny(()->core(db,fixture,fixture.i,false));
            }
            Path schema=root.resolve("schema.sqlite");setup(schema);
            try(Jdbc db=new Jdbc(schema,true)){
                F fixture=new F(1,true);try(Statement x=db.c.createStatement()){x.execute("PRAGMA user_version=1");}
                deny(()->core(db,fixture,fixture.i,false));yes(((Number)db.query("PRAGMA user_version",1).get(0)[0]).longValue()==1);
            }
            System.out.println("LOCAL_HEBREW_SQLITE_AUTHORITY checks="+checks+" abrupt_child_crashes=4");
        }finally{try(java.util.stream.Stream<Path> walk=Files.walk(root)){for(Path x:walk.sorted(Comparator.reverseOrder()).toArray(Path[]::new))Files.delete(x);}}
    }
}
