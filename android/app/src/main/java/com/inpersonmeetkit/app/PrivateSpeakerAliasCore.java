package com.inpersonmeetkit.app;

import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Unregistered worker-only local speaker alias persistence contract.
 * The caller must independently verify selected owner, sealed result, timeline bytes
 * and current generation. Neither IDs nor this class confer authority.
 * No default store, media, biometric identity, draft, export or agent path. */
final class PrivateSpeakerAliasCore {
    static final int MAX_KEYS=SpeakerTimelineSidecar.MAX_SEGMENTS*SpeakerAlignmentPolicy.MAX_SPEAKERS;
    static final int MAX_BYTES=192*1024;
    private static final int MAGIC=0x53414c32;
    interface Authority {
        /** Must verify current selected owner, generation, exact original result and
         * validated speaker evidence, not merely equality to caller-supplied IDs. */
        void requireCurrent(SpeakerReviewSelection.Scope selected,SpeakerTimelineSidecar.Timeline verified)throws Exception;
    }
    interface Store {
        /** null only for positively absent exact scope; errors/corruption throw.
         * No create, repair, migration, deletion or fallback on a read. */
        byte[] read(String scopeDigest)throws Exception;
        /** Atomically compare exact bytes (including null absence), then commit replacement.
         * Must enforce global capacity, invoke gate immediately before commit acceptance,
         * durably commit, and verify readback. Unknown outcome throws, never retries. */
        boolean compareAndSet(String scopeDigest,byte[] expected,byte[] replacement,SpeakerAlignmentPolicy.Check gate)throws Exception;
    }
    static final class Snapshot {
        final long revision;final Map<String,String> aliases;
        Snapshot(long revision,Map<String,String> aliases){this.revision=revision;this.aliases=Collections.unmodifiableMap(new TreeMap<>(aliases));}
    }
    private final SpeakerReviewSelection.Scope selected;
    private final SpeakerTimelineSidecar.Timeline timeline;
    private final Authority authority;private final Store store;
    private final AtomicBoolean retired=new AtomicBoolean();
    private SpeakerReviewPresenter presenter;
    private final Map<String,SpeakerAliasModel.Key> issued=new TreeMap<>();
    private final String scope;
    private byte[] previous;
    private Snapshot snapshot;
    private PrivateSpeakerAliasCore(SpeakerReviewSelection.Scope s,SpeakerTimelineSidecar.Timeline t,Authority a,Store b)throws Exception{
        if(s==null||t==null||a==null||b==null)throw new IOException("speaker_alias_unavailable");
        selected=s;timeline=t;authority=a;store=b;
        SpeakerTimelineSidecar.Expected e=t.expected;
        if(!e.owner.equals(s.owner)||!e.installation.equals(s.installation)||!e.meeting.equals(s.meeting)||e.epoch!=s.epoch||!e.witness.equals(s.seal)||!e.textResult.equals(s.version))throw new IOException("speaker_alias_scope");
        scope=scopeDigest(s,t.identity);
    }
    static String scopeDigest(SpeakerReviewSelection.Scope s,String timelineIdentity)throws Exception{
        if(!SpeakerTimelineSidecar.digest(timelineIdentity))throw new IOException("speaker_alias_scope");
        // Generation is ephemeral, excluded from persistent key; all evidence identity retained.
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();DataOutputStream out=new DataOutputStream(bytes);
        out.writeUTF("private-speaker-alias-v1");out.writeUTF(s.owner);out.writeUTF(s.installation);out.writeUTF(s.meeting);
        out.writeLong(s.epoch);out.writeUTF(s.seal);out.writeUTF(s.version);out.writeUTF(timelineIdentity);out.flush();
        byte[] digest=MessageDigest.getInstance("SHA-256").digest(bytes.toByteArray());
        StringBuilder hex=new StringBuilder();for(byte b:digest)hex.append(String.format(Locale.ROOT,"%02x",b&255));return hex.toString();
    }
    static PrivateSpeakerAliasCore open(SpeakerReviewSelection.Scope selected,SpeakerTimelineSidecar.Timeline verified,Authority authority,Store store,boolean explicit)throws Exception{
        if(!explicit)throw new IOException("speaker_alias_action");
        PrivateSpeakerAliasCore core=new PrivateSpeakerAliasCore(selected,verified,authority,store);
        try{core.initialize();return core;}catch(Exception e){core.close();throw e;}
    }
    private void current()throws Exception{
        if(retired.get())throw new IOException("speaker_alias_retired");
        authority.requireCurrent(selected,timeline);
        if(retired.get())throw new IOException("speaker_alias_retired");
    }
    private static String key(SpeakerAliasModel.Key k){return k.segment+":"+k.speaker;}
    private void initialize()throws Exception{
        current();presenter=new SpeakerReviewPresenter(timeline,this::current);
        List<Set<Integer>> positive=new ArrayList<>();
        for(List<SpeakerAlignmentPolicy.Label> labels:timeline.estimatedLabels){
            Set<Integer> matched=new HashSet<>();
            for(SpeakerAlignmentPolicy.Label l:labels){current();if(l.speaker>=0&&l.reason==SpeakerAlignmentPolicy.Reason.ESTIMATED_UNIQUE)matched.add(l.speaker);}
            positive.add(matched);
        }
        for(int at=0;at<=MAX_KEYS;at+=SpeakerReviewPresenter.PAGE){
            List<SpeakerReviewPresenter.Row> rows=presenter.page(timeline.identity,at,this::current);
            for(SpeakerReviewPresenter.Row row:rows){
                current();String k=key(row.key);
                // Only clusters with positive estimated word evidence are nameable.
                // A span-only sample, unknown or overlap cannot grant authority.
                int section=row.sectionNumber-1;
                if(positive.get(section).contains(row.key.speaker)&&issued.put(k,row.key)!=null)throw new IOException("speaker_alias_duplicate");
            }
            if(rows.size()<SpeakerReviewPresenter.PAGE)break;
            if(at+rows.size()>MAX_KEYS)throw new IOException("speaker_alias_limit");
        }
        byte[] raw=store.read(scope);current();
        if(raw!=null&&raw.length>MAX_BYTES)throw new IOException("speaker_alias_limit");
        previous=raw==null?null:raw.clone();snapshot=raw==null?new Snapshot(0,Collections.emptyMap()):decode(scope,raw);
        for(Map.Entry<String,String> entry:snapshot.aliases.entrySet()){
            SpeakerAliasModel.Key k=issued.get(entry.getKey());if(k==null)throw new IOException("speaker_alias_evidence");
            presenter.name(timeline.identity,k,entry.getValue(),true,this::current);
        }
        current();
    }
    synchronized List<SpeakerReviewPresenter.Row> page(int offset)throws Exception{
        try{current();
            if(!Arrays.equals(previous,store.read(scope)))throw new IOException("speaker_alias_conflict");
            List<SpeakerReviewPresenter.Row> out=presenter.page(timeline.identity,offset,this::current);
            current();return out;
        }
        catch(Exception e){close();throw e;}
    }
    synchronized boolean canName(SpeakerAliasModel.Key k)throws Exception{
        current();return k!=null&&k.equals(issued.get(key(k)));
    }
    synchronized List<SpeakerReviewPresenter.Row> assign(SpeakerAliasModel.Key k,String name,boolean explicit,int offset)throws Exception{
        try{
            current();if(!explicit||!canName(k))throw new IOException("speaker_alias_evidence");
            // Existing presenter validates exact issued key and full alias Unicode policy.
            presenter.name(timeline.identity,k,name,true,this::current);
            Map<String,String> next=new TreeMap<>(snapshot.aliases);
            if(name==null)next.remove(key(k));else next.put(key(k),name);
            if(snapshot.revision==Long.MAX_VALUE)throw new IOException("speaker_alias_limit");
            Snapshot candidate=new Snapshot(snapshot.revision+1,next);byte[] raw=encode(scope,candidate);
            current();if(!store.compareAndSet(scope,previous==null?null:previous.clone(),raw.clone(),this::current))throw new IOException("speaker_alias_conflict");
            byte[] readback=store.read(scope);
            if(!Arrays.equals(raw,readback))throw new IOException("speaker_alias_uncertain");
            current();previous=raw;snapshot=candidate;return page(offset);
        }catch(Exception e){close();throw e;}
    }
    void retire(){retired.set(true);}
    synchronized void close(){retire();if(presenter!=null)presenter.retire();presenter=null;issued.clear();previous=null;snapshot=null;}
    // Same Unicode acceptance policy as SpeakerAliasModel.assign; codec fails
    // closed even if a backend read returns crafted but internally hashed bytes.
    private static boolean validName(String name){
        if(name==null||!SpeakerTimestampAdapter.validText(name,80)||name.trim().isEmpty())return false;
        boolean visible=false;
        for(int i=0;i<name.length();){int cp=name.codePointAt(i);i+=Character.charCount(cp);int type=Character.getType(cp);
            if(Character.isISOControl(cp)||type==Character.FORMAT||type==Character.LINE_SEPARATOR||type==Character.PARAGRAPH_SEPARATOR)return false;
            if(!Character.isWhitespace(cp)&&!Character.isSpaceChar(cp)&&type!=Character.NON_SPACING_MARK&&type!=Character.COMBINING_SPACING_MARK&&type!=Character.ENCLOSING_MARK)visible=true;
        }
        return visible;
    }
    static byte[] encode(String scope,Snapshot s)throws Exception{
        if(!SpeakerTimelineSidecar.digest(scope)||s==null||s.revision<=0||s.aliases.size()>MAX_KEYS)throw new IOException("speaker_alias_format");
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();DataOutputStream out=new DataOutputStream(bytes);
        out.writeInt(MAGIC);out.writeUTF(scope);out.writeLong(s.revision);out.writeInt(s.aliases.size());
        for(Map.Entry<String,String> e:s.aliases.entrySet()){
            String k=e.getKey(),v=e.getValue();int cut=k.lastIndexOf(':');
            if(cut<0||!SpeakerTimelineSidecar.id(k.substring(0,cut))||!k.substring(cut+1).matches("0|[1-9][0-9]?")||Integer.parseInt(k.substring(cut+1))>=SpeakerAlignmentPolicy.MAX_SPEAKERS||!validName(v))throw new IOException("speaker_alias_format");
            out.writeUTF(k);out.writeUTF(v);
        }
        out.flush();byte[] body=bytes.toByteArray();out.write(MessageDigest.getInstance("SHA-256").digest(body));out.flush();
        byte[] raw=bytes.toByteArray();if(raw.length>MAX_BYTES)throw new IOException("speaker_alias_limit");return raw;
    }
    static Snapshot decode(String scope,byte[] raw)throws Exception{
        if(raw==null||raw.length<=32||raw.length>MAX_BYTES)throw new IOException("speaker_alias_format");
        byte[] body=Arrays.copyOf(raw,raw.length-32),digest=Arrays.copyOfRange(raw,raw.length-32,raw.length);
        if(!MessageDigest.isEqual(digest,MessageDigest.getInstance("SHA-256").digest(body)))throw new IOException("speaker_alias_format");
        DataInputStream in=new DataInputStream(new ByteArrayInputStream(body));
        if(in.readInt()!=MAGIC||!in.readUTF().equals(scope))throw new IOException("speaker_alias_scope");
        long revision=in.readLong();int count=in.readInt();if(revision<=0||count<0||count>MAX_KEYS)throw new IOException("speaker_alias_format");
        Map<String,String> map=new TreeMap<>();
        for(int i=0;i<count;i++)if(map.put(in.readUTF(),in.readUTF())!=null)throw new IOException("speaker_alias_duplicate");
        Snapshot s=new Snapshot(revision,map);
        if(in.read()!=-1||!Arrays.equals(raw,encode(scope,s)))throw new IOException("speaker_alias_format");
        return s;
    }
}
