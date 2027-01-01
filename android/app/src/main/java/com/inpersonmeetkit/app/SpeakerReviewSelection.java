package com.inpersonmeetkit.app;

import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Source-only worker boundary for a future verified selected-detail host.
 * No default host, no model or file access. A cheap UI fence additionally guards publication.
 * Legacy standalone test review is volatile. Production-mode aliases can persist
 * only through an independently verified injected local lease. No forwarding. */
final class SpeakerReviewSelection implements SpeakerReviewWorker.Resource {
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
    /** Normal product adapter contract, worker-only. A null lease means
     * independently verified anonymous review only; no automatic provisioning.
     * Never infer authority from a name, package or visible UI. */
    interface ProductionBinding extends Binding {
        AliasLease openVerifiedAliasLease(Scope exact,SpeakerTimelineSidecar.Timeline verified)throws Exception;
    }
    interface AliasLease extends AutoCloseable {
        PrivateSpeakerAliasCore.Authority authority();
        PrivateSpeakerAliasCore.Store store();
        /** Release the independently owned private DB/worker lease; no UI IO. */
        @Override void close();
    }
    private final boolean production;
    private volatile PrivateSpeakerAliasCore durable;
    private AliasLease aliasLease;
    private boolean opened,cleanupHeld;
    private final Scope scope;private final Binding binding;private final AtomicBoolean retired=new AtomicBoolean();
    private SpeakerReviewPresenter presenter;private String identity;
    private int unknownWords,overlapWords;
    static final class Page {
        final List<SpeakerReviewPresenter.Row> rows;final int unknownWords,overlapWords;
        final Set<SpeakerAliasModel.Key> editable;
        Page(List<SpeakerReviewPresenter.Row> r,int u,int o,Set<SpeakerAliasModel.Key> names){
            rows=r;unknownWords=u;overlapWords=o;editable=Collections.unmodifiableSet(new HashSet<>(names));
        }
    }
    /** Existing standalone fixture/test mode only (volatile names); no normal caller. */
    SpeakerReviewSelection(Scope s,Binding b){this(s,b,b instanceof ProductionBinding);}
    private SpeakerReviewSelection(Scope s,Binding b,boolean production){scope=Objects.requireNonNull(s);binding=b;this.production=production;}
    static SpeakerReviewSelection production(Scope exact,Binding verified){return new SpeakerReviewSelection(exact,verified,true);}

    @Override public boolean available(){return binding!=null&&!retired.get();}
    @Override public void retire(){retired.set(true);PrivateSpeakerAliasCore d=durable;if(d!=null)d.retire();}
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
        if(!explicit||opened||presenter!=null||durable!=null)throw new IllegalStateException("speaker_action");
        try{
            current();SpeakerTimelineSidecar.Timeline t=binding.openExisting(scope);current();exact(t);
            identity=t.identity;
            if(production&&binding instanceof ProductionBinding){
                aliasLease=((ProductionBinding)binding).openVerifiedAliasLease(scope,t);current();
                if(aliasLease!=null){
                    final PrivateSpeakerAliasCore.Authority verified=Objects.requireNonNull(aliasLease.authority());
                    final PrivateSpeakerAliasCore.Store store=Objects.requireNonNull(aliasLease.store());
                    durable=PrivateSpeakerAliasCore.open(scope,t,(selected,timeline)->{
                        current();verified.requireCurrent(selected,timeline);current();
                    },store,true);
                    current();
                }
            }
            if(durable==null)presenter=new SpeakerReviewPresenter(t,this::current);
            opened=true;
            for(List<SpeakerAlignmentPolicy.Label> labels:t.estimatedLabels)for(SpeakerAlignmentPolicy.Label label:labels){
                current();if(label.speaker<0)unknownWords++;if(label.reason==SpeakerAlignmentPolicy.Reason.OVERLAP)overlapWords++;
            }
            return page(0);
        }catch(Exception e){retire();close();throw e;}
    }
    synchronized Page page(int offset)throws Exception{
        try{current();if(!opened)throw new IllegalStateException("speaker_action");
            List<SpeakerReviewPresenter.Row> out=durable!=null?durable.page(offset):presenter.page(identity,offset,this::current);
            Set<SpeakerAliasModel.Key> editable=new HashSet<>();
            for(SpeakerReviewPresenter.Row row:out){
                current();if(durable!=null?durable.canName(row.key):!production)editable.add(row.key);
            }
            current();return new Page(out,unknownWords,overlapWords,editable);
        }catch(Exception e){retire();close();throw e;}
    }
    synchronized Page assign(SpeakerAliasModel.Key key,String name,boolean explicit,int offset)throws Exception{
        try{
            current();if(!opened||!explicit)throw new IllegalStateException("speaker_action");
            if(production){
                if(durable==null||!durable.canName(key))throw new IllegalStateException("speaker_alias_unavailable");
                durable.assign(key,name,true,offset);
            }else presenter.name(identity,key,name,true,this::current);
            return page(offset);
        }catch(Exception e){retire();close();throw e;}
    }
    /** Worker cleanup only. UI first retires atomically and clears visible text. */
    @Override public synchronized void close(){
        retire();if(cleanupHeld)throw new IllegalStateException("speaker_alias_cleanup_held");PrivateSpeakerAliasCore d=durable;durable=null;AliasLease owned=aliasLease;aliasLease=null;
        try{
            try{if(d!=null)d.close();}finally{
                try{if(presenter!=null)presenter.retire();}finally{
                    presenter=null;identity=null;opened=false;unknownWords=overlapWords=0;
                    if(owned!=null)owned.close();
                }
            }
        }catch(RuntimeException|LinkageError failure){cleanupHeld=true;throw failure;}
    }
}
