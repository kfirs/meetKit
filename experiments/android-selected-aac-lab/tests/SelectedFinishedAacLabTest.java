package com.inpersonmeetkit.app;
import java.io.*;import java.nio.file.*;import java.util.*;import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.SelectedFinishedAacLab.*;
public class SelectedFinishedAacLabTest {
    static final String OWNER="f1000000-0000-4000-8000-000000000001",MEETING="f1000000-0000-4000-8000-000000000002",AUDIO1="f1000000-0000-4000-8000-000000000003",AUDIO2="f1000000-0000-4000-8000-000000000004";
    static int checks=0;interface Case{void run()throws Exception;}
    static void test(boolean ok){if(!ok)throw new AssertionError();checks++;}
    static void rejects(Case c)throws Exception{try{c.run();throw new AssertionError("unexpected success");}catch(IOException expected){checks++;}}
    static Selection select(Item... items)throws Exception{Set<String> h=new HashSet<>();for(Item i:items)h.add(i.sha);return bindSynthetic(OWNER,MEETING,digest(new byte[]{9}),Arrays.asList(items),h,true,true,true,true,true,"he");}
    static class FakePack implements PinnedPack {int leases,opens,closes,leaseCloses;boolean closeFails=false;String value="synthetic only";public Session lease(Selection s,Gate g){leases++;return new Session(){public Engine open(Selection s,Gate g){opens++;return new Engine(){public void accept(float[] mono){}public String finish(){return value;}public void close()throws IOException{closes++;if(closeFails)throw new IOException("mock native close failure");}};}public void close(){leaseCloses++;}};}}
    public static void main(String[] args)throws Exception{
        Path d=Files.createTempDirectory("synthetic-aac-only");File dir=d.toFile().getCanonicalFile();byte[] bytes={1,2,3,4};String sha=digest(bytes);Files.write(d.resolve(AUDIO1+".m4a"),bytes);Files.write(d.resolve(AUDIO2+".m4a"),bytes);
        Item one=new Item(AUDIO1,AUDIO1+".m4a",sha,bytes.length),two=new Item(AUDIO2,AUDIO2+".m4a",sha,bytes.length);Selection s=select(one,two);AtomicBoolean allowed=new AtomicBoolean(true);Gate gate=x->x==s&&allowed.get();int[] commits={0};Publisher publisher=(x,g,p)->{check(x,g);commits[0]++;return p;};Decoder decoder=(in,n,x,g,sink)->{sink.accept(0,new float[]{0f,.2f});return 2;};
        FakePack pack=new FakePack();Result r=run(s,dir,gate,pack,decoder,publisher);test(r.frames==4&&r.segments.size()==2&&r.segments.get(1).mediaId.equals(AUDIO2)&&!r.productRuntimeAvailable);test(pack.opens==2&&pack.closes==2&&pack.leaseCloses==1&&commits[0]==1);
        // Empty actual-native text domain is accepted as no speech transcribed; this is only a fake engine validation.
        pack.value="";test(run(s,dir,gate,pack,decoder,publisher).segments.get(0).text.isEmpty());
        rejects(()->new Item(AUDIO1,"../other.m4a",sha,4));rejects(()->select(one,one));rejects(()->bindSynthetic(OWNER,MEETING,digest(bytes),Arrays.asList(one),Collections.singleton(sha),false,true,true,true,true,"he"));rejects(()->bindSynthetic(OWNER,MEETING,digest(bytes),Arrays.asList(one),Collections.singleton(sha),true,true,true,true,false,"he"));rejects(()->bindSynthetic(OWNER,MEETING,digest(bytes),Arrays.asList(one),Collections.emptySet(),true,true,true,true,true,"he"));
        int before=commits[0],leases=pack.leases;Files.write(d.resolve(AUDIO2+".m4a"),new byte[]{1,2,3,9});rejects(()->run(s,dir,gate,pack,decoder,publisher));test(pack.leases==leases&&commits[0]==before);Files.write(d.resolve(AUDIO2+".m4a"),bytes);
        rejects(()->run(s,dir,gate,pack,(in,n,x,g,p)->{throw new IOException("mock malformed AAC");},publisher));test(commits[0]==before);
        rejects(()->run(s,dir,gate,pack,(in,n,x,g,p)->{p.accept(1,new float[]{0});return 1;},publisher));
        rejects(()->run(s,dir,gate,pack,(in,n,x,g,p)->{p.accept(0,new float[]{Float.NaN});return 1;},publisher));
        rejects(()->run(s,dir,gate,pack,(in,n,x,g,p)->{p.accept(0,new float[]{0});return 0;},publisher));
        rejects(()->run(s,dir,gate,pack,(in,n,x,g,p)->{allowed.set(false);p.accept(0,new float[]{0});return 1;},publisher));allowed.set(true);test(commits[0]==before);
        pack.closeFails=true;rejects(()->run(s,dir,gate,pack,decoder,publisher));pack.closeFails=false;test(commits[0]==before);
        rejects(()->run(s,dir,gate,pack,(in,n,x,g,p)->{Files.write(d.resolve(AUDIO1+".m4a"),new byte[]{8,2,3,4});p.accept(0,new float[]{0});return 1;},publisher));Files.write(d.resolve(AUDIO1+".m4a"),bytes);test(commits[0]==before);
        rejects(()->run(s,dir,gate,pack,decoder,(x,g,p)->new Result(p.key,p.segments,p.frames)));test(commits[0]==before);
        Files.delete(d.resolve(AUDIO1+".m4a"));Files.delete(d.resolve(AUDIO2+".m4a"));Files.delete(d);System.out.println("SYNTHETIC_HOST_ONLY checks="+checks);
    }
}
