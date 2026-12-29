package com.inpersonmeetkit.app;
import android.util.AtomicFile;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import static com.inpersonmeetkit.app.LocalParticipantRoster.*;

public final class LocalParticipantRosterTest {
    static int checks;
    static void ok(boolean b,String label){checks++;if(!b)throw new AssertionError(label);}
    interface Work {void run()throws Exception;}
    static void rejects(Work w)throws Exception{try{w.run();throw new AssertionError("accepted invalid");}catch(IOException expected){checks++;}}
    static String id(int n){return String.format(Locale.ROOT,"00000000-0000-4000-8000-%012d",n);}
    static final Scope FIRST,SECOND,OTHER,CROSS_SOURCE;
    static{try{FIRST=new Scope(id(1),id(2),id(3));SECOND=new Scope(id(1),id(4),id(3));OTHER=new Scope(id(5),id(2),id(3));CROSS_SOURCE=new Scope(id(1),id(2),id(6));}catch(IOException e){throw new ExceptionInInitializerError(e);}}
    static class Gate implements Authority {
        final Scope allowed;final AtomicInteger closed=new AtomicInteger();volatile boolean enabled=true;int failAt=0,count=0;
        Gate(Scope allowed){this.allowed=allowed;}
        public Lease acquire(Scope ignored){return new Lease(){
            public boolean current(Scope scope){synchronized(Gate.this){count++;return enabled&&allowed.equals(scope)&&(failAt==0||count<failAt);}}
            public void close(){closed.incrementAndGet();}
        };}
    }
    static void rejectBytes(LocalParticipantRoster store,Path file,byte[] invalid,Gate gate,long revision)throws Exception{
        Files.write(file,invalid);
        rejects(()->store.read(FIRST,gate));rejects(()->add(store,FIRST,revision,"Overwrite",gate));
        ok(Arrays.equals(invalid,Files.readAllBytes(file)),"invalid bytes preserved after read/edit");
    }
    static Snapshot add(LocalParticipantRoster store,Scope scope,long revision,String name,Authority authority)throws Exception{
        return store.change(scope,revision,Action.ADD,null,name,true,authority);
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("meetmekit-synthetic-roster-");
        try{
            LocalParticipantRoster store=new LocalParticipantRoster(root.toFile());Gate a=new Gate(FIRST),b=new Gate(SECOND),other=new Gate(OTHER),source=new Gate(CROSS_SOURCE);
            ok(store.read(FIRST,a).people.isEmpty()&&store.read(FIRST,a).revision==0,"absent");
            ok(!Files.exists(root.resolve("local-participants-v1")),"read creates nothing");
            rejects(()->store.change(FIRST,0,Action.ADD,null,"Synthetic",false,a));
            rejects(()->store.read(FIRST,other));rejects(()->add(store,SECOND,0,"Other",a));rejects(()->store.read(FIRST,source));rejects(()->add(store,CROSS_SOURCE,0,"Other source",a));
            Snapshot first=add(store,FIRST,0,"  דָּנָה  ",a);
            ok(first.revision==1&&first.people.size()==1&&first.people.get(0).name.equals("דָּנָה"),"hebrew");
            String dana=first.people.get(0).id;
            Snapshot second=add(store,FIRST,1,"Cafe\u0301",a);
            ok(second.revision==2&&second.people.stream().anyMatch(x->x.name.equals("Café")),"NFC");
            rejects(()->add(store,FIRST,2,"CAFÉ",a));rejects(()->add(store,FIRST,1,"stale",a));
            for(String invalid:new String[]{"","  ","123","a\u202eb","a\u200b","line\nbreak","<script>","x".repeat(81)})rejects(()->add(store,FIRST,2,invalid,a));
            rejects(()->store.change(FIRST,2,Action.RENAME,id(99),"Fake",true,a));
            rejects(()->store.change(FIRST,2,Action.ADD,id(99),"Fake",true,a));
            Snapshot renamed=store.change(FIRST,2,Action.RENAME,dana,"Dana",true,a);
            ok(renamed.revision==3&&renamed.people.stream().anyMatch(x->x.id.equals(dana)&&x.name.equals("Dana")),"stable id rename");
            ok(first.people.get(0).name.equals("דָּנָה"),"immutable earlier snapshot");
            Snapshot otherMeeting=add(store,SECOND,0,"Dana",b),otherOwner=add(store,OTHER,0,"Dana",other);
            Snapshot differentSource=add(store,CROSS_SOURCE,0,"Dana",source);
            ok(otherMeeting.revision==1&&otherOwner.revision==1&&differentSource.revision==1&&store.read(FIRST,a).revision==3,"meeting/owner/source scoped");
            Snapshot removed=store.change(FIRST,3,Action.DELETE,dana,null,true,a);
            ok(removed.revision==4&&removed.people.size()==1&&removed.people.get(0).name.equals("Café"),"delete local");
            ok(store.read(SECOND,b).people.size()==1&&store.read(OTHER,other).people.size()==1&&store.read(CROSS_SOURCE,source).people.size()==1,"no cross-scope deletion");
            rejects(()->store.change(FIRST,4,Action.DELETE,dana,null,true,a));
            LocalParticipantRoster reopened=new LocalParticipantRoster(root.toFile());
            ok(reopened.read(FIRST,a).revision==4,"reopen authoritative");
            AtomicFile.skipNextFinish=true;rejects(()->add(reopened,FIRST,4,"Lost",a));
            ok(reopened.read(FIRST,a).revision==4&&reopened.read(FIRST,a).people.size()==1,"ambiguous commit not projected");
            Gate expiring=new Gate(FIRST);expiring.failAt=3;rejects(()->add(reopened,FIRST,4,"Stale",expiring));
            ok(expiring.closed.get()==1&&reopened.read(FIRST,a).revision==4,"selection lease released; no commit");
            Gate denied=new Gate(FIRST);denied.enabled=false;rejects(()->reopened.read(FIRST,denied));ok(denied.closed.get()==1,"denial releases lease");
            CountDownLatch ready=new CountDownLatch(2),go=new CountDownLatch(1);
            ExecutorService pool=Executors.newFixedThreadPool(2);List<Future<Boolean>> attempts=new ArrayList<>();
            try{
                for(String name:new String[]{"One","Two"})attempts.add(pool.submit(()->{ready.countDown();go.await();try{add(reopened,FIRST,4,name,a);return true;}catch(IOException stale){return false;}}));
                ok(ready.await(2,TimeUnit.SECONDS),"workers ready");go.countDown();
                int won=0;for(Future<Boolean> result:attempts)if(result.get(5,TimeUnit.SECONDS))won++;
                ok(won==1&&reopened.read(FIRST,a).revision==5,"CAS one winner");
            }finally{pool.shutdownNow();}
            for(int n=2;n<32;n++)add(reopened,SECOND,n-1,"Person "+n,b);
            // Count from original 1 through Person 31 = 31 people; one more accepted.
            Snapshot full=add(reopened,SECOND,31,"Person 32",b);
            ok(full.people.size()==32,"bound32");rejects(()->add(reopened,SECOND,32,"Person 33",b));
            // Corrupt/oversized exact scope file must fail, not read as empty or rewrite.
            Path directory=root.resolve("local-participants-v1");
            Path selected;
            try(java.util.stream.Stream<Path> paths=Files.list(directory)){selected=paths.filter(x->{try{
                String raw=Files.readString(x);
                return raw.contains(FIRST.meeting)&&raw.contains(FIRST.owner)&&raw.contains(FIRST.source);
            }catch(IOException ex){return false;}}).findFirst().orElseThrow();}
            byte[] canonical=Files.readAllBytes(selected);String json=new String(canonical,java.nio.charset.StandardCharsets.UTF_8);
            ok(json.startsWith("{\"schema\":\"meetmekit-local-participants-v1\",\"owner\":")&&json.contains("\"revision\":5,"),"deterministic schema");
            for(String invalid:new String[]{
                "{broken",json+"garbage",json+" {}",json+"\n"," "+json,
                json.replace("\"revision\":5,","\"revision\":5,\"revision\":5,"),
                json.replace("\"revision\":5,","\"revision\":\"5\","),
                json.replace("\"name\":\"Café\"","\"name\":true"),
                json.replace("\"name\":\"Café\"","\"name\":\"Caf\\u00e9\""),
                json.replace(FIRST.source,CROSS_SOURCE.source)
            }){
                ok(!json.equals(invalid),"test altered bytes");
                rejectBytes(reopened,selected,invalid.getBytes(java.nio.charset.StandardCharsets.UTF_8),a,5);
            }
            // Invalid UTF-8 inside a field. A permissive decoder would replace, not report.
            byte[] malformed=canonical.clone();
            for(int n=0;n<malformed.length-1;n++)if((malformed[n]&255)==0xc3&&(malformed[n+1]&255)==0xa9){malformed[n+1]=(byte)0x28;break;}
            ok(!Arrays.equals(canonical,malformed),"test invalid UTF-8 changed");
            rejectBytes(reopened,selected,malformed,a,5);
            Files.write(selected,canonical);ok(reopened.read(FIRST,a).revision==5,"canonical unchanged roundtrip");
            Files.write(selected,new byte[65537]);rejects(()->reopened.read(FIRST,a));
            Path outside=Files.createTempFile("synthetic-roster-outside-",".data");
            try{Files.delete(selected);Files.createSymbolicLink(selected,outside);rejects(()->reopened.read(FIRST,a));ok(Files.size(outside)==0,"symlink rejected untouched");}finally{Files.deleteIfExists(outside);}
            System.out.println("LocalParticipantRoster: "+checks+" checks passed; host AtomicFile double, synthetic metadata only.");
        }finally{
            try(java.util.stream.Stream<Path> path=Files.walk(root)){path.sorted(Comparator.reverseOrder()).forEach(x->{try{Files.delete(x);}catch(IOException e){throw new UncheckedIOException(e);}});}
        }
    }
}
