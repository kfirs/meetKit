package com.inpersonmeetkit.app;

import java.io.IOException;

/** Shared selected-meeting composition; no default factory, endpoint, or credentials.
 * Uses the exact product cold read, pairing permit, route and review adapter.
 * Caller owns one serial worker and lifecycle authority. */
final class MeetingAgentSelectedSession implements AutoCloseable {
    static final class RouteOffer {
        final MeetingAgentRecipientRoute.Selection selected;
        final MeetingAgentRecipientRoute.Recipient recipient;
        final MeetingAgentRecipientRoute.Origin origin;
        final MeetingAgentRecipientRoute.Initiation initiation;
        final MeetingAgentRecipientRoute.Current authority;
        RouteOffer(MeetingAgentRecipientRoute.Selection selected,MeetingAgentRecipientRoute.Recipient recipient,
                MeetingAgentRecipientRoute.Origin origin,MeetingAgentRecipientRoute.Initiation initiation,
                MeetingAgentRecipientRoute.Current authority){
            this.selected=selected;this.recipient=recipient;this.origin=origin;this.initiation=initiation;this.authority=authority;
        }
    }
    interface Binding {
        /** Current verified pairing/recipient scope. Cheap, no I/O, never infer from a display preference. */
        default boolean available(ProductHebrewDetailSession.Scope scope){return false;}
        /** Worker: exact verified origin, recipient and local pairing revision.
         * Null or stale origin is a hold; never fall back to ordinary. */
        RouteOffer route(SelectedAgentDetailSession.SelectionKey selected,
                                                  SelectedAgentDetailSession.Ticket ticket)throws Exception;
        /** No transmission here. Only create scoped store/transport adapters.
         * Host separately verifies the exact current pairing permit. */
        SelectedAgentDetailSession.Host open(SelectedAgentDetailSession.SelectionKey selected,
                SelectedAgentDetailSession.Ticket ticket,MeetingAgentRecipientRoute.Preview exact)throws Exception;
    }
    /** Verify returned host recipient and exact journal revision before
     * SelectedAgentDetailSession constructs its store/transport or initializes.
     * Freeze the checked permit and connection; no re-selection. */
    private static SelectedAgentDetailSession.Host pinHost(SelectedAgentDetailSession.Host host,
            MeetingAgentRecipientRoute.Preview route,SelectedAgentDetailSession.Ticket ticket)throws Exception{
        boolean ok=false;
        try{
            need(host!=null&&ticket.current()&&route.current());
            AgentTranscriptHandoff.Connection c=host.recipient();
            MeetingAgentRecipientRoute.Recipient r=route.recipient;
            need(c!=null&&c.owner.equals(r.owner)&&c.config.equals(r.config)&&c.principal.equals(r.principal));
            PairingSettingsController.PairingPermit permit=host.settingsPermit();
            need(permit!=null&&permit.matchesRoute(r.enrollment,r.revision)&&host.recipient()==c&&ticket.current()&&route.current());
            SelectedAgentDetailSession.Host pinned=new SelectedAgentDetailSession.Host(){
                private boolean exact(){return ticket.current()&&route.notRetired()&&host.recipient()==c;}
                private void current()throws Exception{need(exact()&&permit.matchesRoute(r.enrollment,r.revision)&&route.current());}
                public AgentTranscriptHandoff.Connection recipient(){return exact()?c:null;}
                public PairingSettingsController.PairingPermit settingsPermit()throws Exception{current();return permit;}
                public boolean workerCurrent(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection x,PairingSettingsController.PairingPermit p)throws Exception{
                    current();return x==c&&p==permit&&host.workerCurrent(s,x,p)&&exact();
                }
                public boolean fastCurrent(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection x,PairingSettingsController.PairingPermit p){return exact()&&x==c&&p==permit&&host.fastCurrent(s,x,p);}
                public AgentTranscriptHandoff.PublicationGate gate(){return host.gate();}
                public AgentTranscriptHandoff.DurableStore store(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Connection x)throws Exception{current();need(x==c);return host.store(s,x);}
                public AgentTranscriptHandoff.Transport transport(AgentTranscriptHandoff.Selection s,AgentTranscriptHandoff.Authority a)throws Exception{current();return host.transport(s,a);}
                public void retire(){host.retire();}
                public void close()throws Exception{host.close();}
            };
            ok=true;return pinned;
        }finally{if(!ok&&host!=null){try{host.retire();}finally{host.close();}}}
    }
    final SelectedAgentDetailSession session;
    final MeetingAgentReviewController controller;
    final MeetingAgentRecipientRoute.Preview route;
    private MeetingAgentSelectedSession(SelectedAgentDetailSession s,MeetingAgentReviewController c,
                                      MeetingAgentRecipientRoute.Preview r){session=s;controller=c;route=r;}
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("selected_agent_review_held");}
    static MeetingAgentSelectedSession open(ProductHebrewDetailSession.HostLease owner,
            ProductHebrewExecution.Request request,ProductHebrewShareSource.Choice choice,
            ProductHebrewShareSource.Pin pin,Binding binding)throws Exception{
        SelectedAgentDetailSession prepared=null;
        final MeetingAgentRecipientRoute.Preview[] exact={null};
        boolean handed=false,success=false;
        try{
            need(owner!=null&&request!=null&&choice!=null&&pin!=null&&binding!=null);
            handed=true; // product helper consumes the owner lease even on failure
            prepared=ProductHebrewExecution.openSelectedAgent(owner,request,choice,pin,(key,ticket)->{
                need(ticket==choice.ticket&&ticket.current()&&exact[0]==null);
                RouteOffer offered=binding.route(key,ticket);
                need(offered!=null&&offered.selected!=null&&key.meeting.equals(offered.selected.meeting)
                    &&key.seal.equals(offered.selected.seal)&&key.version.equals(offered.selected.version)&&ticket.current());
                MeetingAgentRecipientRoute.Preview current=MeetingAgentRecipientRoute.preview(offered.selected,offered.origin,
                    offered.recipient,offered.initiation,offered.authority);
                exact[0]=current;
                need(current.current()&&ticket.current());
                // No factory invocation when origin or selected route is stale.
                return pinHost(binding.open(key,ticket,current),current,ticket);
            });
            MeetingAgentReviewController c=MeetingAgentReviewSessionHost.bind(prepared,exact[0]);
            MeetingAgentSelectedSession ready=new MeetingAgentSelectedSession(prepared,c,exact[0]);
            success=true;return ready;
        }finally{
            if(!success){
                if(exact[0]!=null)exact[0].retire();
                if(prepared!=null)prepared.closeWorker();
                else if(!handed){
                    try{if(choice!=null)choice.retire();if(request!=null)request.cancel();}
                    finally{if(owner!=null)owner.close();}
                }
            }
        }
    }
    /** Owning UI thread. No remote revoke is implied by local retirement. */
    void retire(){controller.retire();}
    /** Serialized worker after UI retirement and outstanding operation drain. */
    @Override public void close()throws Exception{session.closeWorker();}
}
