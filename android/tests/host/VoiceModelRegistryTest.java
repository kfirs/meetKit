package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Controlled host-only synthetic store and engine metadata. No model/audio/native call. */
public final class VoiceModelRegistryTest {
    static int checks;
    static void ok(boolean b){if(!b)throw new AssertionError("check "+checks);checks++;}
    interface Attempt {void run()throws Exception;}
    static void denied(Attempt a)throws Exception{try{a.run();throw new AssertionError("expected denial");}catch(IOException expected){checks++;}}
    static final byte[] DATA="synthetic data (not an executable model)".getBytes(StandardCharsets.UTF_8);
    static final String HASH;
    static{try{HASH=hex(MessageDigest.getInstance("SHA-256").digest(DATA));}catch(Exception e){throw new AssertionError(e);}}
    static VoiceModelRegistry.Runtime runtime(String abi)throws Exception{return new VoiceModelRegistry.Runtime("engine","2.0.4",abi,HASH);}
    static Descriptor model(String version,Kind kind,String lang,Qualification q)throws Exception{
        List<Asset> assets=new ArrayList<>();assets.add(new Asset("model.onnx",Role.MODEL_DATA,DATA.length,HASH));
        if(kind==Kind.ASR)assets.add(new Asset("tokens.txt",Role.TOKEN_TABLE,DATA.length,HASH));
        assets.add(new Asset("license.txt",Role.LICENSE,DATA.length,HASH));assets.add(new Asset("notice.txt",Role.NOTICE,DATA.length,HASH));
        return new Descriptor(kind,"test-model",version,"arch","adapter",kind==Kind.ASR?Mode.CONTINUOUS_STREAMING:Mode.DIARIZATION_WINDOWS,HASH,runtime("arm64-v8a"),Collections.singleton(lang),Input.PCM_MONO_16K_FLOAT32,
            kind==Kind.ASR?Output.TOKEN_STARTS_ONLY_V1:Output.SPEAKER_SPANS_ANONYMOUS_V1,"Apache-2.0",assets,1000,1,4096,100,q);
    }
    static class Host implements Authority,Fence,Journal,AssetStore {
        KeyPair key; final Map<String,VoiceModelReleaseApproval.Approval> releases=new HashMap<>();
        final Map<String,State> slots=new HashMap<>();final Map<String,Descriptor> installed=new HashMap<>();
        final Map<String,Map<String,byte[]>> installedBytes=new HashMap<>(); int committedStages,abortedStages;
        long now=100;boolean revoked, corrupt, missing, conflict, uncertain;int callbackReads,closed;
        Host()throws Exception{rotate();}
        void rotate()throws Exception{KeyPairGenerator g=KeyPairGenerator.getInstance("RSA");g.initialize(2048);key=g.generateKeyPair();}
        Installed stage(Scope s,Descriptor d,String install)throws Exception{
            String id=digest(install);String approval=approval(s,d);installed.put(fields(s.digest,d.digest,id),d);
            return new Installed(d.digest,approval,id);
        }
        String approval(Scope s,Descriptor d)throws Exception{
            String keySha=hex(MessageDigest.getInstance("SHA-256").digest(key.getPublic().getEncoded()));
            VoiceModelReleaseApproval.Approval draft=new VoiceModelReleaseApproval.Approval(s.digest,d.digest,keySha,50,150,new byte[256]);
            Signature sig=Signature.getInstance("SHA256withRSA");sig.initSign(key.getPrivate());sig.update(draft.body());
            VoiceModelReleaseApproval.Approval approved=new VoiceModelReleaseApproval.Approval(s.digest,d.digest,keySha,50,150,sig.sign());
            releases.put(approved.receipt(),approved);return approved.receipt();
        }
        public void current(Scope s)throws Exception{need(!revoked,"revoked");}
        public void verifyRelease(Scope s,Descriptor d,String sha)throws Exception{
            need(sha.equals(VoiceModelReleaseApproval.verify(releases.get(sha),s,d,key.getPublic(),now)),"release_receipt");
        }
        public synchronized <T>T within(Scope s,Work<T> w)throws Exception{return w.run();}
        public State read(Scope s)throws Exception{State st=slots.get(s.digest);return st==null?new State(0,null,null):st;}
        public boolean compareAndSet(Scope s,State expected,State next)throws Exception{
            if(conflict||!read(s).canonical().equals(expected.canonical()))return false;
            slots.put(s.digest,next);if(uncertain)throw new IOException("unknown_commit");return true;
        }
        public Assets open(Scope s,String d,String i)throws Exception{
            String k=fields(s.digest,d,i);Descriptor desc=installed.get(k);Map<String,byte[]> actual=installedBytes.get(k);need(desc!=null,"not_installed");
            return new Assets(){
                public String installSha(){return i;}
                public Set<String> inventory(){return missing?Collections.emptySet():desc.assets.keySet();}
                public InputStream open(String n){return new ByteArrayInputStream(corrupt?new byte[DATA.length]:actual==null?DATA:actual.get(n));}
                public void close(){closed++;}
            };
        }
        Installer installer(Descriptor d,String nonce){
            return (scope,ds)->{
                need(ds.equals(d.digest),"descriptor");String fresh=digest(nonce);String k=fields(scope.digest,ds,fresh);
                need(!installed.containsKey(k),"already_installed");
                return new InstallStage(){
                    final Map<String,ByteArrayOutputStream> stage=new HashMap<>();boolean published;
                    public String installSha(){return fresh;}
                    public OutputStream create(String role)throws Exception{
                        need(d.assets.containsKey(role)&&!stage.containsKey(role),"duplicate_or_unknown");
                        ByteArrayOutputStream b=new ByteArrayOutputStream();stage.put(role,b);return b;
                    }
                    public void publish()throws Exception{
                        need(!published&&stage.keySet().equals(d.assets.keySet())&&!installed.containsKey(k),"invalid_stage");
                        Map<String,byte[]> snap=new HashMap<>();for(Map.Entry<String,ByteArrayOutputStream> e:stage.entrySet())snap.put(e.getKey(),e.getValue().toByteArray());
                        installedBytes.put(k,snap);installed.put(k,d);published=true;committedStages++;
                    }
                    public void close(){if(!published)abortedStages++;}
                };
            };
        }
        ImportSource source(Descriptor d,boolean bad,boolean revoke){
            return new ImportSource(){
                public Set<String> inventory(){return d.assets.keySet();}
                public InputStream open(String role){if(revoke)revoked=true;return new ByteArrayInputStream(bad?new byte[DATA.length]:DATA);}
            };
        }
        VoiceModelRegistry registry(Descriptor... d)throws Exception{return new VoiceModelRegistry(Arrays.asList(d),Collections.singletonMap("adapter",(descriptor,rt)->"arch".equals(descriptor.architecture)),this,this,this,this);}
    }
    static <T>T readSelected(VoiceModelRegistry registry,Scope scope,String descriptor,VoiceModelRegistry.Runtime rt,
                              String source,SelectedWork<T> work)throws Exception{
        return registry.withSelected(scope,registry.selection(scope,descriptor,rt),rt,source,work);
    }
    public static void main(String[] args)throws Exception{
        Scope he=new Scope("owner","install","epoch",Kind.ASR,"he"),en=new Scope("owner","install","epoch",Kind.ASR,"en"),other=new Scope("other","install","epoch",Kind.ASR,"he");
        Scope diar=new Scope("owner","install","epoch",Kind.DIARIZATION,"he");
        denied(()->new Scope("owner","install","epoch",Kind.ASR,"mixed"));
        denied(()->new Asset("hack.so",Role.MODEL_DATA,DATA.length,HASH));
        denied(()->new Asset("../model.onnx",Role.MODEL_DATA,DATA.length,HASH));
        Descriptor v1=model("v1",Kind.ASR,"he",Qualification.QUALIFIED),v2=model("v2",Kind.ASR,"he",Qualification.QUALIFIED),
            eng=model("en1",Kind.ASR,"en",Qualification.CANDIDATE),di=model("di1",Kind.DIARIZATION,"he",Qualification.QUALIFIED);
        Host h=new Host();VoiceModelRegistry r=h.registry(v1,v2,eng,di);
        Installed i1=h.stage(he,v1,"1"),i2=h.stage(he,v2,"2"),ie=h.stage(en,eng,"english"),id=h.stage(diar,di,"diar");
        State empty=h.read(he);
        denied(()->new Scope("owner","install","epoch",Kind.ASR,"und"));
        denied(()->new Scope("owner","install","epoch",Kind.ASR,"mul"));
        denied(()->r.install(he,v1.digest,i1.approvalSha,runtime("arm64-v8a"),h.source(v1,true,false),h.installer(v1,"bad")));
        ok(h.abortedStages==1&&h.committedStages==0);
        denied(()->r.install(he,v1.digest,i1.approvalSha,runtime("arm64-v8a"),h.source(v1,false,true),h.installer(v1,"revoked")));
        h.revoked=false;ok(h.abortedStages==2&&h.committedStages==0);
        Installed staged=r.install(he,v1.digest,i1.approvalSha,runtime("arm64-v8a"),h.source(v1,false,false),h.installer(v1,"fresh"));
        ok(staged.installSha.equals(digest("fresh"))&&h.committedStages==1&&h.read(he).generation==0);
        denied(()->r.install(he,v1.digest,i1.approvalSha,runtime("arm64-v8a"),h.source(v1,false,false),h.installer(v1,"fresh")));
        denied(()->r.install(en,eng.digest,ie.approvalSha,runtime("arm64-v8a"),h.source(eng,false,false),h.installer(eng,"candidate")));
        VoiceModelReleaseApproval.Approval valid=h.releases.get(i1.approvalSha);
        VoiceModelReleaseApproval.Approval forged=new VoiceModelReleaseApproval.Approval(valid.scopeSha,valid.descriptorSha,valid.keySha,50,150,new byte[256]);
        denied(()->VoiceModelReleaseApproval.verify(forged,he,v1,h.key.getPublic(),100));
        denied(()->VoiceModelReleaseApproval.verify(valid,he,v2,h.key.getPublic(),100));
        denied(()->VoiceModelReleaseApproval.verify(valid,other,v1,h.key.getPublic(),100));

        denied(()->r.activate(he,empty,i1,runtime("x86_64"),Decision.INITIAL_INSTALL));
        denied(()->r.activate(en,h.read(en),ie,runtime("arm64-v8a"),Decision.INITIAL_INSTALL));
        denied(()->r.activate(other,h.read(other),i1,runtime("arm64-v8a"),Decision.INITIAL_INSTALL));
        denied(()->r.activate(diar,h.read(diar),i1,runtime("arm64-v8a"),Decision.INITIAL_INSTALL));
        h.missing=true;denied(()->r.activate(he,empty,i1,runtime("arm64-v8a"),Decision.INITIAL_INSTALL));h.missing=false;
        h.corrupt=true;denied(()->r.activate(he,empty,i1,runtime("arm64-v8a"),Decision.INITIAL_INSTALL));h.corrupt=false;
        denied(()->r.activate(he,empty,new Installed(v1.digest,HASH,i1.installSha),runtime("arm64-v8a"),Decision.INITIAL_INSTALL));
        denied(()->r.activate(he,empty,new Installed(v1.digest,i1.approvalSha,HASH),runtime("arm64-v8a"),Decision.INITIAL_INSTALL));
        State one=r.activate(he,empty,staged,runtime("arm64-v8a"),Decision.INITIAL_INSTALL);
        ok(one.generation==1&&one.previous==null&&one.active==staged);
        Selection queued=r.selection(he,v1.digest,runtime("arm64-v8a"));
        Provenance p=r.withSelected(he,queued,runtime("arm64-v8a"),HASH,(d,a,prov)->prov);
        ok(p.descriptorSha.equals(v1.digest)&&p.generation==1&&p.sourceSha.equals(HASH));
        denied(()->readSelected(r,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError("fallback");}));
        denied(()->readSelected(r,en,v1.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError("wrong language");}));
        denied(()->r.activate(he,empty,i2,runtime("arm64-v8a"),Decision.INITIAL_INSTALL));
        h.conflict=true;denied(()->r.activate(he,one,i2,runtime("arm64-v8a"),Decision.UPGRADE));h.conflict=false;
        ok(h.read(he).canonical().equals(one.canonical()));
        State two=r.activate(he,one,i2,runtime("arm64-v8a"),Decision.UPGRADE);ok(two.generation==2&&two.previous==staged);
        VoiceModelRegistry cold=h.registry(v1,v2,eng,di);
        Provenance p2=readSelected(cold,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->prov);
        ok(!p.digest.equals(p2.digest)&&p2.generation==2);
        denied(()->cold.activate(he,two,i1,runtime("arm64-v8a"),Decision.ROLLBACK));
        State three=cold.activate(he,two,null,runtime("arm64-v8a"),Decision.ROLLBACK);ok(three.active==staged&&three.previous==i2&&three.generation==3);
        denied(()->cold.withSelected(he,queued,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError("stale ABA callback");}));
        denied(()->cold.withSelected(other,queued,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError("foreign scope callback");}));
        Selection afterRollback=cold.selection(he,v1.digest,runtime("arm64-v8a"));
        Provenance p3=cold.withSelected(he,afterRollback,runtime("arm64-v8a"),HASH,(d,a,prov)->prov);
        ok(!p.digest.equals(p3.digest));
        h.uncertain=true;denied(()->cold.activate(he,three,i2,runtime("arm64-v8a"),Decision.UPGRADE));h.uncertain=false;
        ok(h.read(he).generation==4);
        denied(()->cold.activate(he,three,i2,runtime("arm64-v8a"),Decision.UPGRADE));
        h.revoked=true;denied(()->readSelected(cold,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError();}));h.revoked=false;
        int closed=h.closed;
        denied(()->readSelected(cold,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->{h.revoked=true;return prov;}));h.revoked=false;ok(h.closed==closed+1);
        denied(()->readSelected(cold,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->{h.corrupt=true;return prov;}));h.corrupt=false;
        h.now=150;denied(()->readSelected(cold,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError();}));h.now=100;
        State dState=r.activate(diar,h.read(diar),id,runtime("arm64-v8a"),Decision.INITIAL_INSTALL);ok(dState.active==id&&h.read(he).generation==4);
        // Rotate an ephemeral release issuer, with a full previous-model rollback target.
        State beforeRotation=h.read(he);Selection beforeRotate=cold.selection(he,v2.digest,runtime("arm64-v8a"));
        h.rotate();
        denied(()->cold.withSelected(he,beforeRotate,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError("retired issuer");}));
        String freshApproval=h.approval(he,v2);
        Installed reauthorized=new Installed(v2.digest,freshApproval,beforeRotation.active.installSha);
        denied(()->cold.activate(he,beforeRotation,reauthorized,runtime("arm64-v8a"),Decision.UPGRADE));
        denied(()->cold.activate(he,beforeRotation,beforeRotation.active,runtime("arm64-v8a"),Decision.REAUTHORIZE));
        Installed differentInstall=new Installed(v2.digest,freshApproval,HASH);
        denied(()->cold.activate(he,beforeRotation,differentInstall,runtime("arm64-v8a"),Decision.REAUTHORIZE));
        Installed differentDescriptor=new Installed(v1.digest,h.approval(he,v1),beforeRotation.active.installSha);
        denied(()->cold.activate(he,beforeRotation,differentDescriptor,runtime("arm64-v8a"),Decision.REAUTHORIZE));
        h.corrupt=true;denied(()->cold.activate(he,beforeRotation,reauthorized,runtime("arm64-v8a"),Decision.REAUTHORIZE));h.corrupt=false;
        h.conflict=true;denied(()->cold.activate(he,beforeRotation,reauthorized,runtime("arm64-v8a"),Decision.REAUTHORIZE));h.conflict=false;
        State rotated=cold.activate(he,beforeRotation,reauthorized,runtime("arm64-v8a"),Decision.REAUTHORIZE);
        ok(rotated.generation==beforeRotation.generation+1&&rotated.previous==beforeRotation.previous&&rotated.active==reauthorized);
        denied(()->cold.activate(he,beforeRotation,reauthorized,runtime("arm64-v8a"),Decision.REAUTHORIZE));
        denied(()->cold.withSelected(he,beforeRotate,runtime("arm64-v8a"),HASH,(d,a,prov)->{throw new AssertionError("old approval token");}));
        Provenance rotatedProof=readSelected(cold,he,v2.digest,runtime("arm64-v8a"),HASH,(d,a,prov)->prov);
        ok(rotatedProof.approvalSha.equals(freshApproval)&&rotatedProof.generation==rotated.generation);
        denied(()->cold.activate(he,rotated,null,runtime("arm64-v8a"),Decision.ROLLBACK)); // retired prior receipt not revived
        // One-model/no previous target rotation still possible and leaves previous empty.
        Host single=new Host();VoiceModelRegistry singleRegistry=single.registry(v1);
        Installed original=single.stage(he,v1,"only");
        State first=singleRegistry.activate(he,single.read(he),original,runtime("arm64-v8a"),Decision.INITIAL_INSTALL);
        single.rotate();Installed renewed=new Installed(v1.digest,single.approval(he,v1),original.installSha);
        State second=singleRegistry.activate(he,first,renewed,runtime("arm64-v8a"),Decision.REAUTHORIZE);
        ok(second.generation==2&&second.previous==null&&second.active==renewed);
        denied(()->singleRegistry.activate(he,second,null,runtime("arm64-v8a"),Decision.ROLLBACK));
        ok(VoiceModelCatalog.forExplicitLanguage(Kind.ASR,"he").size()==1);
        ok(VoiceModelCatalog.forExplicitLanguage(Kind.ASR,"en").get(0).qualification==Qualification.CANDIDATE);
        ok(VoiceModelCatalog.forExplicitLanguage(Kind.ASR,"mixed").isEmpty());
        ok(VoiceModelCatalog.forExplicitLanguage(Kind.DIARIZATION,"he").isEmpty());
        ok(VoiceModelCatalog.forExplicitLanguage(Kind.ASR,"fr").isEmpty());
        System.out.println("VOICE_MODEL_REGISTRY_PASS:"+checks);
    }
}
