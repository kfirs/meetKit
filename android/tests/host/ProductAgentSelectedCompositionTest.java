package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;
import static com.inpersonmeetkit.app.ProductHebrewExecutionTest.*;
import static com.inpersonmeetkit.app.ProductHebrewDetailSession.*;
import com.inpersonmeetkit.app.ProductHebrewDetailSession.Phase;
import static com.inpersonmeetkit.app.SelectedMeetingReviewLabTest.complete;

/** Actual normal presenter -> real product cold read -> shared routed review.
 * Synthetic local trust/decoder/recipient transport only, no Android/network. */
public final class ProductAgentSelectedCompositionTest {
    public static void main(String[] args)throws Exception{
        Path base=Files.createTempDirectory("normal-selected-agent-synthetic-");
        Context c=new Context(base.toFile());F f=new F(1,false);
        try(Jdbc db=new Jdbc(base.resolve("pilot.sqlite"),false)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,true);LocalHebrewPilotAuthorization a=ctrl(core);
            LocalHebrewPilotAuthorization.State setup=a.beginSetup(gesture(Action.ENABLE_LOCAL,null));String receipt=ProductHebrewSetup.receipt(f.i,PACK,DISTRIBUTION);
            f.p=new Pack(f.i,PACK,receipt,MODEL,AAR);a.completeSetup(setup);
            File results=base.resolve("results").toFile();yes(results.mkdir());FHost h=new FHost(c,core,a,f,results);
            ProductLocalAudioWitness w=record(h);f.witness=w.witness();
            ProductHebrewDetailSessionTest.Queue work=new ProductHebrewDetailSessionTest.Queue(),ui=new ProductHebrewDetailSessionTest.Queue();
            ProductHebrewDetailSessionTest.BindingFixture b=new ProductHebrewDetailSessionTest.BindingFixture(h,receipt);b.originals.put(w.original.meeting,w);
            ProductHebrewDetailSession.State[] display={null};ProductHebrewDetailSession s=new ProductHebrewDetailSession(b,work,ui,v->display[0]=v);
            s.attach(new Scope(w.original.meeting,2,false));work.one();ui.one();yes(s.action(false));work.one();ui.one();
            yes(display[0].phase==Phase.SAVED&&h.runs==1);
            int taps=b.actions;yes(!s.agentAvailable(null)&&s.beginShare(0,null)==null&&b.actions==taps&&display[0].phase==Phase.SAVED);
            PairingPanelSessionTest.Data data=new PairingPanelSessionTest.Data();PairingFixtureBinding pairing=new PairingFixtureBinding(data);
            pairing.visible(true);PairingSettingsController pair=pairing.controller();pair.begin(3600,true);pairing.acceptAsFixtureAgent();pair.check();pair.confirm(true);
            Path selected=Files.createDirectory(base.resolve("selected"));
            SelectedMeetingReviewLabTest.Bound provider=new SelectedMeetingReviewLabTest.Bound(pairing,data,selected,false,false);
            provider.available=false;yes(s.beginShare(0,provider)==null&&b.actions==taps&&provider.opened==0);
            provider.available=true;ProductHebrewDetailSession.ShareRead canceled=s.beginShare(0,provider);
            yes(canceled!=null&&display[0].phase==Phase.REOPEN_ONLY&&display[0].display==null&&!s.action(true)&&b.actions==taps+1);
            s.detach();yes(canceled.openForPresentation().phase==ProductHebrewDetailSession.OpenPhase.DENIED_NO_RESOURCE);yes(provider.opened==0&&!canceled.current());
            s.attach(new Scope(w.original.meeting,3,false));work.one();ui.one();yes(s.action(true));work.one();ui.one();yes(display[0].phase==Phase.SAVED&&h.runs==1);
            ProductHebrewDetailSession.ShareRead read=s.beginShare(0,provider);yes(read!=null&&read.current()&&display[0].display==null);
            MeetingAgentSelectedSession opened=read.open();yes(opened.session.source instanceof ProductHebrewShareSource&&provider.opened==1&&provider.host.calls==0);
            deny(read::open);MeetingAgentReviewController review=opened.controller;
            complete(review,review.load(),MeetingAgentReviewController.Phase.READY);yes(review.preview());
            review.cancelPreview();yes(review.confirm(true)==null&&provider.host.calls==0);
            yes(review.preview());complete(review,review.confirm(true),MeetingAgentReviewController.Phase.PENDING);
            complete(review,review.check(),MeetingAgentReviewController.Phase.RESULT);yes(provider.host.calls==1&&provider.host.returns==1);
            s.detach();yes(review.view().phase==MeetingAgentReviewController.Phase.RETIRED&&review.view().result.isEmpty());opened.close();yes(h.lease.closed);
            s.attach(new Scope(w.original.meeting,4,false));work.one();ui.one();yes(s.action(true));work.one();ui.one();yes(display[0].phase==Phase.SAVED);
            SelectedMeetingReviewLabTest.Bound cold=new SelectedMeetingReviewLabTest.Bound(pairing,data,selected,false,false);
            ProductHebrewDetailSession.ShareRead exact=s.beginShare(0,cold);MeetingAgentSelectedSession reopened=exact.open();
            complete(reopened.controller,reopened.controller.load(),MeetingAgentReviewController.Phase.RESULT);yes(cold.host.calls==0&&cold.host.returns==0&&h.runs==1);
            cold.available=false;yes(!exact.current()&&reopened.controller.view().phase==MeetingAgentReviewController.Phase.RETIRED&&reopened.controller.view().result.isEmpty());
            s.detach();reopened.close();yes(h.lease.closed);
            // Navigation after worker prepared but before any UI attachment:
            // retirement clears the exact new route without loading or send.
            s.attach(new Scope(w.original.meeting,5,false));work.one();ui.one();yes(s.action(true));work.one();ui.one();
            SelectedMeetingReviewLabTest.Bound pending=new SelectedMeetingReviewLabTest.Bound(pairing,data,Files.createDirectory(base.resolve("unattached")),false,false);
            ProductHebrewDetailSession.ShareRead unattached=s.beginShare(0,pending);MeetingAgentSelectedSession held=unattached.open();
            s.detach();yes(held.controller.load()==null&&held.controller.view().phase==MeetingAgentReviewController.Phase.RETIRED&&pending.host.calls==0&&pending.host.returns==0);
            held.close();yes(h.lease.closed);
            // Actual authorized read, then stale immediately after host lease acquisition.
            s.attach(new Scope(w.original.meeting,6,false));work.one();ui.one();yes(s.action(true));work.one();ui.one();
            ProductHebrewDetailSession.ShareRead staleClose=s.beginShare(0,pending);int before=b.leaseCloses;
            b.invalidateAfterOpen=true;yes(staleClose.openForPresentation().phase==ProductHebrewDetailSession.OpenPhase.DENIED_NO_RESOURCE&&b.leaseCloses==before+1);
            s.detach();b.invalidateAfterOpen=false;
            s.attach(new Scope(w.original.meeting,7,false));work.one();ui.one();yes(s.action(true));work.one();ui.one();
            ProductHebrewDetailSession.ShareRead uncertain=s.beginShare(0,pending);before=b.leaseCloses;
            b.invalidateAfterOpen=true;b.throwLeaseClose=true;
            yes(uncertain.openForPresentation().phase==ProductHebrewDetailSession.OpenPhase.CLEANUP_HELD&&b.leaseCloses==before+1);
            s.detach();b.invalidateAfterOpen=false;b.throwLeaseClose=false;
            // Actual route refusal after a product cold source opens; owner.close
            // throws during rollback. Presentation must hold, never null=>clean.
            s.attach(new Scope(w.original.meeting,8,false));work.one();ui.one();yes(s.action(true));work.one();ui.one();
            SelectedMeetingReviewLabTest.Bound stale=new SelectedMeetingReviewLabTest.Bound(pairing,data,Files.createDirectory(base.resolve("stale_cleanup")),true,true);
            ProductHebrewDetailSession.ShareRead failed=s.beginShare(0,stale);b.throwLeaseClose=true;before=b.leaseCloses;
            yes(failed.openForPresentation().phase==ProductHebrewDetailSession.OpenPhase.CLEANUP_HELD&&stale.opened==0&&b.leaseCloses==before+1);
            s.detach();
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(base)){for(Path p:(Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator)Files.deleteIfExists(p);}}
        System.out.println("NORMAL_SELECTED_AGENT_COMPOSITION synthetic checks="+checks);
    }
}
