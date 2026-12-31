package com.inpersonmeetkit.app;

import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Source-only worker boundary for a future verified selected-detail host.
 * No default host, no model or file access. A cheap UI fence additionally guards publication.
 * Never persist or forward aliases or previews. */
final class SpeakerReviewSelection {
    static final class Scope {
        final String owner,installation,meeting,seal,version;final long generation,epoch;
        Scope(String o,String i,String m,long e,String s,String v,long g){
            if(!SpeakerTimelineSidecar.id(o)||!SpeakerTimelineSidecar.id(i)||!SpeakerTimelineSidecar.id(m)||!SpeakerTimelineSidecar.digest(s)||!SpeakerTimelineSidecar.digest(v)||g<=0||e<=0)throw new IllegalArgumentException("speaker_scope");
            owner=o;installation=i;meeting=m;epoch=e;seal=s;version=v;generation=g;
        }
    }
    interface Binding {
        /** Independently verified exact selected owner, meeting, seal/version and generation.
         * Must be worker-only. Unknown is not current. No arbitrary URI or model. */
        boolean current(Scope scope)throws Exception;
        /** Reopen existing independently verified sidecar only; never infer or install. */
        SpeakerTimelineSidecar.Timeline openExisting(Scope scope)throws Exception;
    }
    private final Scope scope;private final Binding binding;private final AtomicBoolean retired=new AtomicBoolean();
    private SpeakerReviewPresenter presenter;private String identity;
    private int unknownWords,overlapWords;
    static final class Page {
        final List<SpeakerReviewPresenter.Row> rows;final int unknownWords,overlapWords;
        Page(List<SpeakerReviewPresenter.Row> r,int u,int o){rows=r;unknownWords=u;overlapWords=o;}
    }
    SpeakerReviewSelection(Scope s,Binding b){scope=Objects.requireNonNull(s);binding=b;}
    boolean available(){return binding!=null&&!retired.get();}
    void retire(){retired.set(true);}
    private void current()throws Exception{
        if(!available()||!binding.current(scope)||retired.get())throw new IllegalStateException("speaker_scope");
    }
    private void exact(SpeakerTimelineSidecar.Timeline t){
        if(t==null||!t.expected.owner.equals(scope.owner)||!t.expected.meeting.equals(scope.meeting)
            ||!t.expected.installation.equals(scope.installation)||t.expected.epoch!=scope.epoch
            ||!t.expected.witness.equals(scope.seal)||!t.expected.textResult.equals(scope.version))
            throw new IllegalStateException("speaker_scope");
    }
    synchronized Page open(boolean explicit)throws Exception{
        if(!explicit||presenter!=null)throw new IllegalStateException("speaker_action");
        try{
            current();SpeakerTimelineSidecar.Timeline t=binding.openExisting(scope);current();exact(t);
            presenter=new SpeakerReviewPresenter(t,this::current);identity=t.identity;
            for(List<SpeakerAlignmentPolicy.Label> labels:t.estimatedLabels)for(SpeakerAlignmentPolicy.Label label:labels){
                current();if(label.speaker<0)unknownWords++;if(label.reason==SpeakerAlignmentPolicy.Reason.OVERLAP)overlapWords++;
            }
            return page(0);
        }catch(Exception e){retire();close();throw e;}
    }
    synchronized Page page(int offset)throws Exception{
        try{current();if(presenter==null)throw new IllegalStateException("speaker_action");
            List<SpeakerReviewPresenter.Row> out=presenter.page(identity,offset,this::current);current();return new Page(out,unknownWords,overlapWords);
        }catch(Exception e){retire();close();throw e;}
    }
    synchronized Page assign(SpeakerAliasModel.Key key,String name,boolean explicit,int offset)throws Exception{
        try{
            current();if(presenter==null||!explicit)throw new IllegalStateException("speaker_action");
            presenter.name(identity,key,name,true,this::current);return page(offset);
        }catch(Exception e){retire();close();throw e;}
    }
    /** Worker cleanup only. UI first retires atomically and clears visible text. */
    synchronized void close(){retire();if(presenter!=null)presenter.retire();presenter=null;identity=null;unknownWords=overlapWords=0;}
}
