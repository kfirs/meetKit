package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

public final class ParakeetModelCandidateTest {
    private static int checks;
    private static void yes(boolean v){if(!v)throw new AssertionError("check "+checks);checks++;}
    static void mainChecks(String folder)throws Exception{
        Descriptor d=ParakeetModelCandidate.descriptor();Path model=Paths.get(folder);
        yes(d.qualification==Qualification.CANDIDATE&&d.kind==Kind.ASR&&d.mode==Mode.BOUNDED_OFFLINE);
        yes(d.languages.equals(Collections.singleton("en"))&&d.input==Input.PCM_MONO_16K_FLOAT32&&d.output==Output.TOKEN_STARTS_ONLY_V1);
        yes(d.frames==480000&&d.segments==1&&d.maxItems==4096&&d.workingBytes==128L*1024*1024);
        yes(d.packBytes==136490421L&&d.packBytes==ParakeetModelCandidate.MODEL_BYTES&&d.assets.size()==4);
        yes(d.revision.endsWith(ParakeetModelCandidate.ARCHIVE_SHA)&&d.runtime.version.equals("2.0.4")&&d.runtime.abi.equals("arm64-v8a"));
        yes("CC-BY-4.0".equals(d.license)&&!d.assets.containsKey("LICENSE.txt")&&!d.assets.containsKey("NOTICES.txt"));
        yes(d.digest.equals(ParakeetModelCandidate.descriptor().digest));
        for(Descriptor current:VoiceModelCatalog.candidates()){yes(!current.model.equals(d.model)&&!current.digest.equals(d.digest));yes(current.runtime.digest.equals(d.runtime.digest));}
        for(Asset a:d.assets.values()){
            Path path=model.resolve(a.name);yes(Files.isRegularFile(path,LinkOption.NOFOLLOW_LINKS)&&Files.size(path)==a.bytes);
            MessageDigest hash=MessageDigest.getInstance("SHA-256");byte[] buf=new byte[65536];
            try(InputStream in=Files.newInputStream(path)){for(int n;(n=in.read(buf))!=-1;)hash.update(buf,0,n);}
            yes(a.sha.equals(hex(hash.digest())));
        }
        AtomicInteger accessed=new AtomicInteger();
        Authority authority=new Authority(){public void current(Scope s){}public void verifyRelease(Scope s,Descriptor p,String a){accessed.incrementAndGet();}};
        Fence fence=new Fence(){public <T>T within(Scope s,Work<T> action)throws Exception{return action.run();}};
        Journal journal=new Journal(){public State read(Scope s)throws Exception{throw new IOException("must not read");}public boolean compareAndSet(Scope s,State a,State b){throw new AssertionError("must not mutate");}};
        VoiceModelRegistry registry=new VoiceModelRegistry(Collections.singleton(d),Collections.singletonMap(d.adapter,(p,r)->true),authority,fence,journal,(s,p,i)->{throw new AssertionError("must not open");});
        ImportSource source=new ImportSource(){public Set<String> inventory(){accessed.incrementAndGet();return d.assets.keySet();}public InputStream open(String role){throw new AssertionError("must not read");}};
        try{registry.install(new Scope("fixture-owner","fixture-install","1",Kind.ASR,"en"),d.digest,d.digest,d.runtime,source,(s,p)->{throw new AssertionError("must not install");});throw new AssertionError("candidate admitted");}
        catch(IOException held){yes("unqualified_model".equals(held.getMessage())&&accessed.get()==0);}
    }
    public static void main(String[] args)throws Exception{mainChecks(args[0]);System.out.println("ParakeetModelCandidateTest PASS "+checks+" actual model role pins, runtime identity and no candidate install");}
}
