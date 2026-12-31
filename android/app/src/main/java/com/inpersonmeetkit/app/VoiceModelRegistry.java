package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Inert typed registry; no download, code loading, filesystem mutation or production registration. */
final class VoiceModelRegistry {
    enum Kind { ASR, DIARIZATION }
    enum Output { TOKEN_STARTS_ONLY_V1, SPEAKER_SPANS_ANONYMOUS_V1 }
    enum Qualification { CANDIDATE, QUALIFIED }
    enum Decision { INITIAL_INSTALL, UPGRADE, ROLLBACK, REAUTHORIZE }
    enum Input { PCM_MONO_16K_FLOAT32 }
    enum Mode { CONTINUOUS_STREAMING, BOUNDED_OFFLINE, DIARIZATION_WINDOWS }
    enum Role { MODEL_DATA, TOKEN_TABLE, LICENSE, NOTICE }
    static final long MAX_PACK = 512L*1024*1024;
    static void need(boolean ok,String code)throws IOException{if(!ok)throw new IOException(code);}
    static String id(String s)throws IOException{need(s!=null&&s.matches("[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")&&!s.equals(".")&&!s.equals(".."),"invalid_id");return s;}
    static boolean language(String l){return l!=null&&l.matches("[a-z]{2,3}")&&!Arrays.asList("und","mul","zxx","mis").contains(l);}
    static String sha(String s)throws IOException{need(s!=null&&s.matches("[a-f0-9]{64}"),"invalid_sha");return s;}
    static String hex(byte[] a){StringBuilder b=new StringBuilder();for(byte x:a){int v=x&255;b.append("0123456789abcdef".charAt(v>>>4)).append("0123456789abcdef".charAt(v&15));}return b.toString();}
    static String digest(String s)throws Exception{return hex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8)));}
    // All canonical fields are restricted ASCII, length-delimited; no generic JSON canonicalizer.
    static String fields(Object... args){StringBuilder b=new StringBuilder();for(Object v:args){String s=String.valueOf(v);b.append(s.length()).append(':').append(s);}return b.toString();}
    static final class Asset {
        final String name,sha; final long bytes; final Role role;
        Asset(String n,Role r,long b,String h)throws Exception{
            name=id(n);need(r!=null&&b>0&&b<=MAX_PACK,"asset_limit");
            need(r==Role.MODEL_DATA?(n.endsWith(".onnx")||n.endsWith(".tflite")||n.endsWith(".bin")):
                (r==Role.TOKEN_TABLE?(n.endsWith(".txt")||n.endsWith(".json")):(n.endsWith(".txt")||n.endsWith(".md"))),"asset_type");
            role=r;bytes=b;sha=sha(h);
        }
        String canonical(){return fields(name,role,bytes,sha);}
    }
    /** Shared runtime identity separate from model identity; binaries are application-owned. */
    static final class Runtime {
        final String engine,version,abi,artifactSha,digest;
        Runtime(String e,String v,String a,String h)throws Exception{
            engine=id(e);version=id(v);abi=id(a);artifactSha=sha(h);
            digest=VoiceModelRegistry.digest(fields("voice-runtime-v1",engine,version,abi,artifactSha));
        }
    }
    static final class Descriptor {
        final Kind kind; final String model,revision,architecture,adapter,configSha,license,digest; final Mode mode;
        final SortedSet<String> languages; final SortedMap<String,Asset> assets;
        final Runtime runtime; final Input input; final Output output;
        final Qualification qualification; final long frames,workingBytes,packBytes; final int segments,maxItems;
        Descriptor(Kind k,String m,String v,String arch,String ad,Mode executionMode,String configuration,Runtime rt,Set<String> langs,
                   Input in,Output out,String lic,Collection<Asset> members,long f,int seg,long mem,int items,
                   Qualification q)throws Exception{
            need(k!=null&&rt!=null&&in!=null&&out!=null&&q!=null&&executionMode!=null,"descriptor_missing");
            need((k==Kind.ASR&&out==Output.TOKEN_STARTS_ONLY_V1)||(k==Kind.DIARIZATION&&out==Output.SPEAKER_SPANS_ANONYMOUS_V1),"output_kind");
            need((k==Kind.DIARIZATION)==(executionMode==Mode.DIARIZATION_WINDOWS),"execution_kind");
            kind=k;model=id(m);revision=id(v);architecture=id(arch);adapter=id(ad);mode=executionMode;configSha=sha(configuration);runtime=rt;
            input=in;output=out;license=id(lic);qualification=q;
            need(langs!=null&&!langs.isEmpty()&&langs.size()<=16,"languages");TreeSet<String> ls=new TreeSet<>();
            for(String l:langs){need(language(l),"explicit_language");ls.add(l);}
            languages=Collections.unmodifiableSortedSet(ls);
            need(f>0&&f<=16000L*2700&&seg>0&&seg<=64&&mem>0&&mem<=512L*1024*1024&&items>0&&items<=20000,"limits");
            frames=f;segments=seg;workingBytes=mem;maxItems=items;
            need(members!=null&&!members.isEmpty()&&members.size()<=32,"asset_count");
            TreeMap<String,Asset> mp=new TreeMap<>();long total=0;boolean modelData=false,token=false,licenseFile=false,notice=false;
            for(Asset a:members){need(a!=null&&mp.put(a.name,a)==null,"asset_duplicate");total+=a.bytes;need(total<=MAX_PACK,"pack_limit");
                modelData|=a.role==Role.MODEL_DATA;token|=a.role==Role.TOKEN_TABLE;licenseFile|=a.role==Role.LICENSE;notice|=a.role==Role.NOTICE;}
            need(modelData&&(kind!=Kind.ASR||token),"model_roles");
            need(q!=Qualification.QUALIFIED||(licenseFile&&notice),"qualification_license_notice");
            packBytes=total;assets=Collections.unmodifiableSortedMap(mp);
            StringBuilder s=new StringBuilder(fields("voice-model-v1",kind,model,revision,architecture,adapter,mode,configSha,runtime.digest,input,output,license,q,frames,segments,workingBytes,maxItems,ls.size()));
            for(String l:ls)s.append(fields(l));s.append(fields(mp.size()));for(Asset a:mp.values())s.append(a.canonical());
            digest=VoiceModelRegistry.digest(s.toString());
        }
    }
    /** An explicit single language slot; no mixed/unknown fallback. Owner/install/epoch scoped. */
    static final class Scope {
        final String owner,installation,epoch,language,digest; final Kind kind;
        Scope(String o,String i,String e,Kind k,String l)throws Exception{
            owner=id(o);installation=id(i);epoch=id(e);need(k!=null&&language(l),"explicit_language");
            kind=k;language=l;digest=VoiceModelRegistry.digest(fields("voice-slot-v1",owner,installation,epoch,kind,language));
        }
    }
    /** Detached approval references are not signatures. Authority must authenticate and recheck exact
     * released descriptor+runtime+scope and current authority, never trust self-reported qualification. */
    interface Authority {
        void current(Scope scope)throws Exception;
        void verifyRelease(Scope scope,Descriptor descriptor,String approvalSha)throws Exception;
    }
    /** Trusted private immutable installation lease. No arbitrary paths, JNI or downloaded executable. */
    interface Assets extends AutoCloseable {
        String installSha()throws Exception;
        Set<String> inventory()throws Exception;
        InputStream open(String fixedRole)throws Exception;
        @Override void close()throws Exception;
    }
    interface AssetStore { Assets open(Scope scope,String descriptorSha,String installSha)throws Exception; }
    interface ImportSource { Set<String> inventory()throws Exception; InputStream open(String fixedRole)throws Exception; }
    /** Private host transaction: exclusive new immutable install identity, bounded fixed roles
     * only, atomically publish after fsync, close aborts any unfinished stage; never overwrites.
     * No receipt is authority. Unknown publish outcome requires reconciliation, not retries. */
    interface InstallStage extends AutoCloseable {
        String installSha()throws Exception;
        OutputStream create(String fixedRole)throws Exception;
        void publish()throws Exception;
        @Override void close()throws Exception;
    }
    interface Installer { InstallStage begin(Scope scope,String descriptorSha)throws Exception; }
    /** Compiled-in runtime adapter compatibility check; not a reflection, URL or code-loading API.
     * Actual ASR and diarization adapters consume distinct output contracts. */
    interface EngineAdapter {
        boolean supports(Descriptor descriptor,Runtime actualRuntime);
    }
    static final class Installed {
        final String descriptorSha,approvalSha,installSha;
        Installed(String d,String a,String i)throws Exception{descriptorSha=sha(d);approvalSha=sha(a);installSha=sha(i);}
        String canonical(){return fields(descriptorSha,approvalSha,installSha);}
    }
    static final class State {
        final long generation; final Installed active,previous;
        State(long g,Installed a,Installed p)throws Exception{
            need(g>=0&&(g==0)==(a==null)&&(a!=null||p==null),"invalid_state");
            need(p==null||!a.descriptorSha.equals(p.descriptorSha),"same_previous");
            generation=g;active=a;previous=p;
        }
        String canonical(){return fields(generation,active==null?"":active.canonical(),previous==null?"":previous.canonical());}
    }
    /** Immutable scope and full active/previous state captured at explicit selection,
     * not regenerated by a delayed worker. Prevents model A→B→A generation ABA. */
    static final class Selection {
        final String scopeSha;
        final long generation;
        final Installed active;
        private final String fullState;
        private Selection(Scope s,State st){scopeSha=s.digest;generation=st.generation;active=st.active;fullState=st.canonical();}
        private boolean matches(Scope s,State st){return scopeSha.equals(s.digest)&&fullState.equals(st.canonical());}
    }
    interface Work<T>{T run()throws Exception;}
    /** Host must implement a synchronous exclusive scope fence spanning authority,
     * slot and asset lease, including revocation/owner changes. No callbacks after return. */
    interface Fence { <T> T within(Scope scope,Work<T> action)throws Exception; }
    /** One atomic durable CAS for active+previous generation; missing slot is state zero.
     * On unknown commit caller must cold-read, never retry automatically. No in-place asset overwrite. */
    interface Journal {
        State read(Scope scope)throws Exception;
        boolean compareAndSet(Scope scope,State expected,State next)throws Exception;
    }
    static final class Provenance {
        final String scopeSha,descriptorSha,approvalSha,installationSha,runtimeSha,sourceSha,digest;
        final long generation;
        Provenance(Scope scope,State state,Descriptor d,String source)throws Exception{
            scopeSha=scope.digest;descriptorSha=d.digest;approvalSha=state.active.approvalSha;
            installationSha=state.active.installSha;runtimeSha=d.runtime.digest;sourceSha=sha(source);generation=state.generation;
            digest=VoiceModelRegistry.digest(fields("voice-result-provenance-v1",scopeSha,descriptorSha,approvalSha,installationSha,runtimeSha,sourceSha,generation));
        }
    }
    interface SelectedWork<T>{T use(Descriptor descriptor,Assets assets,Provenance provenance)throws Exception;}
    private final Map<String,Descriptor> catalog;private final Map<String,EngineAdapter> adapters;
    private final Authority authority;private final Fence fence;private final Journal journal;private final AssetStore storage;
    VoiceModelRegistry(Collection<Descriptor> descriptors,Map<String,EngineAdapter> compiledAdapters,
                       Authority a,Fence f,Journal j,AssetStore s)throws Exception{
        need(descriptors!=null&&descriptors.size()<=64&&compiledAdapters!=null&&compiledAdapters.size()<=16&&a!=null&&f!=null&&j!=null&&s!=null,"unbound_registry");
        Map<String,Descriptor> m=new HashMap<>();Set<String> versions=new HashSet<>();
        for(Descriptor d:descriptors){need(d!=null&&m.put(d.digest,d)==null&&versions.add(fields(d.kind,d.model,d.revision)),"duplicate_model_release");}
        Map<String,EngineAdapter> engines=new HashMap<>();for(Map.Entry<String,EngineAdapter> e:compiledAdapters.entrySet()){need(e.getValue()!=null,"invalid_adapter");engines.put(id(e.getKey()),e.getValue());}
        catalog=Collections.unmodifiableMap(m);adapters=Collections.unmodifiableMap(engines);authority=a;fence=f;journal=j;storage=s;
    }
    private Descriptor eligible(Scope s,Installed i,Runtime rt)throws Exception{
        need(i!=null,"unavailable");return eligible(s,i.descriptorSha,i.approvalSha,rt);
    }
    private Descriptor eligible(Scope s,String descriptorSha,String approvalSha,Runtime rt)throws Exception{
        need(s!=null&&rt!=null,"unavailable");sha(descriptorSha);sha(approvalSha);authority.current(s);
        Descriptor d=catalog.get(descriptorSha);need(d!=null&&d.kind==s.kind&&d.languages.contains(s.language)&&d.qualification==Qualification.QUALIFIED,"unqualified_model");
        need(d.runtime.digest.equals(rt.digest)&&adapters.containsKey(d.adapter)&&adapters.get(d.adapter).supports(d,rt),"runtime_incompatible");
        authority.verifyRelease(s,d,approvalSha);authority.current(s);return d;
    }
    private void verify(Scope s,Descriptor d,Installed i,Assets a)throws Exception{
        authority.current(s);need(a!=null&&i.installSha.equals(a.installSha())&&d.assets.keySet().equals(a.inventory()),"install_inventory");
        byte[] buf=new byte[65536];
        for(Asset member:d.assets.values()){
            authority.current(s);long count=0;MessageDigest md=MessageDigest.getInstance("SHA-256");
            try(InputStream stream=a.open(member.name)){
                need(stream!=null,"asset_missing");
                for(;;){authority.current(s);int n=stream.read(buf);authority.current(s);if(n==-1)break;
                    need(n>0&&n<=buf.length&&n<=member.bytes-count,"asset_size");count+=n;md.update(buf,0,n);}
            }
            need(count==member.bytes&&member.sha.equals(hex(md.digest())),"asset_hash");
        }
        need(i.installSha.equals(a.installSha())&&d.assets.keySet().equals(a.inventory()),"install_changed");authority.current(s);
    }
    /** Explicit install action; no activation follows automatically. Copy exact data roles into
     * a fresh host transaction, checking bounded hash and authority before publication. */
    Installed install(Scope s,String descriptorSha,String approvalSha,Runtime rt,ImportSource source,Installer installer)throws Exception{
        need(s!=null&&source!=null&&installer!=null,"install_arguments");
        return fence.within(s,()->{
            Descriptor d=eligible(s,descriptorSha,approvalSha,rt);
            need(d.assets.keySet().equals(source.inventory()),"source_inventory");
            try(InstallStage stage=installer.begin(s,d.digest)){
                need(stage!=null,"install_stage_missing");String fresh=sha(stage.installSha());
                byte[] buf=new byte[65536];
                for(Asset member:d.assets.values()){
                    authority.current(s);long count=0;MessageDigest md=MessageDigest.getInstance("SHA-256");
                    try(InputStream in=source.open(member.name);OutputStream out=stage.create(member.name)){
                        need(in!=null&&out!=null,"install_member_missing");
                        for(;;){authority.current(s);int n=in.read(buf);authority.current(s);if(n==-1)break;
                            need(n>0&&n<=buf.length&&n<=member.bytes-count,"asset_size");count+=n;md.update(buf,0,n);out.write(buf,0,n);}
                    }
                    need(count==member.bytes&&member.sha.equals(hex(md.digest())),"asset_hash");
                }
                need(fresh.equals(stage.installSha())&&d.assets.keySet().equals(source.inventory()),"stage_changed");
                eligible(s,descriptorSha,approvalSha,rt);authority.current(s);stage.publish();
                Installed result=new Installed(d.digest,approvalSha,fresh);
                try(Assets bytes=storage.open(s,d.digest,fresh)){verify(s,d,result,bytes);}
                eligible(s,result,rt);return result;
            }
        });
    }
    private State state(Scope s)throws Exception{State st=journal.read(s);need(st!=null,"journal_unavailable");return st;}
    /** Explicit user decision for exact immutable installed descriptor; only metadata pointer changes.
     * Staging private immutable files is a separate trusted host step. Retain both versions. */
    State activate(Scope s,State expected,Installed candidate,Runtime rt,Decision decision)throws Exception{
        need(s!=null&&expected!=null&&decision!=null,"activation_arguments");
        return fence.within(s,()->{
            authority.current(s);State old=state(s);need(old.canonical().equals(expected.canonical()),"stale_generation");
            Installed next=decision==Decision.ROLLBACK?old.previous:candidate;
            need(next!=null&&((decision==Decision.INITIAL_INSTALL&&old.active==null)||(decision!=Decision.INITIAL_INSTALL&&old.active!=null)),"invalid_transition");
            need(decision!=Decision.ROLLBACK||candidate==null,"rollback_exact_previous");
            if(decision==Decision.REAUTHORIZE){
                need(old.active.descriptorSha.equals(next.descriptorSha)&&old.active.installSha.equals(next.installSha)&&
                    !old.active.approvalSha.equals(next.approvalSha),"reauthorize_exact_install_new_approval");
            }else need(old.active==null||!next.descriptorSha.equals(old.active.descriptorSha),"same_model");
            need(old.generation<Long.MAX_VALUE,"generation_limit");
            Descriptor d=eligible(s,next,rt);
            try(Assets bytes=storage.open(s,next.descriptorSha,next.installSha)){verify(s,d,next,bytes);}
            // Reverify release at publication, under the same trusted fence.
            eligible(s,next,rt);authority.current(s);
            State n=new State(old.generation+1,next,decision==Decision.REAUTHORIZE?old.previous:old.active);
            need(journal.compareAndSet(s,old,n),"activation_conflict");return n;
        });
    }
    /** Capture current exact scope/state at explicit local selection, before queueing a worker.
     * A selection token is not recorder proof, consent or permission to invoke an engine. */
    Selection selection(Scope s,String exactDescriptor,Runtime actual)throws Exception{
        need(s!=null,"selection_arguments");sha(exactDescriptor);
        return fence.within(s,()->{
            authority.current(s);State st=state(s);need(st.active!=null&&st.active.descriptorSha.equals(exactDescriptor),"exact_model_required");
            eligible(s,st.active,actual);need(st.canonical().equals(state(s).canonical()),"selection_changed");
            authority.current(s);return new Selection(s,st);
        });
    }
    /** Select exact active descriptor and source; held lease for callback, no fallback.
     * Callback may compute local data only; durable publication needs independent original-source
     * and current-provenance recheck. Never send, persist or treat this as recorder proof. */
    <T> T withSelected(Scope s,Selection expected,Runtime actual,String sourceSha,SelectedWork<T> work)throws Exception{
        need(s!=null&&expected!=null&&work!=null,"selection_arguments");sha(sourceSha);
        return fence.within(s,()->{
            authority.current(s);State st=state(s);need(st.active!=null&&expected.matches(s,st),"stale_selection");
            Descriptor d=eligible(s,st.active,actual);
            try(Assets bytes=storage.open(s,d.digest,st.active.installSha)){
                verify(s,d,st.active,bytes);eligible(s,st.active,actual);
                need(expected.matches(s,state(s)),"stale_selection");authority.current(s);
                T result=work.use(d,bytes,new Provenance(s,st,d,sourceSha));
                authority.current(s);eligible(s,st.active,actual);verify(s,d,st.active,bytes);
                need(expected.matches(s,state(s)),"selection_changed");authority.current(s);
                return result;
            }
        });
    }
}
