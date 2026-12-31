package com.inpersonmeetkit.app;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;
public final class VoiceModelQualityEvidenceTest {
 static int checks;
 static void yes(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
 interface Work{void run()throws Exception;}
 static void held(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected");}catch(IOException expected){checks++;}}
 static String hash(char c){char[] a=new char[64];Arrays.fill(a,c);return new String(a);}
 static Descriptor descriptor(String revision,String abi,Mode mode,Kind kind)throws Exception{
  return new Descriptor(kind,"synthetic",revision,"test","test",mode,hash('c'),
   new VoiceModelRegistry.Runtime("test","1",abi,hash('d')),Collections.singleton("en"),
   Input.PCM_MONO_16K_FLOAT32,kind==Kind.ASR?Output.TOKEN_STARTS_ONLY_V1:Output.SPEAKER_SPANS_ANONYMOUS_V1,
   "MIT",Arrays.asList(new Asset("model.onnx",Role.MODEL_DATA,1,hash('a')),new Asset("tokens.txt",Role.TOKEN_TABLE,1,hash('b'))),
   16000L*900,16,128*1024*1024,100,Qualification.CANDIDATE);
 }
 static Map<String,String> binding(Descriptor d){
  Map<String,String> m=new HashMap<>();
  for(String key:Arrays.asList("model_sha","runtime_sha","execution_sha","pack_sha","source_tree_sha256","package_sha",
   "protocol_sha","smoke_manifest_sha","human_suite_manifest_sha","reference_manifest_sha","development_disjoint_receipt_sha","scorer_sha","normalization_sha","device_protocol_sha"))m.put(key,hash('a'));
  m.put("model_sha",d.digest);m.put("runtime_sha",d.runtime.digest);return m;
 }
 public static void main(String[] args)throws Exception{
  Descriptor d=descriptor("1","arm64-v8a",Mode.CONTINUOUS_STREAMING,Kind.ASR);
  Map<String,String> m=binding(d);
  VoiceModelQualityEvidence.ExpectedBinding a=VoiceModelQualityEvidence.expected(d,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,m);
  byte[] original=a.canonicalBytes();yes(original.length>900&&a.digest.length()==64);
  m.put("execution_sha",hash('b'));
  VoiceModelQualityEvidence.ExpectedBinding changed=VoiceModelQualityEvidence.expected(d,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,m);
  yes(!changed.digest.equals(a.digest));yes(Arrays.equals(original,a.canonicalBytes()));
  held(()->VoiceModelQualityEvidence.expected(d,"he",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,m));
  held(()->VoiceModelQualityEvidence.expected(d,"en",VoiceModelQualityEvidence.OutputMode.ADAPTIVE_REVIEW,m));
  Descriptor newer=descriptor("2","arm64-v8a",Mode.CONTINUOUS_STREAMING,Kind.ASR);
  held(()->VoiceModelQualityEvidence.expected(newer,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,m));
  Descriptor host=descriptor("1","x86_64",Mode.CONTINUOUS_STREAMING,Kind.ASR);
  held(()->VoiceModelQualityEvidence.expected(host,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,binding(host)));
  Descriptor diar=descriptor("1","arm64-v8a",Mode.DIARIZATION_WINDOWS,Kind.DIARIZATION);
  held(()->VoiceModelQualityEvidence.expected(diar,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,binding(diar)));
  Descriptor bounded=descriptor("1","arm64-v8a",Mode.BOUNDED_OFFLINE,Kind.ASR);
  VoiceModelQualityEvidence.ExpectedBinding adaptive=VoiceModelQualityEvidence.expected(bounded,"en",VoiceModelQualityEvidence.OutputMode.ADAPTIVE_REVIEW,binding(bounded));
  yes(!adaptive.digest.equals(a.digest));
  held(()->VoiceModelQualityEvidence.expected(bounded,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,binding(bounded)));
  Map<String,String> bad=binding(d);bad.remove("pack_sha");held(()->VoiceModelQualityEvidence.expected(d,"en",VoiceModelQualityEvidence.OutputMode.CONTINUOUS,bad));
  byte[] copy=a.canonicalBytes();copy[0]=0;yes(Arrays.equals(a.canonicalBytes(),original));
  System.out.println(new String(original,StandardCharsets.US_ASCII));
  System.out.println("QUALITY_BINDING_HOST checks="+checks);
 }
}
