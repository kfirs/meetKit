package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;
import static com.inpersonmeetkit.app.ProductHebrewExecutionTest.*;
import static com.inpersonmeetkit.app.ProductHebrewShareSourceTest.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

/** Actual product cold-source fixture + actual #46 route/controller/adapter.
 * Synthetic scripted pairing/transport and existing private host file store. */
public final class SelectedMeetingReviewLabTest {
    static final class Bound implements MeetingAgentSelectedSession.Binding {
        final PairingFixtureBinding pairing;final PairingPanelSessionTest.Data data;
        final Path root;final boolean initiated,stale;
        int opened;boolean wrongHost;boolean available=true;SelectedAgentDetailSessionTest.Host host;
        Bound(PairingFixtureBinding pairing,PairingPanelSessionTest.Data data,Path root,boolean initiated,boolean stale){
            this.pairing=pairing;this.data=data;this.root=root;this.initiated=initiated;this.stale=stale;
        }
        public boolean available(ProductHebrewDetailSession.Scope scope){return available&&pairing.current();}
        public MeetingAgentSelectedSession.RouteOffer route(SelectedAgentDetailSession.SelectionKey key,SelectedAgentDetailSession.Ticket ticket)throws Exception{
            PairingSettingsController.Entry e=PairingSettingsController.decode(data.read("owner"),pairing.c,PairingFixtureBinding.ORIGIN,PairingFixtureBinding.now());
            PairingSettingsController.PairingPermit p=pairing.controller().confirmedSlotForFreshCheck();
            MeetingAgentRecipientRoute.Selection selected=new MeetingAgentRecipientRoute.Selection(pairing.c.owner,key.meeting,key.seal,key.version);
            MeetingAgentRecipientRoute.Recipient r=new MeetingAgentRecipientRoute.Recipient(pairing.c.owner,pairing.c.config,pairing.c.principal,e.slot.id,e.revision);
            MeetingAgentRecipientRoute.Recipient prior=stale?new MeetingAgentRecipientRoute.Recipient(r.owner,r.config,r.principal,r.enrollment,r.revision+1):r;
            MeetingAgentRecipientRoute.Initiation start=initiated?new MeetingAgentRecipientRoute.Initiation(key.meeting,digest('e'),prior):null;
            return new MeetingAgentSelectedSession.RouteOffer(selected,r,initiated?MeetingAgentRecipientRoute.Origin.VERIFIED_AGENT_INITIATED:MeetingAgentRecipientRoute.Origin.ORDINARY,
                start,(s,x,i)->ticket.current()&&s.same(selected)&&x.same(r)&&i==start&&pairing.current()&&p.matchesRoute(r.enrollment,r.revision));
        }
        public SelectedAgentDetailSession.Host open(SelectedAgentDetailSession.SelectionKey key,SelectedAgentDetailSession.Ticket ticket,MeetingAgentRecipientRoute.Preview exact)throws Exception{
            yes(ticket.current()&&exact.current());opened++;
            return host=new SelectedAgentDetailSessionTest.Host(pairing,wrongHost,root);
        }
    }
    static void complete(MeetingAgentReviewController c,MeetingAgentReviewController.Ticket t,MeetingAgentReviewController.Phase phase){
        yes(t!=null&&c.complete(c.execute(t))&&c.view().phase==phase);
    }
    static MeetingAgentSelectedSession open(FHost h,ProductLocalAudioWitness w,String pack,Result local,Bound bound)throws Exception{
        return MeetingAgentSelectedSession.open(new HostLease(h),h.req(Action.REOPEN_LOCAL,w,pack),choose(h,w,pack,local),new Pin(),bound);
    }
    public static void main(String[] args)throws Exception{
        Path base=Files.createTempDirectory("meeting-review-lab-synthetic-");
        Context context=new Context(base.toFile()); F f=new F(1,false);
        try(Jdbc db=new Jdbc(base.resolve("pilot.sqlite"),false)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,true);LocalHebrewPilotAuthorization a=ctrl(core);
            State setup=a.beginSetup(gesture(Action.ENABLE_LOCAL,null));String pack=ProductHebrewSetup.receipt(f.i,PACK,DISTRIBUTION);
            f.p=new Pack(f.i,PACK,pack,MODEL,AAR);a.completeSetup(setup);
            File results=base.resolve("results").toFile();yes(results.mkdir());FHost h=new FHost(context,core,a,f,results);
            ProductLocalAudioWitness w=record(h);Result local=ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,w,pack));
            yes(h.runs==1&&local!=null&&!local.shareable);
            HostLease absent=new HostLease(h);ProductHebrewShareSource.Choice noPair=choose(h,w,pack,local);
            deny(()->MeetingAgentSelectedSession.open(absent,h.req(Action.REOPEN_LOCAL,w,pack),noPair,new Pin(),null));
            yes(absent.closed==1&&!noPair.ticket.current()&&h.runs==1);
            PairingPanelSessionTest.Data data=new PairingPanelSessionTest.Data();PairingFixtureBinding pairing=new PairingFixtureBinding(data);
            pairing.visible(true);PairingSettingsController pair=pairing.controller();pair.begin(3600,true);
            Bound pending=new Bound(pairing,data,Files.createDirectory(base.resolve("pending")),false,false);
            deny(()->open(h,w,pack,local,pending));yes(pending.opened==0&&h.lease.closed);
            pairing.acceptAsFixtureAgent();pair.check();pair.confirm(true);
            Bound stale=new Bound(pairing,data,Files.createDirectory(base.resolve("stale")),true,true);
            deny(()->open(h,w,pack,local,stale));yes(stale.opened==0&&h.lease.closed&&h.runs==1);
            Bound wrong=new Bound(pairing,data,Files.createDirectory(base.resolve("wrong_host")),false,false);
            wrong.wrongHost=true;deny(()->open(h,w,pack,local,wrong));
            yes(wrong.opened==1&&wrong.host.hostCloses==1&&wrong.host.storeCloses==0&&wrong.host.transportBuilds==0&&wrong.host.gateBuilds==0&&wrong.host.calls==0&&wrong.host.returns==0&&h.lease.closed);
            try(java.util.stream.Stream<Path> files=Files.list(wrong.root)){yes(files.count()==0);}
            for(boolean initiated:new boolean[]{false,true}){
                Path root=Files.createDirectory(base.resolve(initiated?"initiated":"manual"));
                Bound binding=new Bound(pairing,data,root,initiated,false);
                MeetingAgentSelectedSession lab=open(h,w,pack,local,binding);
                MeetingAgentReviewController c=lab.controller;
                yes(lab.session.source instanceof ProductHebrewShareSource);
                yes(lab.route.origin==(initiated?MeetingAgentRecipientRoute.Origin.VERIFIED_AGENT_INITIATED:MeetingAgentRecipientRoute.Origin.ORDINARY));
                complete(c,c.load(),MeetingAgentReviewController.Phase.READY);
                yes(c.view().preview.isEmpty()&&binding.host.calls==0&&binding.host.returns==0);
                yes(c.preview()&&c.view().preview.equals(lab.session.selected.text)&&c.view().verifiedPrincipal.equals(pairing.c.principal));
                c.cancelPreview();yes(c.view().preview.isEmpty()&&c.confirm(true)==null&&binding.host.calls==0);
                yes(c.preview()&&c.confirm(false)==null);
                MeetingAgentReviewController.Ticket confirmed=c.confirm(true);
                complete(c,confirmed,MeetingAgentReviewController.Phase.PENDING);
                yes(c.execute(confirmed)==null&&binding.host.calls==1&&binding.host.returns==0);
                complete(c,c.check(),MeetingAgentReviewController.Phase.RESULT);
                yes(c.view().result.contains("Synthetic selected detail result")&&binding.host.returns==1);
                lab.retire();yes(c.view().phase==MeetingAgentReviewController.Phase.RETIRED&&c.view().result.isEmpty());lab.close();
                Bound cold=new Bound(pairing,data,root,initiated,false);
                MeetingAgentSelectedSession reopened=open(h,w,pack,local,cold);
                complete(reopened.controller,reopened.controller.load(),MeetingAgentReviewController.Phase.RESULT);
                yes(reopened.controller.view().result.contains("Synthetic selected detail result")&&cold.host.calls==0&&cold.host.returns==0&&h.runs==1);
                reopened.retire();reopened.close();
                yes(h.lease.closed);
            }
            pair.disconnect(true);
            Bound revoked=new Bound(pairing,data,Files.createDirectory(base.resolve("revoked")),false,false);
            deny(()->open(h,w,pack,local,revoked));yes(revoked.opened==0&&h.lease.closed);
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(base)){for(Path p:(Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator)Files.deleteIfExists(p);}}
        System.out.println("SELECTED_MEETING_REVIEW_LAB synthetic checks="+checks);
    }
}
