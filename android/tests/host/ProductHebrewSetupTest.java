package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.json.JSONObject;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;

/** Real host SQLite state transitions; synthetic approved identity, input
 * receipt and local gesture only. No model bytes or Android runtime. */
public final class ProductHebrewSetupTest {
    static final class Host implements ProductHebrewSetup.Host {
        final F f;final LocalHebrewPilotSqliteCore core;final LocalHebrewPilotAuthorization a;
        boolean reject,swap,denyClaim,closed;ProductHebrewSetup.Attempt cancelDuring;int verifies,stages,clears;
        Host(F f,LocalHebrewPilotSqliteCore core)throws Exception{this.f=f;this.core=core;a=ctrl(core);}
        public LocalHebrewPilotAuthorization authority(){return a;}
        public ProductHebrewSetup.VerifiedInputs verifyAndInstall(State ticket,SealedAacPcm.Cancellation stop)throws Exception{
            verifies++;if(cancelDuring!=null)cancelDuring.cancel();if(reject)throw new IOException("synthetic verification failure");
            Identity bound=swap?identity(2):ticket.identity;
            return new ProductHebrewSetup.VerifiedInputs(){
                public Identity identity(){return bound;}
                public String distributionReceiptSha(){return digest('d');}
                public boolean current(){return !closed&&!stop.canceled()&&bound.same(f.i);}
                public boolean claimCommit(){return !denyClaim&&current();}
                public void close(){closed=true;}
            };
        }
        public ProductHebrewSetup.VerifiedInputs verifyInstalled(State existing,SealedAacPcm.Cancellation stop)throws Exception{return verifyAndInstall(existing,stop);}
        public void stageVerified(ProductHebrewSetup.VerifiedInputs inputs,Pack pack)throws Exception{
            if(!inputs.current()||!pack.belongs(f.i))throw new IOException();stages++;f.p=pack;
        }
        public void clearStaged(){clears++;f.p=null;}
    }
    private static void runCase(Path path,String kind)throws Exception{
        F f=new F(1,false);Gesture g=gesture(Action.ENABLE_LOCAL,null);ProductHebrewSetup.Attempt attempt=new ProductHebrewSetup.Attempt();
        int expected=0;
        try(Jdbc db=new Jdbc(path,false)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,true);Host h=new Host(f,core);
            switch(kind){
                case "pre-cancel": attempt.cancel();break;
                case "cancel": h.cancelDuring=attempt;break;
                case "verify": h.reject=true;break;
                case "swap": h.swap=true;break;
                case "claim": h.denyClaim=true;break;
                case "lost": db.loseAt=db.dirtyCommits+3;break;
                case "no-owner": f.allow=false;break;
                case "remote": g=new Gesture(Source.AGENT,Action.ENABLE_LOCAL,UUID.randomUUID().toString(),null);break;
            }
            ProductHebrewSetup.Result r=ProductHebrewSetup.run(h,g,attempt);
            if("ok".equals(kind)){
                yes(r==ProductHebrewSetup.Result.VERIFIED_SETUP_RECEIPT&&h.closed&&h.stages==1&&h.clears==1);expected=1;
                yes(!attempt.cancel()&&f.p==null);yes(core.read().phase==Phase.ACTIVE);
                deny(()->h.a.admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));
            }else if("lost".equals(kind)){
                yes(r==ProductHebrewSetup.Result.HELD&&h.closed&&f.p==null);expected=1;
            }else if("pre-cancel".equals(kind)||"cancel".equals(kind)){
                yes(r==ProductHebrewSetup.Result.CANCELED&&h.stages==0);
            }else yes(r==ProductHebrewSetup.Result.HELD&&f.p==null);
            if("remote".equals(kind)||"pre-cancel".equals(kind)||"no-owner".equals(kind))yes(h.verifies==0);
        }
        try(Jdbc db=new Jdbc(path,true)){
            F cold=new F(1,false);LocalHebrewPilotSqliteCore core=core(db,cold,cold.i,false);State s=core.read();
            yes((s!=null&&s.phase==Phase.ACTIVE)==(expected==1));
            if(expected==1){
                yes(s.pack!=null&&s.pack.receiptSha.matches("[0-9a-f]{64}")&&s.identity.same(cold.i)&&s.revision==2);
                Host reopen=new Host(cold,core);int before=db.dirtyCommits;ProductHebrewSetup.Result status=ProductHebrewSetup.run(reopen,gesture(Action.ENABLE_LOCAL,null),new ProductHebrewSetup.Attempt());
                yes(status==ProductHebrewSetup.Result.VERIFIED_SETUP_RECEIPT&&s.same(core.read())&&db.dirtyCommits==before&&reopen.stages==0&&cold.p==null);
            }
            deny(()->ctrl(core).admitOriginalCapture(MID,gesture(Action.NORMAL_CAPTURE_START,MID)));
        }
    }
    static final class BadDistribution implements ProductHebrewDistribution.Source {
        Identity id;boolean live=true;long free=ProductHebrewDistribution.MIN_FREE_BYTES;String abi="arm64-v8a";int opens,entries;
        byte[] artifact={1,2,3};
        BadDistribution()throws Exception{id=new Identity(OWNER,INSTALL,CHANNEL,"com.inpersonmeetkit.app",LocalTranscriptLab.hash(artifact),digest('b'),1);}
        public Identity identity(){return id;}
        public String approvalReceiptSha(){return digest('a');}
        public boolean current(){return live;}
        public String abi(){return abi;}
        public long freeBytes(){return free;}
        public InputStream artifact(){opens++;return new ByteArrayInputStream(artifact);}
        public InputStream entry(String name){entries++;return new ByteArrayInputStream(new byte[]{4});}
    }
    private static SortedMap<String,String> inventory(Path root)throws Exception{
        SortedMap<String,String> result=new TreeMap<>();
        try(java.util.stream.Stream<Path> stream=Files.walk(root)){
            for(Path p:(Iterable<Path>)stream::iterator){
                String name=root.relativize(p).toString();
                result.put(name,Files.isDirectory(p,LinkOption.NOFOLLOW_LINKS)?"directory":LocalTranscriptLab.hash(Files.readAllBytes(p)));
            }
        }
        return result;
    }
    private static void coldModelLock(Path root)throws Exception{
        Files.createDirectory(root);
        JSONObject pins=new JSONObject();org.json.JSONArray rows=new org.json.JSONArray();
        Map<String,byte[]> files=new LinkedHashMap<>();int marker=1;
        for(String name:new String[]{"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"}){
            byte[] bytes={(byte)marker++};files.put(name,bytes);
            rows.put(new JSONObject().put("name",name).put("sha256",LocalTranscriptLab.hash(bytes)).put("bytes",bytes.length));
        }
        pins.put("files",rows);
        LocalHebrewModelPack.Pack p=LocalHebrewModelPack.Pack.hostFixture(root.toFile(),OWNER,pins);
        LocalHebrewModelPack.Owner owner=OWNER::equals;
        p.importPack("he",true,name->new ByteArrayInputStream(files.get(name)),owner,()->false);
        Path lock=root.resolve("local-model-pack-v1").resolve(OWNER).resolve("pack.lock");
        yes(Files.isRegularFile(lock,LinkOption.NOFOLLOW_LINKS)&&Files.size(lock)==0);
        SortedMap<String,String> before=inventory(root);
        try(LocalHebrewModelPack.Pack.VerifiedLease lease=p.leaseExisting(owner,()->false)){
            yes(Arrays.equals(Files.readAllBytes(lease.exactFile("tokens.txt").toPath()),files.get("tokens.txt")));
        }
        yes(before.equals(inventory(root)));
        // Delete only the explicitly named synthetic lock; cold verification
        // must neither create it nor modify any other fixture bytes.
        Files.delete(lock);SortedMap<String,String> missing=inventory(root);
        deny(()->{try(LocalHebrewModelPack.Pack.VerifiedLease ignored=p.leaseExisting(owner,()->false)){}});
        yes(!Files.exists(lock,LinkOption.NOFOLLOW_LINKS)&&missing.equals(inventory(root)));
        Files.write(lock,new byte[]{7},StandardOpenOption.CREATE_NEW);SortedMap<String,String> corrupt=inventory(root);
        deny(()->{try(LocalHebrewModelPack.Pack.VerifiedLease ignored=p.leaseExisting(owner,()->false)){}});
        yes(corrupt.equals(inventory(root)));
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("hebrew-setup-synthetic-");
        try{
            for(String k:new String[]{"ok","pre-cancel","cancel","verify","swap","claim","lost","no-owner","remote"})runCase(root.resolve(k+".sqlite"),k);
            coldModelLock(root.resolve("model-lock-fixture"));
            BadDistribution missing=new BadDistribution();deny(()->ProductHebrewDistribution.verify(missing,missing.id,()->false));yes(missing.opens==1&&missing.entries==1);
            BadDistribution low=new BadDistribution();low.free--;deny(()->ProductHebrewDistribution.verify(low,low.id,()->false));yes(low.opens==0&&low.entries==0);
            BadDistribution wrongAbi=new BadDistribution();wrongAbi.abi="x86_64";deny(()->ProductHebrewDistribution.verify(wrongAbi,wrongAbi.id,()->false));yes(wrongAbi.opens==0);
            BadDistribution changed=new BadDistribution();changed.artifact=new byte[]{3};deny(()->ProductHebrewDistribution.verify(changed,changed.id,()->false));yes(changed.opens==1&&changed.entries==0);
            BadDistribution canceled=new BadDistribution();deny(()->ProductHebrewDistribution.verify(canceled,canceled.id,()->true));yes(canceled.opens==0);
            BadDistribution swapped=new BadDistribution();Identity old=swapped.id;swapped.id=identity(2);deny(()->ProductHebrewDistribution.verify(swapped,old,()->false));yes(swapped.opens==0);
            System.out.println("ProductHebrewSetup actual host SQLite + synthetic evidence checks="+checks+" PASS");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.delete(p);}catch(IOException e){throw new UncheckedIOException(e);}});}}
    }
}