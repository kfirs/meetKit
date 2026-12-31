package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;

/** Actual pinned model bytes are external local fixture arguments; no download,
 * Android, actual meeting or JNI. */
public final class EnglishModelCandidateTest {
    private static int checks;
    interface Run {void run()throws Exception;}
    private static void yes(boolean x){if(!x)throw new AssertionError("check "+checks);checks++;}
    private static void deny(Run r)throws Exception{try{r.run();throw new AssertionError("expected hold");}catch(IOException expected){checks++;}}
    private static EnglishModelCandidate.Source files(Path root,Set<String> inventory,String bad,String mode){
        return new EnglishModelCandidate.Source(){
            public Set<String> inventory(){return new HashSet<>(inventory);}
            public InputStream open(String role)throws Exception{
                if(role.equals(bad)){
                    if("missing".equals(mode))return null;
                    if("short".equals(mode))return new ByteArrayInputStream(new byte[1]);
                    if("swap".equals(mode))return Files.newInputStream(root.resolve("tokens.txt"));
                    if("wrong".equals(mode)){byte[] b=Files.readAllBytes(root.resolve(role));b[0]^=1;return new ByteArrayInputStream(b);}
                    if("extra".equals(mode)){byte[] b=Files.readAllBytes(root.resolve(role));return new SequenceInputStream(new ByteArrayInputStream(b),new ByteArrayInputStream(new byte[1]));}
                }
                return Files.newInputStream(root.resolve(role));
            }
        };
    }
    public static void main(String[] args)throws Exception{
        Path root=Paths.get(args[0]);Set<String> names=EnglishModelCandidate.roles();
        yes(names.size()==4&&EnglishModelCandidate.MODEL_BYTES==72654782L);
        yes("zipformer2".equals(EnglishModelCandidate.MODEL_TYPE)&&"2.0.4".equals(EnglishModelCandidate.RUNTIME_VERSION));
        yes(!EnglishModelCandidate.productAvailable());
        yes(EnglishModelCandidate.isExplicitEnglish("en")&&!EnglishModelCandidate.isExplicitEnglish("he")&&!EnglishModelCandidate.isExplicitEnglish("mixed")&&!EnglishModelCandidate.isExplicitEnglish("EN")&&!EnglishModelCandidate.isExplicitEnglish(null));
        EnglishModelCandidate.Source exact=files(root,names,"","");
        AtomicInteger gate=new AtomicInteger();
        String fp=EnglishModelCandidate.verify("en",exact,()->gate.incrementAndGet());
        yes(fp.equals(EnglishModelCandidate.fingerprint())&&fp.matches("[a-f0-9]{64}")&&gate.get()>1000);
        deny(()->EnglishModelCandidate.verify("he",exact,()->{}));
        deny(()->EnglishModelCandidate.verify("mixed",exact,()->{}));
        deny(()->EnglishModelCandidate.verify(null,exact,()->{}));
        deny(()->EnglishModelCandidate.verify("en",null,()->{}));
        deny(()->EnglishModelCandidate.verify("en",exact,null));
        Set<String> extra=new HashSet<>(names);extra.add("unverified.onnx");
        deny(()->EnglishModelCandidate.verify("en",files(root,extra,"",""),()->{}));
        Set<String> missing=new HashSet<>(names);missing.remove("tokens.txt");
        deny(()->EnglishModelCandidate.verify("en",files(root,missing,"",""),()->{}));
        deny(()->EnglishModelCandidate.verify("en",files(root,names,"encoder.int8.onnx","missing"),()->{}));
        deny(()->EnglishModelCandidate.verify("en",files(root,names,"encoder.int8.onnx","short"),()->{}));
        deny(()->EnglishModelCandidate.verify("en",files(root,names,"encoder.int8.onnx","swap"),()->{}));
        deny(()->EnglishModelCandidate.verify("en",files(root,names,"tokens.txt","wrong"),()->{}));
        deny(()->EnglishModelCandidate.verify("en",files(root,names,"tokens.txt","extra"),()->{}));
        AtomicInteger cancel=new AtomicInteger();deny(()->EnglishModelCandidate.verify("en",exact,()->{if(cancel.incrementAndGet()==8)throw new IOException("stale");}));yes(cancel.get()==8);
        AtomicInteger inv=new AtomicInteger();EnglishModelCandidate.Source changed=new EnglishModelCandidate.Source(){
            public Set<String> inventory(){return inv.incrementAndGet()==1?names:missing;}
            public InputStream open(String role)throws Exception{return exact.open(role);}
        };
        deny(()->EnglishModelCandidate.verify("en",changed,()->{}));
        org.json.JSONObject describe=OfflineProcessingOptions.describe("en");
        org.json.JSONObject he=describe.getJSONArray("choices").getJSONObject(0);
        org.json.JSONObject en=describe.getJSONArray("choices").getJSONObject(1);
        org.json.JSONObject mixed=describe.getJSONArray("choices").getJSONObject(2);
        yes("en".equals(describe.getString("selected_language"))&&!describe.getBoolean("automatic_download")&&!describe.getBoolean("real_meeting_processing_available"));
        yes("he".equals(he.getString("language"))&&LocalTranscriptLab.MODEL_REVISION.equals(he.getString("model_revision"))&&!he.getBoolean("start_available"));
        yes("unqualified_model".equals(en.getString("state"))&&!en.getBoolean("start_available")&&!en.getBoolean("runtime_available"));
        yes(EnglishModelCandidate.REVISION.equals(en.getString("candidate_model_revision"))&&en.getLong("candidate_model_bytes")==EnglishModelCandidate.MODEL_BYTES);
        yes("mixed".equals(mixed.getString("language"))&&!mixed.getBoolean("start_available")&&!mixed.has("candidate_model_revision"));
        deny(()->OfflineProcessingOptions.verifyHebrewAssets("en",true,name->{throw new AssertionError("wrong language read");},()->false));
        System.out.println("EnglishModelCandidateTest PASS "+checks+" exact bytes, stale/invalid input held, fingerprint "+fp);
    }
}
