package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Exact selected-detail admission and retirement. Does not authenticate an
 * account, select a provider, construct credentials, or mount a service. */
final class SelectedAgentDetailSession {
    /** One deliberate selected segment/version and current detail generation. */
    static final class Ticket {
        final String meeting,sourceVersion,segment;final long generation;
        private final AtomicBoolean retired=new AtomicBoolean();
        Ticket(String meeting,long generation,String sourceVersion,String segment)throws Exception{
            need(LegacyTranscriptSelectionSpike.id(meeting)&&generation>0&&sourceVersion!=null&&sourceVersion.matches("[a-f0-9]{64}")&&LegacyTranscriptSelectionSpike.id(segment));
            this.meeting=meeting;this.generation=generation;this.sourceVersion=sourceVersion;this.segment=segment;
        }
        boolean current(){return !retired.get();}
        void retire(){retired.set(true);}
        boolean matches(SelectedTranscriptProjection p){return p!=null&&meeting.equals(p.meeting)&&sourceVersion.equals(p.sourceKey)&&p.segmentIds.equals(Collections.singletonList(segment));}
    }
    /** The normal adapter is exactly the existing current verified HeldRead.
     * Full source revalidation is worker only; fast pin has no byte hashing. */
    interface Source extends AutoCloseable {
        SelectedTranscriptProjection projection();
        boolean current(SelectedTranscriptProjection expected)throws Exception;
        boolean fast(SelectedTranscriptProjection expected);
        boolean withCurrent(SelectedTranscriptProjection expected,Runnable publication)throws Exception;
        /** Product adapter binds the exact current verified local owner to the paired recipient owner. */
        default boolean recipientCurrent(Connection recipient){return true;}
        void cancel();
        @Override void close()throws Exception;
    }
    /** Metadata only; the verified selected text remains within the held
     * source/session until the trusted local transport is built. */
    static final class SelectionKey {
        final String meeting,seal,version,language,sourceVersion,segment;
        private SelectionKey(SelectedTranscriptProjection p,Ticket t){
            meeting=p.meeting;seal=p.seal;version=p.version;language=p.language;sourceVersion=p.sourceKey;segment=t.segment;
        }
    }
    interface Factory {
        /** Worker only. The host must use the verified owner and exact active
         * Settings journal/recipient, not the app's display preferences. It may
         * not transfer selected content here; only prepare an authorized lease. */
        Host open(SelectionKey selected,Ticket ticket)throws Exception;
    }
    interface Host extends AutoCloseable {
        Connection recipient();
        PairingSettingsController.PairingPermit settingsPermit()throws Exception;
        /** Fresh actual owner/recipient/expiry/revoke and exact pairing journal
         * check. I/O allowed only on worker; no default authority. */
        boolean workerCurrent(Selection selected,Connection recipient,PairingSettingsController.PairingPermit permit)throws Exception;
        /** Synchronous cheap lease check, same active revision/recipient. Must
         * fail on any observed authority, account, pairing, or scope change. */
        boolean fastCurrent(Selection selected,Connection recipient,PairingSettingsController.PairingPermit permit);
        PublicationGate gate();
        /** Construct local adapters only; no request or transcript disclosure before explicit consent.
         * A non-null returned store transfers exclusive close ownership to the session immediately;
         * host.close must not close it. If store construction itself throws, host owns its cleanup. */
        DurableStore store(Selection selected,Connection recipient)throws Exception;
        Transport transport(Selection selected,Authority exact)throws Exception;
        /** Synchronously revoke all dispatch/presentation leases; no blocking I/O. */
        void retire();
        @Override void close()throws Exception;
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("selected_agent_detail_unavailable");}
    private static boolean same(Connection a,Connection b){
        return a!=null&&b!=null&&a.owner.equals(b.owner)&&a.config.equals(b.config)&&a.principal.equals(b.principal)&&a.label.equals(b.label);
    }
    final Ticket ticket;final Source source;final SelectedTranscriptProjection projection;final Selection selected;
    final Host host;final Connection recipient;final PairingSettingsController.PairingPermit permit;
    final DurableStore store;final Transport transport;final Authority workerAuthority,publicationAuthority;final PublicationGate gate;
    private final AtomicBoolean retired=new AtomicBoolean(),closed=new AtomicBoolean(),disposalQueued=new AtomicBoolean();
    private SelectedAgentDetailSession(Ticket ticket,Source source,SelectedTranscriptProjection p,Selection s,Host host,Connection c,PairingSettingsController.PairingPermit permit)throws Exception{
        this.ticket=ticket;this.source=source;projection=p;selected=s;this.host=host;recipient=c;this.permit=permit;
        workerAuthority=(a,b)->a==selected&&b==recipient&&currentWorker();
        publicationAuthority=(a,b)->a==selected&&b==recipient&&currentFast();
        store=Objects.requireNonNull(host.store(selected,recipient));
        boolean constructed=false;
        try{
            need(ticket.current());
            transport=Objects.requireNonNull(host.transport(selected,workerAuthority));
            need(ticket.current());
            final PublicationGate hostGate=Objects.requireNonNull(host.gate());
            need(ticket.current());
            gate=new PublicationGate(){
                public boolean withCurrent(Selection a,Connection b,Runnable publication)throws Exception{
                    if(a!=selected||b!=recipient||!currentFast())return false;
                    final Thread caller=Thread.currentThread();final boolean[] open={true},used={false},pinned={false};
                    try{
                        boolean admitted=hostGate.withCurrent(a,b,()->{
                            if(!open[0]||used[0]||Thread.currentThread()!=caller||!currentFast())return;
                            used[0]=true;
                            try{
                                final boolean[] innerOpen={true},performed={false};
                                boolean sourceAdmitted;
                                try{sourceAdmitted=source.withCurrent(projection,()->{
                                    if(!open[0]||!innerOpen[0]||performed[0]||Thread.currentThread()!=caller||!currentFast())return;
                                    performed[0]=true;publication.run();
                                });}finally{innerOpen[0]=false;}
                                pinned[0]=sourceAdmitted&&performed[0];
                            }catch(Exception held){pinned[0]=false;}
                        });
                        return admitted&&used[0]&&pinned[0]&&currentFast();
                    }finally{open[0]=false;}
                }
                public Registration observeInvalidation(Runnable clear)throws Exception{
                    if(!currentFast())throw new IOException("selected_agent_detail_unavailable");
                    return hostGate.observeInvalidation(()->{try{retire();}finally{clear.run();}});
                }
            };
            constructed=true;
        }finally{
            // The outer open() has not received this session if construction failed.
            if(!constructed){ticket.retire();store.close();}
        }
    }
    /** Worker only; dispose source even when no host or invalid host/permit.
     * No per-send consent is created here and no selected text is sent. */
    static SelectedAgentDetailSession open(Ticket ticket,Source source,Factory factory)throws Exception{
        Host host=null;SelectedAgentDetailSession session=null;boolean success=false;
        try{
            need(ticket!=null&&source!=null&&factory!=null&&ticket.current());
            SelectedTranscriptProjection p=source.projection();need(ticket.matches(p)&&source.current(p)&&ticket.current());
            Selection s=new Selection(p.meeting,p.seal,p.version,p.language,p.text);
            host=factory.open(new SelectionKey(p,ticket),ticket);need(host!=null&&ticket.current());
            Connection c=host.recipient();PairingSettingsController.PairingPermit permit=host.settingsPermit();
            need(c!=null&&permit!=null&&permit.current()&&same(c,permit.slot().connection)&&source.recipientCurrent(c)&&ticket.current());
            session=new SelectedAgentDetailSession(ticket,source,p,s,host,c,permit);
            need(session.currentWorker());session.store.initialize();need(session.currentWorker());success=true;return session;
        }finally{
            if(!success){
                if(session!=null){try{session.retire();}finally{session.closeWorker();}}
                else {if(ticket!=null)ticket.retire();try{if(host!=null){try{host.retire();}finally{host.close();}}}finally{if(source!=null){try{source.cancel();}finally{source.close();}}}}
            }
        }
    }
    private boolean currentFast(){
        return !retired.get()&&ticket.current()&&ticket.matches(projection)&&source.fast(projection)&&source.recipientCurrent(recipient)&&host.recipient()==recipient&&host.fastCurrent(selected,recipient,permit);
    }
    private boolean currentWorker()throws Exception{
        return currentFast()&&source.current(projection)&&permit.current()&&same(recipient,permit.slot().connection)&&host.workerCurrent(selected,recipient,permit)&&currentFast();
    }
    /** Synchronous retirement; close resources later on the same serialized
     * worker so an already-running immutable store call can drain. */
    void retire(){
        if(retired.compareAndSet(false,true)){
            ticket.retire();try{source.cancel();}finally{host.retire();}
        }
    }
    boolean reserveDisposal(){return disposalQueued.compareAndSet(false,true);}
    void closeWorker()throws Exception{
        if(!closed.compareAndSet(false,true))return;
        try{retire();}finally{try{store.close();}finally{try{host.close();}finally{source.close();}}}
    }
}
