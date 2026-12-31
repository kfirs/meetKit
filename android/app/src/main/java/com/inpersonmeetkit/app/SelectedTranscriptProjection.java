package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

/** A local selection for explicit separate handoff consent, not a grant.
 * Does not mutate or promote the private transcript's nonshareable/incomplete
 * flags. Caller must reopen exact current Result under the trusted coordinator
 * and independently grant selected text to the authenticated recipient. */
final class SelectedTranscriptProjection {
    static final String LANGUAGE="he";
    static final int MAX_UTF8=65536;
    final String installation,meeting,seal,version,language,text,sourceKey,rawManifestDigest,audioSeal;
    final List<String> segmentIds;
    private SelectedTranscriptProjection(Result r,List<String> ids,String text,String seal,String version){
        installation=r.installation;meeting=r.meeting;this.seal=seal;this.version=version;language=LANGUAGE;this.text=text;sourceKey=r.key;rawManifestDigest=r.sourceDigest;audioSeal=r.audioSeal;segmentIds=Collections.unmodifiableList(new ArrayList<>(ids));
    }
    private static boolean digest(String s){return s!=null&&s.matches("[0-9a-f]{64}");}
    private static void field(DataOutputStream out,String s)throws Exception{
        byte[] bytes=s.getBytes(StandardCharsets.UTF_8);out.writeInt(bytes.length);out.write(bytes);
    }
    static SelectedTranscriptProjection fromCurrent(Result r,String expectedVersion,List<String> explicitSegmentIds)throws Exception{
        need(r!=null&&!r.shareable&&!r.wholeMeetingComplete&&id(r.installation)&&id(r.meeting)&&digest(r.key)&&digest(r.sourceDigest)&&digest(r.audioSeal)&&r.key.equals(expectedVersion),"transcript_selection_stale");
        need(explicitSegmentIds!=null&&!explicitSegmentIds.isEmpty()&&explicitSegmentIds.size()<=MAX_AUDIO,"transcript_selection_scope");
        Set<String> chosen=new HashSet<>();for(String i:explicitSegmentIds)need(id(i)&&chosen.add(i),"transcript_selection_scope");
        List<String> ids=new ArrayList<>();StringBuilder combined=new StringBuilder();ByteArrayOutputStream receipt=new ByteArrayOutputStream();
        ByteArrayOutputStream source=new ByteArrayOutputStream();
        try(DataOutputStream out=new DataOutputStream(source)){
            field(out,"meetmekit.selected-transcript-source.v1");field(out,r.meeting);field(out,r.sourceDigest);field(out,r.audioSeal);
        }
        String seal=hash(source.toByteArray());
        try(DataOutputStream out=new DataOutputStream(receipt)){
            field(out,"meetmekit.explicit-transcript-projection.v1");field(out,seal);field(out,r.key);field(out,LANGUAGE);
            out.writeInt(chosen.size());
            for(Segment row:r.ordered){
                if(!chosen.contains(row.id))continue;
                String value=LegacyTranscriptWorkerSpike.text(row.text,MAX_SEGMENT_TEXT);
                need(!value.trim().isEmpty(),"selected_no_speech");
                ids.add(row.id);if(combined.length()>0)combined.append("\n\n");combined.append(value);
                field(out,row.id);field(out,hash(value.getBytes(StandardCharsets.UTF_8)));
            }
            need(ids.equals(explicitSegmentIds)&&ids.size()==chosen.size(),"transcript_selection_scope");
            need(combined.toString().getBytes(StandardCharsets.UTF_8).length<=MAX_UTF8,"transcript_selection_bound");
            field(out,combined.toString());
        }
        return new SelectedTranscriptProjection(r,ids,combined.toString(),seal,hash(receipt.toByteArray()));
    }
    /** Product-only domain. Caller must have independently verified the
     * current durable original witness, installed pack, and cold result under
     * the product read lease. The legacy result key alone is not that proof. */
    static SelectedTranscriptProjection fromProductCurrent(Result r,LocalHebrewPilotAuthorization.State state,
            ProductLocalAudioWitness witness,String expectedVersion,String segment)throws Exception{
        need(state!=null&&state.phase==LocalHebrewPilotAuthorization.Phase.ACTIVE&&state.pack!=null&&witness!=null&&r!=null
            &&state.identity.sameLocalOwner(witness.original)&&state.identity.artifactSha.equals(witness.original.artifactSha)
            &&state.identity.installation.equals(r.installation)&&witness.original.meeting.equals(r.meeting)
            &&witness.manifestSha.equals(r.sourceDigest)&&witness.audioSealSha.equals(r.audioSeal),"product_projection_stale");
        need(r.ordered.size()==witness.ordered.size(),"product_projection_scope");
        for(int n=0;n<r.ordered.size();n++){
            Segment text=r.ordered.get(n);LegacyAudioCompletionWriter.Closed original=witness.ordered.get(n);
            need(text.id.equals(original.id)&&text.sourceFrames==original.frames&&text.rate==original.rate&&text.channels==original.channels,"product_projection_scope");
        }
        SelectedTranscriptProjection base=fromCurrent(r,expectedVersion,Collections.singletonList(segment));
        ByteArrayOutputStream binding=new ByteArrayOutputStream();
        try(DataOutputStream out=new DataOutputStream(binding)){
            field(out,"meetmekit.product.selected-transcript-source.v1");field(out,base.seal);
            field(out,state.identity.owner);field(out,state.identity.installation);field(out,state.identity.packageName);
            field(out,state.identity.artifactSha);field(out,state.identity.signerSha);out.writeLong(state.identity.authorityEpoch);
            out.writeLong(state.revision);field(out,state.pack.packInstallId);field(out,state.pack.receiptSha);field(out,witness.witnessSha);
        }
        String seal=hash(binding.toByteArray());
        ByteArrayOutputStream version=new ByteArrayOutputStream();
        try(DataOutputStream out=new DataOutputStream(version)){
            field(out,"meetmekit.product.explicit-transcript-projection.v1");field(out,seal);field(out,base.version);field(out,resultDigest(r));
        }
        return new SelectedTranscriptProjection(r,base.segmentIds,base.text,seal,hash(version.toByteArray()));
    }
    /** Complete immutable content/ordered segment digest, including rows not
     * selected for sending. UTF-8 text validated first, no substring/truncation. */
    static String resultDigest(Result r)throws Exception{
        need(r!=null&&!r.shareable&&!r.wholeMeetingComplete&&r.ordered.size()>0&&r.ordered.size()<=MAX_AUDIO
            &&r.frames>0&&r.frames<=MAX_FRAMES,"product_result_scope");
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        try(DataOutputStream out=new DataOutputStream(bytes)){
            field(out,"meetmekit.product.local-result-content.v1");field(out,r.key);field(out,r.installation);field(out,r.meeting);
            field(out,r.sourceDigest);field(out,r.audioSeal);out.writeLong(r.frames);out.writeInt(r.ordered.size());
            Set<String> ids=new HashSet<>();long frames=0;int chars=0;
            for(Segment row:r.ordered){
                need(id(row.id)&&ids.add(row.id)&&row.frames>0&&row.frames<=r.frames-frames&&row.sourceFrames>0,"product_result_scope");
                String value=LegacyTranscriptWorkerSpike.text(row.text,MAX_SEGMENT_TEXT);
                chars+=value.length();need(chars<=MAX_TEXT,"product_result_bound");frames+=row.frames;
                field(out,row.id);out.writeLong(row.sourceFrames);out.writeInt(row.rate);out.writeInt(row.channels);out.writeLong(row.frames);field(out,value);
            }
            need(frames==r.frames,"product_result_scope");
        }
        return hash(bytes.toByteArray());
    }
    boolean same(SelectedTranscriptProjection x){
        return x!=null&&installation.equals(x.installation)&&meeting.equals(x.meeting)&&seal.equals(x.seal)&&version.equals(x.version)&&language.equals(x.language)&&text.equals(x.text)&&segmentIds.equals(x.segmentIds)&&sourceKey.equals(x.sourceKey);
    }
}
