package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

/** Product-only selected transcript read adapter for the existing explicit
 * agent consent panel. No normal host registration, network, raw media or
 * agent credential. Held resources are worker-owned until close. */
final class ProductHebrewShareSource implements SelectedAgentDetailSession.Source {
    /** Actual visible section chosen by the user. This is NOT authorization:
     * the fresh local REOPEN gesture and complete cold product read must pass. */
    static final class Choice {
        final ProductHebrewDetailSession.Offer offer;
        final Result displayed;
        final SelectedAgentDetailSession.Ticket ticket;
        private final AtomicReference<ProductHebrewExecution.Request> bound=new AtomicReference<>();
        Choice(ProductHebrewDetailSession.Offer offer,Result displayed,int explicitSection)throws Exception{
            need(offer!=null&&offer.phase==ProductHebrewDetailSession.Phase.READY&&displayed!=null
                &&offer.scope.meeting.equals(displayed.meeting)&&explicitSection>=0&&explicitSection<displayed.ordered.size());
            this.offer=offer;this.displayed=displayed;
            ticket=new SelectedAgentDetailSession.Ticket(offer.scope.meeting,offer.scope.generation,displayed.key,displayed.ordered.get(explicitSection).id);
        }
        boolean bind(ProductHebrewExecution.Request request){return exact(request)&&bound.compareAndSet(null,request)&&exact(request);}
        void retire(){ticket.retire();ProductHebrewExecution.Request r=bound.get();if(r!=null)r.cancel();}
        boolean exact(ProductHebrewExecution.Request request){
            return request!=null&&request.reopen()&&!request.canceled()&&ticket.current()
                &&ticket.meeting.equals(request.meeting)&&ticket.generation==request.generation
                &&offer.witness.equals(request.witnessSha)&&offer.pack.equals(request.packReceipt);
        }
    }
    /** Qualified product presentation host, in addition to exact worker
     * read lease. No I/O, asynchronous callbacks or fallback authority.
     * Must synchronously retire on owner/source/pack/selection change. */
    interface Pin {
        boolean current(Choice exact,State identityAndPack);
        boolean withCurrent(Choice exact,State identityAndPack,Runnable publication)throws Exception;
    }
    interface Read {Result reopen()throws Exception;}
    interface Close {void close()throws Exception;}
    private final Choice choice;
    private final State state;
    private final ProductLocalAudioWitness original;
    private final ProductHebrewExecution.Request request;
    private final ProductHebrewExecution.Host host;
    private final ProductHebrewExecution.CaptureLease capture;
    private final Pin pin;
    private final Read reader;
    private final Close release;
    private final SelectedTranscriptProjection initial;
    private final String fullDigest;
    private final AtomicBoolean retired=new AtomicBoolean(),closed=new AtomicBoolean();
    ProductHebrewShareSource(Choice choice,State state,ProductLocalAudioWitness original,ProductHebrewExecution.Request request,
                             ProductHebrewExecution.Host host,ProductHebrewExecution.CaptureLease capture,Pin pin,Result exact,
                             Read reader,Close release)throws Exception{
        this.choice=choice;this.state=state;this.original=original;this.request=request;this.host=host;this.capture=capture;this.pin=pin;this.reader=reader;this.release=release;
        need(choice.exact(request)&&state!=null&&state.pack!=null&&request.packReceipt.equals(state.pack.receiptSha)
            &&original!=null&&request.witnessSha.equals(original.witnessSha)&&original.original.meeting.equals(choice.ticket.meeting)
            &&host.worker()&&capture.current()&&pin!=null&&pin.current(choice,state));
        fullDigest=SelectedTranscriptProjection.resultDigest(exact);
        need(fullDigest.equals(SelectedTranscriptProjection.resultDigest(choice.displayed)));
        initial=SelectedTranscriptProjection.fromProductCurrent(exact,state,original,choice.ticket.sourceVersion,choice.ticket.segment);
        need(fast(initial));
    }
    @Override public SelectedTranscriptProjection projection(){return initial;}
    @Override public boolean fast(SelectedTranscriptProjection p){
        if(p!=initial||retired.get()||closed.get())return false;
        try{if(choice.exact(request)&&capture.fast()&&host.stillSelected(request)&&pin.current(choice,state))return true;}
        catch(RuntimeException denied){}
        cancel();return false;
    }
    @Override public boolean recipientCurrent(AgentTranscriptHandoff.Connection recipient){
        return recipient!=null&&state.identity.owner.equals(recipient.owner)&&fast(initial);
    }
    @Override public synchronized boolean current(SelectedTranscriptProjection expected)throws Exception{
        if(expected!=initial||!host.worker()||!fast(expected))return false;
        try{
            Result exact=reader.reopen();boolean ok=fast(expected)&&fullDigest.equals(SelectedTranscriptProjection.resultDigest(exact))
                &&initial.same(SelectedTranscriptProjection.fromProductCurrent(exact,state,original,choice.ticket.sourceVersion,choice.ticket.segment));
            if(!ok)cancel();return ok;
        }catch(Exception|LinkageError denied){cancel();return false;}
    }
    @Override public boolean withCurrent(SelectedTranscriptProjection expected,Runnable publication)throws Exception{
        if(!fast(expected)||publication==null)return false;
        Thread caller=Thread.currentThread();AtomicBoolean open=new AtomicBoolean(true),used=new AtomicBoolean(),performed=new AtomicBoolean();
        try{
            boolean approved=pin.withCurrent(choice,state,()->{
                if(open.get()&&Thread.currentThread()==caller&&used.compareAndSet(false,true)&&fast(expected)){publication.run();performed.set(true);}
            });
            boolean ok=approved&&performed.get()&&fast(expected);if(!ok)cancel();return ok;
        }catch(Exception|LinkageError denied){cancel();return false;}finally{open.set(false);}
    }
    @Override public void cancel(){if(retired.compareAndSet(false,true)){choice.retire();request.cancel();}}
    @Override public synchronized void close()throws Exception{
        need(host.worker());
        if(!closed.compareAndSet(false,true))return;
        try{cancel();}finally{release.close();}
    }
}
