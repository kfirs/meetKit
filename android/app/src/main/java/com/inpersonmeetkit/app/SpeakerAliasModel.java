package com.inpersonmeetkit.app;

import java.util.*;

/** Inert local-only presenter state model; no persistence or agent projection. */
final class SpeakerAliasModel {
    static final long MIN_SAMPLE=SpeakerTimestampAdapter.RATE,MAX_SAMPLE=6L*SpeakerTimestampAdapter.RATE;
    static final class Key {
        final String timelineIdentity,segment; final int speaker;
        private final Object issuer;
        private Key(Object issuer,String timelineIdentity,String segment,int speaker){this.issuer=issuer;this.timelineIdentity=timelineIdentity;this.segment=segment;this.speaker=speaker;}
        @Override public boolean equals(Object o){return o instanceof Key&&issuer==((Key)o).issuer&&speaker==((Key)o).speaker&&Objects.equals(timelineIdentity,((Key)o).timelineIdentity)&&Objects.equals(segment,((Key)o).segment);}
        @Override public int hashCode(){return Objects.hash(issuer,timelineIdentity,segment,speaker);}
    }
    static final class Preview {
        final Key key;final String timelineIdentity,segment;final long lo,hi;
        private Preview(Key key,long lo,long hi){this.key=key;timelineIdentity=key.timelineIdentity;segment=key.segment;this.lo=lo;this.hi=hi;}
    }
    /** Local selection generations/aliases are never forwarded. No default external projection API. */
    private final SpeakerTimelineSidecar.Timeline timeline;
    private final Object issuer=new Object();
    private final Map<Key,Preview> known=new LinkedHashMap<>();
    private final Map<Key,String> aliases=new HashMap<>();
    private boolean retired;
    SpeakerAliasModel(SpeakerTimelineSidecar.Timeline t,SpeakerAlignmentPolicy.Check gate)throws Exception{
        if(t==null||gate==null)throw new IllegalArgumentException("speaker_selection");timeline=t;
        for(int i=0;i<t.sections.size();i++){
            gate.current();SpeakerTimelineSidecar.Section s=t.sections.get(i);long frames=t.expected.segments.get(i).frames;
            for(SpeakerAlignmentPolicy.Label label:t.estimatedLabels.get(i))if(label.speaker>=0)known.putIfAbsent(key(s.id,label.speaker),null);
            // Do not offer identity sample from overlapped speech. Pick longest continuous unique span,
            // bounded to this exact original segment. No file creation or playback here.
            List<SpeakerAlignmentPolicy.Slice> intervals=SpeakerAlignmentPolicy.slices(s.spans,frames,gate);
            long runLo=-1,runHi=-1,mask=0;
            for(SpeakerAlignmentPolicy.Slice x:intervals){
                gate.current();
                if(Long.bitCount(x.mask)!=1){putRun(s.id,runLo,runHi,mask);runLo=-1;runHi=-1;mask=0;continue;}
                if(runHi==x.lo&&mask==x.mask){runHi=x.hi;}
                else{putRun(s.id,runLo,runHi,mask);runLo=x.lo;runHi=x.hi;mask=x.mask;}
            }
            putRun(s.id,runLo,runHi,mask);
        }
        gate.current();
    }
    private void putRun(String segment,long lo,long hi,long mask){
        if(lo<0||hi-lo<MIN_SAMPLE||Long.bitCount(mask)!=1)return;
        int cluster=Long.numberOfTrailingZeros(mask);Key k=key(segment,cluster);
        Preview old=known.get(k);long duration=Math.min(hi-lo,MAX_SAMPLE);
        if(old==null||old.hi-old.lo<duration)known.put(k,new Preview(k,lo,lo+duration));
    }
    private Key key(String segment,int speaker){return new Key(issuer,timeline.identity,segment,speaker);}
    private boolean issued(Key speaker){return speaker!=null&&speaker.issuer==issuer&&timeline.identity.equals(speaker.timelineIdentity)&&known.containsKey(speaker);}
    private void current(String exact,SpeakerAlignmentPolicy.Check gate)throws Exception{
        if(retired||gate==null||!timeline.identity.equals(exact))throw new IllegalArgumentException("speaker_selection");gate.current();
    }
    synchronized List<Key> speakers(String exact,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);return Collections.unmodifiableList(new ArrayList<>(known.keySet()));
    }
    synchronized Preview preview(String exact,Key speaker,boolean explicit,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);if(!explicit||!issued(speaker))throw new IllegalArgumentException("speaker_selection");
        Preview p=known.get(speaker);if(p==null||!p.key.equals(speaker)||!timeline.identity.equals(p.timelineIdentity))throw new IllegalArgumentException("speaker_selection");
        gate.current();return p;
    }
    /** Display-only bounds, deliberately not a replayable Preview capability. */
    static final class SampleRange {
        final long lo,hi;
        private SampleRange(long lo,long hi){this.lo=lo;this.hi=hi;}
    }
    synchronized SampleRange availableSample(String exact,Key speaker,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);if(!issued(speaker))throw new IllegalArgumentException("speaker_selection");
        Preview p=known.get(speaker);gate.current();return p==null?null:new SampleRange(p.lo,p.hi);
    }
    /** Future playback caller must re-check this and exact original media authority at use time. */
    synchronized boolean previewCurrent(String exact,Preview p,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);return p!=null&&issued(p.key)&&timeline.identity.equals(p.timelineIdentity)&&known.get(p.key)==p;
    }
    synchronized void assign(String exact,Key speaker,String name,boolean explicit,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);if(!explicit||!issued(speaker))throw new IllegalArgumentException("speaker_selection");
        if(name==null){aliases.remove(speaker);return;}
        if(!SpeakerTimestampAdapter.validText(name,80)||name.trim().isEmpty())throw new IllegalArgumentException("speaker_name");
        boolean visible=false;
        for(int i=0;i<name.length();){int cp=name.codePointAt(i);i+=Character.charCount(cp);int type=Character.getType(cp);
            if(Character.isISOControl(cp)||type==Character.FORMAT||type==Character.LINE_SEPARATOR||type==Character.PARAGRAPH_SEPARATOR)throw new IllegalArgumentException("speaker_name");
            if(!Character.isWhitespace(cp)&&!Character.isSpaceChar(cp)&&type!=Character.NON_SPACING_MARK&&type!=Character.COMBINING_SPACING_MARK&&type!=Character.ENCLOSING_MARK)visible=true;
        }
        if(!visible)throw new IllegalArgumentException("speaker_name");gate.current();aliases.put(speaker,name);
    }
    /** Exact user-entered alias only; presentation strings are not identity tokens. */
    synchronized String localAlias(String exact,Key speaker,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);if(!issued(speaker))throw new IllegalArgumentException("speaker_selection");
        String name=aliases.get(speaker);gate.current();return name;
    }
    synchronized String localLabel(String exact,Key speaker,SpeakerAlignmentPolicy.Check gate)throws Exception{
        current(exact,gate);if(speaker==null)return "Unknown speaker";if(!issued(speaker))throw new IllegalArgumentException("speaker_selection");
        String name=aliases.get(speaker);if(name!=null)return name;
        int section=0;for(int i=0;i<timeline.sections.size();i++)if(timeline.sections.get(i).id.equals(speaker.segment)){section=i+1;break;}
        return (timeline.sections.size()>1?"Section "+section+" · ":"")+"Speaker "+(speaker.speaker+1);
    }
    /** Source names are local-only, no export/agent mapper. In-memory state retired on current-scope loss. */
    synchronized void retire(){retired=true;aliases.clear();known.clear();}
}
