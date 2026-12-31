package com.inpersonmeetkit.app;

import java.io.IOException;
import java.nio.file.*;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.A;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpikeTest.B;

public final class SelectedAgentDetailSessionTest {
    static int checks;
    static void need(boolean ok){checks++;if(!ok)throw new AssertionError("detail_test_"+checks);}
    interface Work {void run()throws Exception;}
    static void rejects(Work w)throws Exception{boolean rejected=false;try{w.run();}catch(Exception expected){rejected=true;}need(rejected);}
    static final class TestSource implements SelectedAgentDetailSession.Source{
        final SelectedTranscriptProjection p;boolean live=true,closed,asyncPin;int full,pins;
        TestSource(SelectedTranscriptProjection p){this.p=p;}
        public SelectedTranscriptProjection projection(){return p;}
        public boolean current(SelectedTranscriptProjection expected){full++;return live&&expected==p;}
        public boolean fast(SelectedTranscriptProjection expected){return live&&expected==p;}
        public boolean withCurrent(SelectedTranscriptProjection expected,Runnable r){if(!fast(expected))return false;pins++;if(asyncPin){new Thread(r).start();return true;}r.run();return fast(expected);}
        public void cancel(){live=false;}
        public void close(){closed=true;live=false;}
    }
    static class Host implements SelectedAgentDetailSession.Host{
        final PairingFixtureBinding paired;final Connection connection;final Path root;private Store store;private Selection s;
        boolean live=true,closed,wrong,asyncGate;Runnable observer;int calls,returns,storeCloses,hostCloses,transportBuilds,gateBuilds; boolean failTransport, nullGate, invalidateOnObserve; Runnable onStore,onTransport,onGate;
        Host(PairingFixtureBinding p,boolean wrong,Path existing)throws Exception{
            paired=p;this.wrong=wrong;connection=wrong?new Connection(p.c.owner,p.c.config,"other-principal","Other recipient"):p.c;
            root=existing==null?Files.createTempDirectory("synthetic-selected-agent-detail-"):existing;
        }
        public Connection recipient(){return connection;}
        public PairingSettingsController.PairingPermit settingsPermit()throws Exception{return paired.controller().confirmedSlotForFreshCheck();}
        public boolean workerCurrent(Selection a,Connection b,PairingSettingsController.PairingPermit permit){return a==s&&b==connection&&live&&permit.current();}
        public boolean fastCurrent(Selection a,Connection b,PairingSettingsController.PairingPermit permit){return a==s&&b==connection&&live;}
        public PublicationGate gate(){gateBuilds++;if(onGate!=null)onGate.run();if(nullGate)return null;return new PublicationGate(){
            public boolean withCurrent(Selection a,Connection b,Runnable r){if(!live||a!=s||b!=connection)return false;if(asyncGate){new Thread(r).start();return true;}r.run();return live;}
            public Registration observeInvalidation(Runnable clear){observer=clear;if(invalidateOnObserve)clear.run();return ()->observer=null;}
        };}
        public DurableStore store(Selection selected,Connection recipient)throws Exception{need(recipient==connection);s=selected;store=new Store(root.toFile());if(onStore!=null)onStore.run();
            return (DurableStore)java.lang.reflect.Proxy.newProxyInstance(DurableStore.class.getClassLoader(),new Class<?>[]{DurableStore.class},(proxy,method,args)->{
                if(method.getName().equals("close"))storeCloses++;
                try{return method.invoke(store,args);}catch(java.lang.reflect.InvocationTargetException e){throw e.getCause();}
            });}
        public Transport transport(Selection selected,Authority auth)throws Exception{transportBuilds++;need(selected==s);if(onTransport!=null)onTransport.run();if(failTransport)throw new IOException("synthetic_transport_failure");return new Transport(){
            public byte[] prepare(JSONObject approved)throws Exception{
                check(s,connection,auth);calls++;need(NativeTimeline.digest(approved).equals(NativeTimeline.digest(envelope(s,connection))));
                return canonicalBytes(identity().put("envelope_digest",NativeTimeline.digest(approved)));
            }
            public byte[] result(JSONObject receipt)throws Exception{
                check(s,connection,auth);returns++;validateReceipt(receipt,s,connection);
                JSONObject o=identity().put("result_id","77777777-7777-4777-8777-777777777777").put("result_revision",1).put("summary","Synthetic selected detail result")
                    .put("entries",new JSONArray().put(new JSONObject().put("kind","question").put("text","Confirm synthetic action").put("transcript_version_digest",s.version))).put("review_required",true);
                o.put("result_digest",NativeTimeline.digest(o));return canonicalBytes(o);
            }
            private JSONObject identity()throws Exception{return new JSONObject().put("owner_id",connection.owner).put("agent_config_id",connection.config).put("agent_principal",connection.principal)
                .put("meeting_id",s.meeting).put("seal_digest",s.seal).put("transcript_version_digest",s.version).put("request_id","66666666-6666-4666-8666-666666666666");}
        };}
        public void retire(){live=false;}
        public void close(){hostCloses++;closed=true;live=false;}
    }
    static PairingFixtureBinding paired()throws Exception{
        PairingFixtureBinding f=new PairingFixtureBinding(new PairingPanelSessionTest.Data());
        f.visible(true);PairingSettingsController controller=f.controller();controller.begin(3600,true);f.acceptAsFixtureAgent();controller.check();controller.confirm(true);return f;
    }
    static SelectedAgentDetailSession.Ticket ticket(SelectedTranscriptProjection p,String id)throws Exception{return new SelectedAgentDetailSession.Ticket(p.meeting,1,p.sourceKey,id);}
    public static void main(String[] args)throws Exception{
        try(LegacyTranscriptWorkerSpikeTest.Case example=new LegacyTranscriptWorkerSpikeTest.Case()){
            LegacyTranscriptWorkerSpike.Result r=example.run();SelectedTranscriptProjection p=SelectedTranscriptProjection.fromCurrent(r,r.key,Collections.singletonList(A));
            TestSource missing=new TestSource(p);SelectedAgentDetailSession.Ticket noHost=ticket(p,A);
            rejects(()->SelectedAgentDetailSession.open(noHost,missing,null));need(missing.closed&&!noHost.current());
            TestSource wrongSegment=new TestSource(p);SelectedAgentDetailSession.Ticket wrong=ticket(p,B);int[] factoryCalls={0};
            rejects(()->SelectedAgentDetailSession.open(wrong,wrongSegment,(s,v)->{factoryCalls[0]++;return null;}));need(factoryCalls[0]==0&&wrongSegment.closed);
            PairingFixtureBinding f=paired();
            TestSource wrongOwner=new TestSource(p);final Host[] bad={null};
            rejects(()->SelectedAgentDetailSession.open(ticket(p,A),wrongOwner,(key,ticket)->bad[0]=new Host(f,true,null)));need(bad[0].closed&&wrongOwner.closed);
            // Partial ownership failures and reentrant cancellation at each local adapter boundary.
            for(int failure=0;failure<5;failure++){
                TestSource partialSource=new TestSource(p);SelectedAgentDetailSession.Ticket partialTicket=ticket(p,A);
                Host partial=new Host(f,false,null);final int mode=failure;
                if(mode==0)partial.failTransport=true;
                if(mode==1)partial.nullGate=true;
                if(mode==2)partial.onStore=partialTicket::retire;
                if(mode==3)partial.onTransport=partialTicket::retire;
                if(mode==4)partial.onGate=partialTicket::retire;
                rejects(()->SelectedAgentDetailSession.open(partialTicket,partialSource,(key,exact)->partial));
                need(partial.storeCloses==1&&partial.hostCloses==1&&partialSource.closed&&!partialTicket.current());
                need(partial.transportBuilds==(mode==2?0:1)&&partial.gateBuilds==(mode==0||mode==2||mode==3?0:1));
                need(partial.calls==0&&partial.returns==0);
                Files.delete(partial.root);
            }
            TestSource source=new TestSource(p);final Host[] good={null};SelectedAgentDetailSession.Ticket t=ticket(p,A);
            SelectedAgentDetailSession scope=SelectedAgentDetailSession.open(t,source,(key,exact)->{need(exact==t&&key.meeting.equals(p.meeting)&&key.version.equals(p.version)&&key.seal.equals(p.seal)&&key.segment.equals(A));return good[0]=new Host(f,false,null);});
            Host h=good[0];need(h.calls==0&&h.returns==0);
            int full=source.full;int[] published={0};
            need(scope.publicationAuthority.current(scope.selected,scope.recipient)&&source.full==full);
            need(scope.gate.withCurrent(scope.selected,scope.recipient,()->published[0]++)&&published[0]==1&&source.full==full&&source.pins==1);
            h.asyncGate=true;need(!scope.gate.withCurrent(scope.selected,scope.recipient,()->published[0]++));h.asyncGate=false;need(published[0]==1);
            source.asyncPin=true;need(!scope.gate.withCurrent(scope.selected,scope.recipient,()->published[0]++));source.asyncPin=false;need(published[0]==1);
            need(!scope.workerAuthority.current(new Selection(p.meeting,p.seal,p.version,p.language,p.text),scope.recipient));
            need(scope.workerAuthority.current(scope.selected,scope.recipient)&&source.full>full);
            JSONObject receipt=send(scope.selected,scope.recipient,Consent.explicit(scope.selected,scope.recipient,true),scope.workerAuthority,scope.transport,scope.store);
            JSONObject result=pull(scope.selected,scope.recipient,receipt,scope.workerAuthority,scope.transport,scope.store);
            need(result!=null&&h.calls==1&&h.returns==1&&result.getString("summary").equals("Synthetic selected detail result"));
            need(Arrays.equals(canonicalBytes(result),canonicalBytes(scope.store.read(scope.selected,scope.recipient,receipt,scope.workerAuthority))));
            scope.retire();need(!t.current()&&!source.live&&scope.reserveDisposal()&&!scope.reserveDisposal());
            scope.closeWorker();scope.closeWorker();need(h.closed&&source.closed&&h.storeCloses==1&&h.hostCloses==1);
            TestSource coldSource=new TestSource(p);final Host[] cold={null};
            SelectedAgentDetailSession reopened=SelectedAgentDetailSession.open(ticket(p,A),coldSource,(key,exact)->cold[0]=new Host(f,false,h.root));
            JSONObject coldReceipt=reopened.store.readReceipt(reopened.selected,reopened.recipient,reopened.workerAuthority);
            JSONObject coldResult=reopened.store.read(reopened.selected,reopened.recipient,coldReceipt,reopened.workerAuthority);
            need(Arrays.equals(canonicalBytes(receipt),canonicalBytes(coldReceipt))&&Arrays.equals(canonicalBytes(result),canonicalBytes(coldResult))&&cold[0].calls==0&&cold[0].returns==0);
            f.controller().disconnect(true);
            need(!reopened.workerAuthority.current(reopened.selected,reopened.recipient));
            cold[0].live=false;need(!reopened.publicationAuthority.current(reopened.selected,reopened.recipient));
            need(!reopened.gate.withCurrent(reopened.selected,reopened.recipient,()->published[0]++)&&published[0]==1);
            reopened.retire();reopened.closeWorker();need(cold[0].closed&&coldSource.closed);
            // Observe an independent host revocation while a scope remains selected.
            PairingFixtureBinding freshPair=paired();TestSource revokedSource=new TestSource(p);final Host[] observed={null};
            SelectedAgentDetailSession revoked=SelectedAgentDetailSession.open(ticket(p,A),revokedSource,(key,exact)->observed[0]=new Host(freshPair,false,null));
            int[] clears={0};Registration registration=revoked.gate.observeInvalidation(()->clears[0]++);
            observed[0].observer.run();need(clears[0]==1&&!revoked.ticket.current()&&!revokedSource.live&&!revoked.publicationAuthority.current(revoked.selected,revoked.recipient));
            registration.close();revoked.closeWorker();revoked.closeWorker();need(observed[0].storeCloses==1&&observed[0].hostCloses==1);
            TestSource attachingSource=new TestSource(p);Host attachingHost=new Host(freshPair,false,null);
            SelectedAgentDetailSession attaching=SelectedAgentDetailSession.open(ticket(p,A),attachingSource,(key,exact)->attachingHost);
            attachingHost.invalidateOnObserve=true;
            int[] attachingClears={0};Registration attachingRegistration=attaching.gate.observeInvalidation(()->attachingClears[0]++);
            need(attachingClears[0]==1&&!attaching.ticket.current()&&!attachingSource.live);
            need(!attaching.gate.withCurrent(attaching.selected,attaching.recipient,()->published[0]++)&&published[0]==1);
            attachingRegistration.close();attaching.closeWorker();attaching.closeWorker();
            need(attachingHost.storeCloses==1&&attachingHost.hostCloses==1&&attachingHost.calls==0&&attachingSource.closed);
            for(Path root:new Path[]{h.root,bad[0].root,observed[0].root,attachingHost.root})try(java.util.stream.Stream<Path> paths=Files.walk(root)){for(Path path:(Iterable<Path>)paths.sorted(Comparator.reverseOrder())::iterator)Files.deleteIfExists(path);}
            TestSource stale=new TestSource(p);SelectedAgentDetailSession.Ticket retired=ticket(p,A);retired.retire();
            rejects(()->SelectedAgentDetailSession.open(retired,stale,(s,v)->{factoryCalls[0]++;return null;}));need(factoryCalls[0]==0&&stale.closed);
        }
        System.out.println("SELECTED_AGENT_DETAIL_SESSION checks="+checks);
    }
}
