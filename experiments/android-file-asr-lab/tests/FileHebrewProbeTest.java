package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.util.concurrent.atomic.*;
import static com.inpersonmeetkit.app.FileHebrewProbe.*;
final class FileHebrewProbeTest {
    static int n;static void yes(boolean v){n++;if(!v)throw new AssertionError("check "+n);}
    interface Call {void run()throws Exception;}
    static void hold(Call c,String code)throws Exception{try{c.run();throw new AssertionError("expected hold");}catch(IOException e){yes(code.equals(e.getMessage()));}}
    static final class MockPack implements Pack {
        boolean pinned,busy,closed;int opened;MockPack(boolean pinned){this.pinned=pinned;}
        public boolean isPinned(){return pinned;}
        public Lease acquire(Gate gate)throws Exception{check(gate);need(!busy,"lease_busy");busy=true;opened++;return new Lease(){public File exactFile(String name)throws Exception{yes(busy);return new File("synthetic-"+name);}public void close(){busy=false;closed=true;}};}
    }
    static final class MockEngine implements Engine {
        final MockPack p;int frames,calls;boolean closed;AtomicBoolean gate;boolean cancel;
        MockEngine(MockPack p){this.p=p;}
        public void accept(float[] pcm){yes(p.busy);yes(pcm.length>0&&pcm.length<=CHUNK);frames+=pcm.length;calls++;if(cancel)gate.set(false);}
        public String finish(){yes(p.busy&&frames==FRAMES);return "HOST MOCK TEXT, NOT A TRANSCRIPT";}
        public void close(){yes(p.busy);closed=true;}
    }
    public static void main(String[] args)throws Exception {
        byte[] fixture=Files.readAllBytes(Paths.get(args[0]));yes(fixture.length==FIXTURE_BYTES);MockPack p=new MockPack(false);MockEngine engine=new MockEngine(p);
        Result r=runHostFixture(p,"he",true,new ByteArrayInputStream(fixture),()->true,(lease,gate)->{yes(p.busy);lease.exactFile("encoder.int8.onnx");return engine;});yes(engine.closed&&p.closed&&!p.busy&&engine.frames==FRAMES);yes(r.transcript==null&&!r.productRuntimeAvailable&&r.scope.equals("HOST_MOCK_ONLY"));
        MockPack denied=new MockPack(false);hold(()->runHostFixture(denied,"en",true,new ByteArrayInputStream(fixture),()->true,(l,g)->{throw new AssertionError();}),"explicit_hebrew_fixture_required");yes(denied.opened==0);
        hold(()->runHostFixture(denied,"he",false,new ByteArrayInputStream(fixture),()->true,(l,g)->{throw new AssertionError();}),"explicit_hebrew_fixture_required");
        hold(()->runPinned(denied,"he",true,new ByteArrayInputStream(fixture),()->true,(l,g)->{throw new AssertionError();}),"lab_pack_scope_mismatch");
        MockPack pinned=new MockPack(true);hold(()->runHostFixture(pinned,"he",true,new ByteArrayInputStream(fixture),()->true,(l,g)->{throw new AssertionError();}),"lab_pack_scope_mismatch");yes(pinned.opened==0);
        byte[] invalid=fixture.clone();invalid[100]^=1;hold(()->runHostFixture(denied,"he",true,new ByteArrayInputStream(invalid),()->true,(l,g)->{throw new AssertionError();}),"synthetic_fixture_hash");
        hold(()->runHostFixture(denied,"he",true,new ByteArrayInputStream(java.util.Arrays.copyOf(fixture,fixture.length-1)),()->true,(l,g)->{throw new AssertionError();}),"synthetic_fixture_size");yes(denied.opened==0);
        MockPack fatal=new MockPack(false);AssertionError original=new AssertionError("fatal");try{runHostFixture(fatal,"he",true,new ByteArrayInputStream(fixture),()->true,(l,g)->{throw original;});throw new AssertionError("missing fatal");}catch(AssertionError e){yes(e==original);}yes(fatal.closed&&!fatal.busy);
        MockPack linkage=new MockPack(false);hold(()->runHostFixture(linkage,"he",true,new ByteArrayInputStream(fixture),()->true,(l,g)->{throw new UnsatisfiedLinkError();}),"pinned_file_runtime_unavailable");yes(linkage.closed&&!linkage.busy);
        MockPack canc=new MockPack(false);MockEngine canceled=new MockEngine(canc);AtomicBoolean allowed=new AtomicBoolean(true);canceled.gate=allowed;canceled.cancel=true;hold(()->runHostFixture(canc,"he",true,new ByteArrayInputStream(fixture),allowed::get,(l,g)->canceled),"lab_owner_visibility_or_cancel");yes(canceled.closed&&canc.closed&&!canc.busy&&canceled.calls==1);
        System.out.println("FileHebrewProbeTest: "+n+" synthetic host mock checks; no native result/lease authorization inferred.");
    }
}
