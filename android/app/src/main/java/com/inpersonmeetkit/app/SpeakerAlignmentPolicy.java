package com.inpersonmeetkit.app;

import java.util.*;

/** Inert metadata-only alignment. One original audio segment per invocation. */
final class SpeakerAlignmentPolicy {
    static final int MAX_SPANS=16000,MAX_SPEAKERS=32;
    enum Reason { ESTIMATED_UNIQUE, TIMING_UNAVAILABLE, OVERLAP, SPEAKER_BOUNDARY, NO_COVERAGE, WEAK_COVERAGE }
    static final class Span {
        final int speaker;final long lo,hi;
        Span(int speaker,long lo,long hi){this.speaker=speaker;this.lo=lo;this.hi=hi;}
    }
    static final class Label {
        final SpeakerTimestampAdapter.Word word;final int speaker;final Reason reason;final long uniqueFrames;
        Label(SpeakerTimestampAdapter.Word w,int s,Reason r,long n){word=w;speaker=s;reason=r;uniqueFrames=n;}
    }
    private static final class Event {
        final long at;final int speaker,delta;
        Event(long at,int speaker,int delta){this.at=at;this.speaker=speaker;this.delta=delta;}
    }
    static final class Slice {
        final long lo,hi;final long mask;
        Slice(long l,long h,long m){lo=l;hi=h;mask=m;}
    }
    interface Check {void current()throws Exception;}
    private static void need(boolean b){if(!b)throw new IllegalArgumentException("speaker_alignment_unavailable");}
    static List<Slice> slices(List<Span> spans,long frames,Check gate)throws Exception {
        need(spans!=null&&spans.size()<=MAX_SPANS&&frames>0&&frames<=SpeakerTimestampAdapter.MAX_FRAMES&&gate!=null);
        gate.current();List<Event> events=new ArrayList<>(spans.size()*2);
        for(Span s:spans){gate.current();need(s!=null&&s.speaker>=0&&s.speaker<MAX_SPEAKERS&&s.lo>=0&&s.hi>s.lo&&s.hi<=frames);events.add(new Event(s.lo,s.speaker,1));events.add(new Event(s.hi,s.speaker,-1));}
        events.sort(Comparator.comparingLong(e->e.at));gate.current();
        List<Slice> out=new ArrayList<>();long last=0,mask=0;int[] active=new int[MAX_SPEAKERS];
        for(int i=0;i<events.size();){
            gate.current();long at=events.get(i).at;if(at>last&&mask!=0)out.add(new Slice(last,at,mask));
            int j=i;while(j<events.size()&&events.get(j).at==at){if((j&255)==0)gate.current();Event e=events.get(j++);active[e.speaker]+=e.delta;}
            mask=0;for(int k=0;k<active.length;k++){need(active[k]>=0);if(active[k]>0)mask|=1L<<k;}
            last=at;i=j;
        }
        need(mask==0);gate.current();return Collections.unmodifiableList(out);
    }
    static List<Label> align(String text,long frames,List<SpeakerTimestampAdapter.Word> words,List<Span> spans,Check gate)throws Exception{
        SpeakerTimestampAdapter.validate(text,frames,words);List<Slice> slices=slices(spans,frames,gate);
        List<Label> out=new ArrayList<>();int cursor=0;
        for(SpeakerTimestampAdapter.Word w:words){
            gate.current();if(w.timing==SpeakerTimestampAdapter.Timing.UNAVAILABLE){out.add(new Label(w,-1,Reason.TIMING_UNAVAILABLE,0));continue;}
            while(cursor<slices.size()&&slices.get(cursor).hi<=w.lo)cursor++;
            long[] coverage=new long[MAX_SPEAKERS];boolean overlap=false;long seen=0;
            for(int i=cursor;i<slices.size()&&slices.get(i).lo<w.hi;i++){
                gate.current();Slice s=slices.get(i);long n=Math.min(s.hi,w.hi)-Math.max(s.lo,w.lo);if(n<=0)continue;
                if(Long.bitCount(s.mask)>1){overlap=true;continue;}
                int cluster=Long.numberOfTrailingZeros(s.mask);coverage[cluster]+=n;seen|=s.mask;
            }
            long highest=0;for(long n:coverage)highest=Math.max(highest,n);
            Reason r;int speaker=-1;
            if(overlap)r=Reason.OVERLAP;
            else if(seen==0)r=Reason.NO_COVERAGE;
            else if(Long.bitCount(seen)>1)r=Reason.SPEAKER_BOUNDARY;
            else if(highest*10L<(w.hi-w.lo)*7L)r=Reason.WEAK_COVERAGE;
            else{r=Reason.ESTIMATED_UNIQUE;speaker=Long.numberOfTrailingZeros(seen);}
            out.add(new Label(w,speaker,r,highest));
        }
        gate.current();return Collections.unmodifiableList(out);
    }
    /** Adjacent anonymous speaker label grouping; uncertain words stay in sequence. */
    static List<List<Label>> turns(List<Label> labels){
        List<List<Label>> out=new ArrayList<>();List<Label> current=null;Label prev=null;
        for(Label l:labels){
            boolean same=prev!=null&&l.speaker>=0&&prev.speaker==l.speaker&&prev.word.hi>=0&&l.word.lo>=prev.word.hi&&l.word.lo-prev.word.hi<=SpeakerTimestampAdapter.RATE;
            if(!same){current=new ArrayList<>();out.add(current);}current.add(l);prev=l;
        }
        List<List<Label>> immutable=new ArrayList<>();for(List<Label> row:out)immutable.add(Collections.unmodifiableList(row));return Collections.unmodifiableList(immutable);
    }
}
