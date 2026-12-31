package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Canonical optional timeline payload contract only. No file I/O, native, UI or transport registration.
 * Product caller must provide current authoritative witness/result/pack and atomic no-clobber publication
 * with existing durable fsync/CAS/cancellation gates; supplied strings are not authorization. */
final class SpeakerTimelineSidecar {
    private static final int MAGIC=0x53505431; // SPT1
    static final int MAX_BYTES=2*1024*1024,MAX_SEGMENTS=16,MAX_TOTAL_WORDS=24000,MAX_TOTAL_SPANS=16000;
    private static final int MAX_TOTAL_TEXT=60000;
    static boolean id(String s){return s!=null&&s.matches("[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}");}
    static boolean digest(String s){return s!=null&&s.matches("[a-f0-9]{64}");}
    private static void need(boolean b)throws IOException{if(!b)throw new IOException("speaker_sidecar_unavailable");}
    static final class ExpectedSegment {
        final String id,text;final long frames;
        ExpectedSegment(String id,String text,long frames){
            this.id=id;this.text=text;this.frames=frames;
        }
    }
    enum OutputContract { TOKEN_START_V1, DIARIZATION_SPAN_V1 }
    /** Runtime-neutral model receipt. Constructed only from an independently verified model adapter's
     * typed provenance. It is not an allowlist, signature verifier, or permission to load a model. */
    static final class ModelProvenance {
        final String pluginId,version,descriptorSha,releaseApprovalSha,installationSha,sourceSha,packSha,runtimeSha,configurationSha;final OutputContract contract;
        ModelProvenance(String id,String version,String descriptor,String approval,String installation,String source,String pack,String runtime,String configuration,OutputContract contract)throws IOException{
            need(id!=null&&id.matches("[a-z0-9][a-z0-9_.-]{0,47}")&&version!=null&&version.matches("[a-zA-Z0-9][a-zA-Z0-9_.-]{0,31}")&&digest(descriptor)&&digest(approval)&&digest(installation)&&digest(source)&&digest(pack)&&digest(runtime)&&digest(configuration)&&contract!=null);
            pluginId=id;this.version=version;descriptorSha=descriptor;releaseApprovalSha=approval;installationSha=installation;sourceSha=source;packSha=pack;runtimeSha=runtime;configurationSha=configuration;this.contract=contract;
        }
    }
    static final class Expected {
        final String owner,installation,meeting,witness,textResult,policy;final long epoch;final ModelProvenance asr,diarizer;final List<ExpectedSegment> segments;
        Expected(String owner,String install,String meeting,long epoch,String witness,String textResult,ModelProvenance asr,ModelProvenance diarizer,String policy,List<ExpectedSegment> segs)throws IOException{
            need(id(owner)&&id(install)&&id(meeting)&&epoch>0&&digest(witness)&&digest(textResult)&&asr!=null&&asr.contract==OutputContract.TOKEN_START_V1&&diarizer!=null&&diarizer.contract==OutputContract.DIARIZATION_SPAN_V1&&asr.sourceSha.equals(diarizer.sourceSha)&&digest(policy)&&segs!=null&&segs.size()>0&&segs.size()<=MAX_SEGMENTS);
            this.owner=owner;installation=install;this.meeting=meeting;this.epoch=epoch;
            this.witness=witness;this.textResult=textResult;this.asr=asr;this.diarizer=diarizer;this.policy=policy;
            long frames=0,chars=0;Set<String> ids=new HashSet<>();List<ExpectedSegment> copy=new ArrayList<>();
            for(ExpectedSegment s:segs){need(s!=null&&id(s.id)&&ids.add(s.id)&&SpeakerTimestampAdapter.validText(s.text,SpeakerTimestampAdapter.MAX_TEXT)&&s.frames>0&&s.frames<=SpeakerTimestampAdapter.MAX_FRAMES-frames);
                frames+=s.frames;chars+=s.text.length();need(chars<=MAX_TOTAL_TEXT);copy.add(s);}
            segments=Collections.unmodifiableList(copy);
        }
    }
    /** Cluster IDs are segment-local, even when the same integer was emitted elsewhere.
     * Future meeting-global clustering needs a new separately qualified contract, not ID coincidence. */
    static final class Section {
        final String id;final List<SpeakerTimestampAdapter.Word> supports;final List<SpeakerAlignmentPolicy.Span> spans;
        Section(String id,List<SpeakerTimestampAdapter.Word> supports,List<SpeakerAlignmentPolicy.Span> spans){
            this.id=id;this.supports=Collections.unmodifiableList(new ArrayList<>(supports));
            this.spans=Collections.unmodifiableList(new ArrayList<>(spans));
        }
    }
    static final class Timeline {
        final Expected expected;final String identity;final List<Section> sections;
        final List<List<SpeakerAlignmentPolicy.Label>> estimatedLabels;
        final boolean shareable=false,wholeMeetingComplete=false;
        private Timeline(Expected e,String key,List<Section> sections,List<List<SpeakerAlignmentPolicy.Label>> labels){
            expected=e;identity=key;this.sections=Collections.unmodifiableList(new ArrayList<>(sections));estimatedLabels=Collections.unmodifiableList(new ArrayList<>(labels));
        }
    }
    private static byte[] sha(byte[] b)throws Exception{return MessageDigest.getInstance("SHA-256").digest(b);}
    private static String hex(byte[] b){StringBuilder out=new StringBuilder(b.length*2);for(byte x:b)out.append(String.format(Locale.ROOT,"%02x",x&255));return out.toString();}
    private static void put(DataOutputStream out,String s,int length)throws IOException{
        byte[] bytes=s.getBytes(StandardCharsets.US_ASCII);need(bytes.length==length);out.write(bytes);
    }
    private static void exact(DataInputStream in,String want,int length)throws IOException{
        byte[] raw=new byte[length];in.readFully(raw);need(Arrays.equals(raw,want.getBytes(StandardCharsets.US_ASCII)));
    }
    private static void putModel(DataOutputStream out,ModelProvenance p)throws IOException{
        out.writeByte(p.pluginId.length());put(out,p.pluginId,p.pluginId.length());out.writeByte(p.version.length());put(out,p.version,p.version.length());
        put(out,p.descriptorSha,64);put(out,p.releaseApprovalSha,64);put(out,p.installationSha,64);put(out,p.sourceSha,64);
        put(out,p.packSha,64);put(out,p.runtimeSha,64);put(out,p.configurationSha,64);out.writeByte(p.contract==OutputContract.TOKEN_START_V1?1:2);
    }
    private static void exactModel(DataInputStream in,ModelProvenance p)throws IOException{
        need(in.readUnsignedByte()==p.pluginId.length());exact(in,p.pluginId,p.pluginId.length());need(in.readUnsignedByte()==p.version.length());exact(in,p.version,p.version.length());
        exact(in,p.descriptorSha,64);exact(in,p.releaseApprovalSha,64);exact(in,p.installationSha,64);exact(in,p.sourceSha,64);
        exact(in,p.packSha,64);exact(in,p.runtimeSha,64);exact(in,p.configurationSha,64);need(in.readUnsignedByte()==(p.contract==OutputContract.TOKEN_START_V1?1:2));
    }
    private static byte[] textDigest(String s)throws Exception{return sha(s.getBytes(StandardCharsets.UTF_8));}
    /** TOKEN_START_V1 cannot assert a last-word end. Persist only lossless lexical groups,
     * each with at most one leading ASCII separator; the sole whole-text fallback is UNKNOWN.
     * This supplements the generic synthetic alignment validator, before labels are consumed. */
    private static void validateTokenStartContract(String text,long frames,List<SpeakerTimestampAdapter.Word> words)throws IOException{
        SpeakerTimestampAdapter.validate(text,frames,words);
        if(words.size()==1){need(words.get(0).timing==SpeakerTimestampAdapter.Timing.UNAVAILABLE);return;}
        for(int i=0;i<words.size();i++){
            SpeakerTimestampAdapter.Word w=words.get(i);
            if(i+1==words.size())need(w.timing==SpeakerTimestampAdapter.Timing.UNAVAILABLE);
            int from=w.from;if(from<w.to&&text.charAt(from)==' ')from++;
            need(from<w.to);
            for(int at=from;at<w.to;){
                int cp=text.codePointAt(at);at+=Character.charCount(cp);
                need(!Character.isWhitespace(cp)&&!Character.isSpaceChar(cp));
            }
        }
    }
    /** Never stores transcript text, participant names, raw audio or embedding vectors.
     * Authenticated text result and per-segment text digest are externally required on read. */
    static byte[] encode(Expected e,List<Section> sections,SpeakerAlignmentPolicy.Check gate)throws Exception{
        need(e!=null&&sections!=null&&sections.size()==e.segments.size()&&gate!=null);gate.current();
        ByteArrayOutputStream buf=new ByteArrayOutputStream();
        try(DataOutputStream out=new DataOutputStream(buf)){
            out.writeInt(MAGIC);put(out,e.owner,36);put(out,e.installation,36);put(out,e.meeting,36);out.writeLong(e.epoch);
            put(out,e.witness,64);put(out,e.textResult,64);putModel(out,e.asr);putModel(out,e.diarizer);put(out,e.policy,64);
            out.writeInt(sections.size());int words=0,spans=0;
            for(int i=0;i<sections.size();i++){
                gate.current();Section s=sections.get(i);ExpectedSegment exp=e.segments.get(i);
                need(s!=null&&exp.id.equals(s.id)&&s.supports.size()<=MAX_TOTAL_WORDS-words&&s.spans.size()<=MAX_TOTAL_SPANS-spans);
                words+=s.supports.size();spans+=s.spans.size();
                validateTokenStartContract(exp.text,exp.frames,s.supports);
                SpeakerAlignmentPolicy.align(exp.text,exp.frames,s.supports,s.spans,gate); // validates complete ranges and span bounds
                put(out,s.id,36);out.writeLong(exp.frames);out.write(textDigest(exp.text));out.writeInt(s.supports.size());
                for(SpeakerTimestampAdapter.Word w:s.supports){gate.current();out.writeInt(w.from);out.writeInt(w.to);out.writeByte(w.timing==SpeakerTimestampAdapter.Timing.ESTIMATED_NEXT_START?1:0);out.writeLong(w.lo);out.writeLong(w.hi);}
                // Canonical order (including exact duplicated same-speaker spans); bounded source metadata only.
                List<SpeakerAlignmentPolicy.Span> sorted=new ArrayList<>(s.spans);
                sorted.sort(Comparator.comparingLong((SpeakerAlignmentPolicy.Span x)->x.lo).thenComparingLong(x->x.hi).thenComparingInt(x->x.speaker));
                out.writeInt(sorted.size());for(SpeakerAlignmentPolicy.Span x:sorted){gate.current();out.writeInt(x.speaker);out.writeLong(x.lo);out.writeLong(x.hi);}
            }
        }
        byte[] body=buf.toByteArray();need(body.length<=MAX_BYTES-32);buf.write(sha(body));gate.current();return buf.toByteArray();
    }
    /** Independently supplied Expected must be from exact current authoritative text/capture; this checks
     * identity and canonical bytes, not filesystem trust, grants, or authenticity of model outputs. */
    static Timeline decode(Expected expected,byte[] input,SpeakerAlignmentPolicy.Check gate)throws Exception{
        need(expected!=null&&input!=null&&input.length>32&&input.length<=MAX_BYTES&&gate!=null);gate.current();byte[] raw=input.clone();
        byte[] body=Arrays.copyOf(raw,raw.length-32),hash=Arrays.copyOfRange(raw,raw.length-32,raw.length);
        need(MessageDigest.isEqual(sha(body),hash));List<Section> rows=new ArrayList<>();List<List<SpeakerAlignmentPolicy.Label>> labels=new ArrayList<>();
        try(DataInputStream in=new DataInputStream(new ByteArrayInputStream(body))){
            need(in.readInt()==MAGIC);exact(in,expected.owner,36);exact(in,expected.installation,36);exact(in,expected.meeting,36);need(in.readLong()==expected.epoch);
            exact(in,expected.witness,64);exact(in,expected.textResult,64);exactModel(in,expected.asr);exactModel(in,expected.diarizer);exact(in,expected.policy,64);
            need(in.readInt()==expected.segments.size());int nWords=0,nSpans=0;
            for(ExpectedSegment e:expected.segments){
                gate.current();exact(in,e.id,36);need(in.readLong()==e.frames);byte[] actual=new byte[32];in.readFully(actual);need(MessageDigest.isEqual(actual,textDigest(e.text)));
                int n=in.readInt();need(n>=0&&n<=SpeakerTimestampAdapter.MAX_WORDS&&n<=MAX_TOTAL_WORDS-nWords);nWords+=n;
                List<SpeakerTimestampAdapter.Word> words=new ArrayList<>(n);
                for(int i=0;i<n;i++){
                    gate.current();int from=in.readInt(),to=in.readInt(),kind=in.readUnsignedByte();long lo=in.readLong(),hi=in.readLong();
                    need(kind==1||(kind==0&&lo==-1&&hi==-1));
                    words.add(kind==1?SpeakerTimestampAdapter.Word.estimated(from,to,lo,hi):SpeakerTimestampAdapter.Word.unknown(from,to));
                }
                int k=in.readInt();need(k>=0&&k<=MAX_TOTAL_SPANS-nSpans);nSpans+=k;List<SpeakerAlignmentPolicy.Span> spans=new ArrayList<>(k);
                for(int i=0;i<k;i++){gate.current();spans.add(new SpeakerAlignmentPolicy.Span(in.readInt(),in.readLong(),in.readLong()));}
                validateTokenStartContract(e.text,e.frames,words);
                Section s=new Section(e.id,words,spans);rows.add(s);labels.add(SpeakerAlignmentPolicy.align(e.text,e.frames,words,spans,gate));
            }
            need(in.read()==-1);
        }
        need(Arrays.equals(raw,encode(expected,rows,gate)));gate.current();
        return new Timeline(expected,hex(sha(raw)),rows,labels);
    }
    enum ImmutableState { NEW, SAME }
    /** Caller executes inside its actual authoritative exclusive writer/CAS:
     * new permits only once-create, equal is idempotent, changed is held (never replace). */
    static ImmutableState immutableState(Expected e,byte[] candidate,byte[] previous,SpeakerAlignmentPolicy.Check gate)throws Exception{
        need(candidate!=null&&candidate.length<=MAX_BYTES&&(previous==null||previous.length<=MAX_BYTES));
        byte[] proposed=candidate.clone(),stored=previous==null?null:previous.clone();
        decode(e,proposed,gate);if(stored==null){gate.current();return ImmutableState.NEW;}
        decode(e,stored,gate);need(MessageDigest.isEqual(proposed,stored));gate.current();return ImmutableState.SAME;
    }
}
