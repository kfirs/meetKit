package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import org.json.JSONObject;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;
import static com.inpersonmeetkit.app.ProductHebrewExecutionTest.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

public final class ProductHebrewShareSourceTest {
    static final class HostLease implements ProductHebrewDetailSession.HostLease {
        final FHost h;int closed;
        HostLease(FHost h){this.h=h;}
        public ProductHebrewExecution.Host host(){return h;}
        public void close(){closed++;}
    }
    static final class Pin implements ProductHebrewShareSource.Pin {
        boolean live=true,async;
        public boolean current(ProductHebrewShareSource.Choice c,State state){return live&&c.ticket.current();}
        public boolean withCurrent(ProductHebrewShareSource.Choice c,State state,Runnable r){
            if(!current(c,state))return false;if(async){new Thread(r).start();return true;}r.run();return current(c,state);
        }
    }
    static ProductHebrewShareSource.Choice choose(FHost h,ProductLocalAudioWitness w,String pack,Result r)throws Exception{
        ProductHebrewDetailSession.Scope scope=new ProductHebrewDetailSession.Scope(w.original.meeting,h.generation,false);
        return new ProductHebrewShareSource.Choice(new ProductHebrewDetailSession.Offer(scope,ProductHebrewDetailSession.Phase.READY,w.witnessSha,pack),r,0);
    }
    public static void main(String[] args)throws Exception{
        Path base=Files.createTempDirectory("product-share-synthetic-");
        Context context=new Context(base.toFile());F f=new F(1,false);
        try(Jdbc db=new Jdbc(base.resolve("pilot.sqlite"),false)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,true);LocalHebrewPilotAuthorization a=ctrl(core);
            State setup=a.beginSetup(gesture(Action.ENABLE_LOCAL,null));String pack=ProductHebrewSetup.receipt(f.i,PACK,DISTRIBUTION);
            f.p=new Pack(f.i,PACK,pack,MODEL,AAR);a.completeSetup(setup);
            File results=base.resolve("results").toFile();yes(results.mkdir());FHost h=new FHost(context,core,a,f,results);
            ProductLocalAudioWitness w=record(h);Result local=ProductHebrewExecution.run(h,h.req(Action.TRANSCRIBE_LOCAL,w,pack));
            yes(local!=null&&!local.shareable&&h.runs==1);
            ProductHebrewShareSource.Choice wrong=choose(h,w,pack,local);HostLease denied=new HostLease(h);
            deny(()->ProductHebrewExecution.openSelectedRead(denied,h.req(Action.TRANSCRIBE_LOCAL,w,pack),wrong,new Pin()));
            yes(denied.closed==1&&h.runs==1&&!wrong.ticket.current());
            ProductHebrewShareSource.Choice pinChoice=choose(h,w,pack,local);HostLease pinLease=new HostLease(h);Pin pin=new Pin();
            ProductHebrewShareSource selected=ProductHebrewExecution.openSelectedRead(pinLease,h.req(Action.REOPEN_LOCAL,w,pack),pinChoice,pin);
            SelectedTranscriptProjection projection=selected.projection();yes(h.runs==1&&!h.lease.closed&&selected.current(projection));
            yes(!projection.version.equals(SelectedTranscriptProjection.fromCurrent(local,local.key,projection.segmentIds).version));
            yes(!selected.recipientCurrent(new AgentTranscriptHandoff.Connection("99999999-9999-4999-8999-999999999999",PACK,"different","Different")));
            int[] touches={0};yes(selected.withCurrent(projection,()->touches[0]++)&&touches[0]==1);
            pin.async=true;yes(!selected.withCurrent(projection,()->touches[0]++)&&touches[0]==1);
            selected.close();selected.close();yes(pinLease.closed==1&&h.lease.closed&&!pinChoice.ticket.current());
            // A stale displayed result with an otherwise identical source key
            // may not substitute text for the actual cold immutable result.
            List<VerifiedAudioCompletionSpike.Closed> proofRows=new ArrayList<>();List<LegacyTranscriptSelectionSpike.Audio> audio=new ArrayList<>();
            for(LegacyAudioCompletionWriter.Closed row:w.ordered){
                VerifiedAudioCompletionSpike.Closed close=VerifiedAudioCompletionSpike.afterValidatedClose(row.id,row.name,row.sha,row.bytes,row.frames,row.rate,row.channels,true,true,true);
                proofRows.add(close);audio.add(new LegacyTranscriptSelectionSpike.Audio(row.id,row.name,row.sha,row.bytes).withVerifiedClose(close));
            }
            LegacyTranscriptSelectionSpike.Permit permit=new LegacyTranscriptSelectionSpike.Permit(w.original.installation,w.original.meeting,"he",1,true,true,true,true);
            LegacyTranscriptSelectionSpike.Selection fakeSelection=new LegacyTranscriptSelectionSpike.Selection(permit,w.manifestSha,audio,
                VerifiedAudioCompletionSpike.atNormalFinish(w.original.installation,w.original.meeting,proofRows,true,true,true,true),false);
            yes(fakeSelection.key.equals(local.key));
            Segment row=local.ordered.get(0);Result changedText=new Result(fakeSelection,Collections.singletonList(new Segment(row.id,row.sourceFrames,row.rate,row.channels,row.frames,"altered synthetic text")),local.frames);
            // Three valid-sized sections collectively exceed 64 KiB. The
            // complete local text remains visible; whole selection is denied,
            // one deliberately selected section is unchanged, not clipped.
            String longHebrew=String.join("",Collections.nCopies(12000,"א"));
            List<Segment> longRows=new ArrayList<>();List<String> longIds=new ArrayList<>();
            for(int n=0;n<3;n++){String sid=UUID.randomUUID().toString();longIds.add(sid);longRows.add(new Segment(sid,1,16000,1,1,longHebrew));}
            Result oversized=new Result(fakeSelection,longRows,3);
            ProductHebrewDetailSession.Offer oversizedOffer=new ProductHebrewDetailSession.Offer(new ProductHebrewDetailSession.Scope(w.original.meeting,h.generation,false),ProductHebrewDetailSession.Phase.READY,w.witnessSha,pack);
            ProductHebrewDetailSession.Display oversizeDisplay=ProductHebrewDetailSession.Display.verified(oversizedOffer,oversized);
            yes(oversizeDisplay.wholeShareHeld&&oversizeDisplay.sections.size()==3&&oversizeDisplay.sections.get(2).equals(longHebrew));
            deny(()->SelectedTranscriptProjection.fromCurrent(oversized,oversized.key,longIds));
            yes(SelectedTranscriptProjection.fromCurrent(oversized,oversized.key,Collections.singletonList(longIds.get(1))).text.equals(longHebrew));
            ProductHebrewShareSource.Choice staleDisplay=choose(h,w,pack,changedText);HostLease staleLease=new HostLease(h);
            deny(()->ProductHebrewExecution.openSelectedRead(staleLease,h.req(Action.REOPEN_LOCAL,w,pack),staleDisplay,new Pin()));
            yes(staleLease.closed==1&&h.lease.closed&&!staleDisplay.ticket.current());
            ProductHebrewShareSource.Choice lostPack=choose(h,w,pack,local);HostLease lostLease=new HostLease(h);
            ProductHebrewShareSource lost=ProductHebrewExecution.openSelectedRead(lostLease,h.req(Action.REOPEN_LOCAL,w,pack),lostPack,new Pin());
            h.packValid=false;yes(!lost.current(lost.projection()));h.packValid=true;yes(!lost.fast(lost.projection()));
            lost.close();yes(lostLease.closed==1&&h.lease.closed);
            // Same durable result through actual existing consent/receipt/result
            // protocol and cold reread, with no native inference or dispatch on attach.
            PairingFixtureBinding pairing=SelectedAgentDetailSessionTest.paired();
            ProductHebrewShareSource.Choice cancelChoice=choose(h,w,pack,local);HostLease cancelLease=new HostLease(h);Pin cancelPin=new Pin();
            Path canceledRoot=Files.createDirectory(base.resolve("cancel-agent"));
            SelectedAgentDetailSessionTest.Host cancelAgent=new SelectedAgentDetailSessionTest.Host(pairing,false,canceledRoot);
            SelectedAgentDetailSession canceled=ProductHebrewExecution.openSelectedAgent(cancelLease,h.req(Action.REOPEN_LOCAL,w,pack),cancelChoice,cancelPin,(key,t)->cancelAgent);
            AgentTranscriptHandoff.Consent consent=AgentTranscriptHandoff.Consent.explicit(canceled.selected,canceled.recipient,true);
            cancelPin.live=false;yes(!canceled.publicationAuthority.current(canceled.selected,canceled.recipient));cancelPin.live=true;
            deny(()->AgentTranscriptHandoff.send(canceled.selected,canceled.recipient,consent,canceled.workerAuthority,canceled.transport,canceled.store));
            yes(cancelAgent.calls==0&&cancelAgent.returns==0&&!cancelChoice.ticket.current());canceled.closeWorker();yes(cancelLease.closed==1&&h.lease.closed);
            Path agentRoot=Files.createDirectory(base.resolve("agent"));
            ProductHebrewShareSource.Choice sendChoice=choose(h,w,pack,local);HostLease sendLease=new HostLease(h);
            SelectedAgentDetailSessionTest.Host agent=new SelectedAgentDetailSessionTest.Host(pairing,false,agentRoot);
            SelectedAgentDetailSession scope=ProductHebrewExecution.openSelectedAgent(sendLease,h.req(Action.REOPEN_LOCAL,w,pack),sendChoice,new Pin(),(key,t)->agent);
            yes(scope.projection.same(projection)&&h.runs==1&&agent.calls==0&&agent.returns==0&&!h.lease.closed);
            // A second product processing admission cannot start while the
            // selected handoff still owns the capture-priority flight.
            deny(()->ProductHebrewExecution.run(h,h.req(Action.REOPEN_LOCAL,w,pack)));
            yes(!h.lease.closed&&scope.workerAuthority.current(scope.selected,scope.recipient));
            JSONObject receipt=AgentTranscriptHandoff.send(scope.selected,scope.recipient,AgentTranscriptHandoff.Consent.explicit(scope.selected,scope.recipient,true),scope.workerAuthority,scope.transport,scope.store);
            JSONObject insight=AgentTranscriptHandoff.pull(scope.selected,scope.recipient,receipt,scope.workerAuthority,scope.transport,scope.store);
            yes(insight!=null&&agent.calls==1&&agent.returns==1&&"Synthetic selected detail result".equals(insight.getString("summary")));
            scope.closeWorker();scope.closeWorker();yes(sendLease.closed==1&&h.lease.closed&&agent.storeCloses==1);
            ProductHebrewShareSource.Choice coldChoice=choose(h,w,pack,local);HostLease coldLease=new HostLease(h);
            SelectedAgentDetailSessionTest.Host cold=new SelectedAgentDetailSessionTest.Host(pairing,false,agentRoot);
            SelectedAgentDetailSession reopened=ProductHebrewExecution.openSelectedAgent(coldLease,h.req(Action.REOPEN_LOCAL,w,pack),coldChoice,new Pin(),(key,t)->cold);
            JSONObject exact=reopened.store.readReceipt(reopened.selected,reopened.recipient,reopened.workerAuthority);
            JSONObject saved=reopened.store.read(reopened.selected,reopened.recipient,exact,reopened.workerAuthority);
            yes(Arrays.equals(AgentTranscriptHandoff.canonicalBytes(receipt),AgentTranscriptHandoff.canonicalBytes(exact))&&Arrays.equals(AgentTranscriptHandoff.canonicalBytes(insight),AgentTranscriptHandoff.canonicalBytes(saved))&&cold.calls==0&&cold.returns==0&&h.runs==1);
            pairing.controller().disconnect(true);yes(!reopened.workerAuthority.current(reopened.selected,reopened.recipient));
            reopened.closeWorker();yes(h.lease.closed&&coldLease.closed==1);
            // Current durable media mutation denies sharing before another transport call.
            ProductHebrewShareSource.Choice changedChoice=choose(h,w,pack,local);HostLease changedLease=new HostLease(h);
            ProductHebrewShareSource changing=ProductHebrewExecution.openSelectedRead(changedLease,h.req(Action.REOPEN_LOCAL,w,pack),changedChoice,new Pin());
            JSONObject changed=MeetingStore.load(context,w.original.meeting);changed.put("title","synthetic changed exact source");MeetingStore.save(context,changed);
            yes(!changing.current(changing.projection())&&!changing.fast(changing.projection()));
            changing.close();yes(changedLease.closed==1&&h.lease.closed&&h.runs==1);
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(base)){for(Path p:(Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator)Files.deleteIfExists(p);}}
        System.out.println("PRODUCT_HEBREW_SELECTED_SHARE checks="+checks+" actual host SQLite writer, cold product result and synthetic agent receipt/return only");
    }
}
