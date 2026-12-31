package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.nio.file.attribute.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.TimeUnit;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotFileAuthority.*;

public final class LocalHebrewPilotFileAuthorityTest {
    static int checks;
    static final String OWNER="11111111-1111-4111-8111-111111111111", INSTALL="22222222-2222-4222-8222-222222222222",
        MID="33333333-3333-4333-8333-333333333333", SECOND="55555555-5555-4555-8555-555555555555", PACK="44444444-4444-4444-8444-444444444444";
    static String hash(char c){char[] a=new char[64];Arrays.fill(a,c);return new String(a);}
    static Identity identity(long epoch)throws Exception{return new Identity(OWNER,INSTALL,CHANNEL,"com.inpersonmeetkit.app",hash('a'),hash('b'),epoch);}
    static Gesture g(Action a,String mid)throws Exception{return new Gesture(Source.LOCAL_OWNER_UI,a,UUID.randomUUID().toString(),mid);}
    static void yes(boolean b){checks++;if(!b)throw new AssertionError("case "+checks);}
    interface Work {void run()throws Exception;}
    static void deny(Work w)throws Exception{boolean no=false;try{w.run();}catch(IOException expected){no=true;}yes(no);}
    static final class Fixture implements Evidence{
        Identity identity;Pack pack;boolean idle=true,allow=true;
        Witness witness;
        Fixture(long epoch,boolean installed)throws Exception{identity=identity(epoch);if(installed)pack=new Pack(identity,PACK,hash('c'),MODEL,AAR);}
        public Environment current()throws Exception{return new Environment(identity,pack,idle);}
        public boolean authenticLocal(Gesture gesture,Identity expected){return allow&&identity.same(expected)&&gesture.source==Source.LOCAL_OWNER_UI;}
        public Witness originalWitness(String meeting){return witness!=null&&witness.original.meeting.equals(meeting)?witness:null;}
    }
    static Path fresh(Path parent,String name)throws Exception{
        return Files.createDirectory(parent.resolve(name),PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------")));
    }
    static LocalHebrewPilotFileAuthority open(Path p,Fixture f,Fault fault)throws Exception{return new LocalHebrewPilotFileAuthority(p,f.identity,f,fault);}
    static LocalHebrewPilotAuthorization ctrl(LocalHebrewPilotFileAuthority store)throws Exception{return new LocalHebrewPilotAuthorization(store,store);}
    static LocalHebrewPilotAuthorization setup(Path path,Fixture f)throws Exception{
        LocalHebrewPilotFileAuthority.initialize(path,f.identity);LocalHebrewPilotAuthorization c=ctrl(open(path,f,null));
        f.pack=null;State ticket=c.beginSetup(g(Action.ENABLE_LOCAL,null));yes(ticket.phase==Phase.PREPARING);
        f.pack=new Pack(f.identity,PACK,hash('c'),MODEL,AAR);yes(c.completeSetup(ticket).phase==Phase.ACTIVE);return c;
    }
    static int child(Path p,String mode,String arg)throws Exception{
        String javaBin=Paths.get(System.getProperty("java.home"),"bin","java").toString();
        Process proc=new ProcessBuilder(javaBin,"-cp",System.getProperty("java.class.path"),LocalHebrewPilotFileAuthorityTest.class.getName(),
            p.toString(),mode,arg).redirectErrorStream(true).start();
        if(!proc.waitFor(15,TimeUnit.SECONDS)){proc.destroyForcibly();throw new IOException("fixture timeout");}
        ByteArrayOutputStream captured=new ByteArrayOutputStream();byte[] buf=new byte[1024];int count;while((count=proc.getInputStream().read(buf))!=-1){if(captured.size()+count>32768)throw new IOException("fixture output bound");captured.write(buf,0,count);}byte[] out=captured.toByteArray();
        if(out.length>32768)throw new IOException("fixture output bound");
        int code=proc.exitValue();if(code!=0&&code!=77)throw new IOException("child failed: "+new String(out,java.nio.charset.StandardCharsets.UTF_8));
        return code;
    }
    static void childMain(String[] args)throws Exception{
        Path p=Paths.get(args[0]);String mode=args[1],arg=args[2];Fixture f=new Fixture(1,true);
        Fault fault="crash".equals(mode)?point->{if(point==Point.valueOf(arg))Runtime.getRuntime().halt(77);}:null;
        LocalHebrewPilotFileAuthority s=open(p,f,fault);LocalHebrewPilotAuthorization c=ctrl(s);
        if("active".equals(mode)){if(c.snapshot().phase!=Phase.ACTIVE)throw new IOException();c.admitOriginalCapture(MID,new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,arg,MID));}
        else if("revoke".equals(mode)||"crash".equals(mode))c.revoke(g(Action.DISCONNECT_LOCAL,null));
        else throw new IOException();
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=0){childMain(args);return;}
        Path base=Files.createTempDirectory("local-pilot-fixture-");
        try{
            Fixture f=new Fixture(1,false);Path p=fresh(base,"normal");LocalHebrewPilotAuthorization c=setup(p,f);
            LocalHebrewPilotFileAuthority store=open(p,f,null);yes(store.read().phase==Phase.ACTIVE);
            String nonce=UUID.randomUUID().toString();yes(child(p,"active",nonce)==0);
            Gesture replay=new Gesture(Source.LOCAL_OWNER_UI,Action.NORMAL_CAPTURE_START,nonce,MID);yes(!store.consume(replay,f.identity));
            LocalHebrewPilotAuthorization reopened=ctrl(store);
            deny(()->reopened.admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID)));
            CaptureAdmission ca=reopened.admitOriginalCapture(SECOND,g(Action.NORMAL_CAPTURE_START,SECOND));
            f.witness=new Witness(ca,hash('1'),hash('2'),hash('3'));
            LocalHebrewPilotAuthorization.Processing work=reopened.beginLocal(f.witness,g(Action.TRANSCRIBE_LOCAL,SECOND),false);
            yes(work.current());work.cancel();yes(!work.claim());work.release(true);
            // File-backed CAS must reject an old revision, and no source witness from journal.
            State stale=store.read();yes(!store.compareAndSet(stale.revision-1,stale));
            f.witness=null;deny(()->reopened.beginLocal(null,g(Action.REOPEN_LOCAL,MID),true));
            yes(child(p,"revoke","unused")==0);
            LocalHebrewPilotFileAuthority retired=open(p,f,null);yes(retired.read().phase==Phase.REVOKED);
            deny(()->retired.current());deny(()->ctrl(retired).admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID)));
            // New trusted epoch and fresh explicit setup, never inferred from old state.
            f.identity=identity(2);f.pack=new Pack(f.identity,PACK,hash('c'),MODEL,AAR);
            LocalHebrewPilotAuthorization again=ctrl(open(p,f,null));yes(again.snapshot().phase==Phase.REVOKED);
            State nt=again.beginSetup(g(Action.ENABLE_LOCAL,null));yes(again.completeSetup(nt).phase==Phase.ACTIVE);
            deny(()->open(p,new Fixture(1,true),null).current());
            // Independently supplied trusted minimum epoch is not merely
            // package/owner scope. Stale injected evidence must fail closed
            // even if the on-disk last durable observation was older.
            Path min=fresh(base,"minimum-epoch");Fixture staleEvidence=new Fixture(1,false);setup(min,staleEvidence);
            LocalHebrewPilotFileAuthority minBound=new LocalHebrewPilotFileAuthority(min,identity(2),staleEvidence,null);
            deny(()->minBound.current());deny(()->ctrl(minBound).admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID)));
            Fixture freshEvidence=new Fixture(2,true);LocalHebrewPilotFileAuthority freshBound=new LocalHebrewPilotFileAuthority(min,identity(2),freshEvidence,null);
            yes(freshBound.current().identity.authorityEpoch==2);
            deny(()->ctrl(freshBound).admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID))); // fresh setup still required
            // Reopening current package with a different trusted owner/install is not allowed.
            Identity wrong=new Identity(MID,INSTALL,CHANNEL,"com.inpersonmeetkit.app",hash('a'),hash('b'),2);
            deny(()->new LocalHebrewPilotFileAuthority(p,wrong,f,null).read());
            Pack previous=f.pack;f.pack=new Pack(f.identity,UUID.randomUUID().toString(),hash('d'),MODEL,AAR);
            deny(()->again.admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID)));f.pack=previous;
            // State decoding alone cannot mint a setup grant: private ledger
            // must contain the exact consumed ENABLE_LOCAL event at base revision.
            Path direct=fresh(base,"direct");Fixture d=new Fixture(1,true);LocalHebrewPilotFileAuthority.initialize(direct,d.identity);
            LocalHebrewPilotFileAuthority ds=open(direct,d,null);
            State fabricated=decodeJournalMetadata(1,Phase.PREPARING,d.identity,null);
            deny(()->ds.compareAndSet(0,fabricated));yes(ds.read()==null);
            deny(()->decodeJournalMetadata(1,Phase.ACTIVE,d.identity,null));
            deny(()->decodeJournalMetadata(-1,Phase.REVOKED,null,null));
            LocalHebrewPilotAuthorization dctrl=ctrl(ds);
            State inFlight=dctrl.beginSetup(g(Action.ENABLE_LOCAL,null));yes(ds.read().phase==Phase.PREPARING);
            LocalHebrewPilotAuthorization dcold=ctrl(open(direct,d,null));deny(()->dcold.completeSetup(dcold.snapshot()));
            State fresh=dcold.beginSetup(g(Action.ENABLE_LOCAL,null));yes(dcold.completeSetup(fresh).phase==Phase.ACTIVE);
            deny(()->dctrl.completeSetup(inFlight));
            // Same owner/installation/build/epoch but a foreign fixture's
            // original Begin nonce is not present in THIS durable event ledger.
            Path foreign=fresh(base,"foreign");Fixture foreignEvidence=new Fixture(1,false);
            LocalHebrewPilotAuthorization foreignCtrl=setup(foreign,foreignEvidence);
            CaptureAdmission foreignAdmission=foreignCtrl.admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID));
            d.witness=new Witness(foreignAdmission,hash('1'),hash('2'),hash('3'));
            deny(()->dcold.beginLocal(d.witness,g(Action.TRANSCRIBE_LOCAL,MID),false));
            // OS lock contention cannot bypass state/nonce transitions.
            try(java.nio.channels.FileChannel channel=java.nio.channels.FileChannel.open(direct.resolve("owner.lock"),StandardOpenOption.WRITE);
                java.nio.channels.FileLock lock=channel.lock()){
                deny(()->open(direct,d,null).read());
            }
            yes(open(direct,d,null).read().phase==Phase.ACTIVE);
            // Crash points in a real child JVM during the atomic disconnect nonce+epoch commit.
            for(Point point:Point.values()){
                Path q=fresh(base,"crash-"+point);Fixture x=new Fixture(1,false);setup(q,x);
                yes(child(q,"crash",point.name())==77);
                LocalHebrewPilotFileAuthority cold=open(q,new Fixture(1,true),null);
                if(point==Point.MARKER_CLEARED){
                    yes(cold.read().phase==Phase.ACTIVE); // stale metadata is NOT live authority
                    deny(()->cold.current());deny(()->ctrl(cold).admitOriginalCapture(MID,g(Action.NORMAL_CAPTURE_START,MID)));
                }else{
                    yes(Files.exists(q.resolve("pending")));deny(()->cold.read());deny(()->cold.current());
                }
            }
            // Definite false doesn't consume/retire. Explicit unknown hold survives cold.
            Path held=fresh(base,"held");Fixture h=new Fixture(1,false);setup(held,h);LocalHebrewPilotFileAuthority hs=open(held,h,null);
            h.allow=false;yes(!hs.consume(g(Action.DISCONNECT_LOCAL,null),h.identity));h.allow=true;yes(hs.current().identity.same(h.identity));
            hs.holdUnknownPilot();deny(()->open(held,h,null).read());deny(()->open(held,h,null).current());
            // During disconnect a simulated exception after marker durability cannot rearm.
            Path fail=fresh(base,"fail");Fixture ff=new Fixture(1,false);setup(fail,ff);
            LocalHebrewPilotFileAuthority fs=open(fail,ff,point->{if(point==Point.PENDING_SYNCED)throw new IOException("synthetic");});
            deny(()->ctrl(fs).revoke(g(Action.DISCONNECT_LOCAL,null)));deny(()->open(fail,ff,null).current());
            // Corruption, semantically malformed schema with recalculated integrity hash,
            // and orphan temp/path aliases hold; never auto-repair or overwrite.
            Path corrupt=fresh(base,"corrupt");Fixture cf=new Fixture(1,false);setup(corrupt,cf);Path meta=corrupt.resolve("owner.bin");
            byte[] original=Files.readAllBytes(meta),bad=original.clone();bad[20]^=1;Files.write(meta,bad,StandardOpenOption.TRUNCATE_EXISTING);
            deny(()->open(corrupt,cf,null).read());
            bad=original.clone();bad[7]=2;byte[] sum=MessageDigest.getInstance("SHA-256").digest(Arrays.copyOf(bad,bad.length-32));
            System.arraycopy(sum,0,bad,bad.length-32,32);Files.write(meta,bad,StandardOpenOption.TRUNCATE_EXISTING);deny(()->open(corrupt,cf,null).read());
            Files.write(meta,original,StandardOpenOption.TRUNCATE_EXISTING);Files.createFile(corrupt.resolve("orphan.tmp"));
            deny(()->open(corrupt,cf,null).read());Files.delete(corrupt.resolve("orphan.tmp"));
            Files.setPosixFilePermissions(meta,PosixFilePermissions.fromString("rw-r--r--"));deny(()->open(corrupt,cf,null));
            System.out.println("LOCAL_HEBREW_FILE_AUTHORITY checks="+checks+" abrupt_child_crashes=4");
        }finally{
            try(java.util.stream.Stream<Path> walk=Files.walk(base)){Path[] paths=walk.sorted(Comparator.reverseOrder()).toArray(Path[]::new);for(Path p:paths)Files.delete(p);}
        }
    }
}
