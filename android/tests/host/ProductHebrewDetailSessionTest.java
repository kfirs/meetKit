package com.inpersonmeetkit.app;

import android.content.Context;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.Executor;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotSqliteCoreTest.*;
import static com.inpersonmeetkit.app.ProductHebrewExecutionTest.*;
import static com.inpersonmeetkit.app.ProductHebrewDetailSession.*;
import com.inpersonmeetkit.app.ProductHebrewDetailSession.Phase;

public final class ProductHebrewDetailSessionTest {
    static final class Queue implements Executor {
        final ArrayDeque<Runnable> q=new ArrayDeque<>();
        public void execute(Runnable r){q.add(r);}
        void one(){yes(!q.isEmpty());q.remove().run();}
        boolean empty(){return q.isEmpty();}
    }
    static final class BindingFixture implements Binding {
        final FHost host;final String pack;final Map<String,ProductLocalAudioWitness> originals=new HashMap<>();
        Scope current;Runnable retire;Offer issued;ProductHebrewExecution.Request latest;int checks,actions,opens;
        Action wrongAction;Phase blocked;boolean denyPublish;boolean invalidateAfterOpen,throwLeaseClose;int leaseCloses;
        BindingFixture(FHost host,String pack){this.host=host;this.pack=pack;}
        public void attach(Scope exact,Runnable invalidated){current=exact;retire=invalidated;host.generation=exact.generation;host.selected=true;}
        public void retire(Scope exact){if(current==exact){current=null;host.selected=false;issued=null;}}
        public boolean current(Scope exact){return current==exact&&host.selected;}
        public Offer inspect(Scope exact)throws Exception{
            need(current(exact));checks++;
            if(blocked!=null)return issued=new Offer(exact,blocked,null,null);
            ProductLocalAudioWitness w=originals.get(exact.meeting);need(w!=null);
            return issued=new Offer(exact,Phase.READY,w.witnessSha,pack);
        }
        public ProductHebrewExecution.Request authorizeTap(Offer exact,Action action)throws Exception{
            need(current(exact.scope)&&issued==exact);actions++;
            return latest=host.req(wrongAction==null?action:wrongAction,originals.get(exact.scope.meeting),pack);
        }
        public HostLease openOnWorker(Offer exact,ProductHebrewExecution.Request request)throws Exception{
            need(current(exact.scope)&&exact==issued&&latest==request);opens++;
            if(invalidateAfterOpen)host.selected=false;
            return new HostLease(){public ProductHebrewExecution.Host host(){return host;}public void close()throws Exception{leaseCloses++;if(throwLeaseClose)throw new java.io.IOException("synthetic lease close unknown");}};
        }
        public boolean publishCurrent(Offer exact,ProductHebrewExecution.Request request,LegacyTranscriptWorkerSpike.Result result,Runnable publication){
            if(denyPublish||!current(exact.scope)||exact!=issued||request!=null&&latest!=request)return false;
            if(result!=null&&!result.meeting.equals(exact.scope.meeting))return false;
            publication.run();return true;
        }
        public boolean shareCurrent(Offer exact,ProductHebrewExecution.Request request){return !denyPublish&&current(exact.scope)&&exact==issued&&latest==request&&request.reopen()&&!request.canceled();}
        public boolean publishShareCurrent(Offer exact,ProductHebrewExecution.Request request,Runnable publication){if(!shareCurrent(exact,request))return false;publication.run();return shareCurrent(exact,request);}
        void revoke(){host.selected=false;retire.run();}
    }
    public static void main(String[] args)throws Exception{
        Queue w=new Queue(),u=new Queue();ProductHebrewDetailSession.State[] state={null};
        ProductHebrewDetailSession disabled=new ProductHebrewDetailSession(null,w,u,s->state[0]=s);
        disabled.attach(new Scope("11111111-1111-4111-8111-111111111111",1,false));
        yes(state[0].phase==Phase.UNAVAILABLE&&!state[0].canStart()&&!disabled.action(false)&&w.empty());
        disabled.detach();yes(state[0].display==null);
        Path base=Files.createTempDirectory("detail-presenter-synthetic-");Context c=new Context(base.toFile());F f=new F(1,false);
        try(Jdbc db=new Jdbc(base.resolve("pilot.sqlite"),false)){
            LocalHebrewPilotSqliteCore core=core(db,f,f.i,true);LocalHebrewPilotAuthorization a=ctrl(core);
            LocalHebrewPilotAuthorization.State ticket=a.beginSetup(gesture(Action.ENABLE_LOCAL,null));
            String receipt=ProductHebrewSetup.receipt(f.i,PACK,DISTRIBUTION);f.p=new Pack(f.i,PACK,receipt,MODEL,AAR);a.completeSetup(ticket);
            File results=base.resolve("results").toFile();yes(results.mkdir());FHost h=new FHost(c,core,a,f,results);
            ProductLocalAudioWitness first=record(h),second=record(h);
            BindingFixture b=new BindingFixture(h,receipt);b.originals.put(first.original.meeting,first);b.originals.put(second.original.meeting,second);
            ProductHebrewDetailSession s=new ProductHebrewDetailSession(b,w,u,v->state[0]=v);
            Scope recovery=new Scope(first.original.meeting,1,true);s.attach(recovery);yes(state[0].phase==Phase.RECOVERY&&w.empty()&&!s.action(false));
            Scope one=new Scope(first.original.meeting,2,false);s.attach(one);yes(state[0].phase==Phase.CHECKING&&b.actions==0&&h.runs==0);w.one();u.one();yes(state[0].phase==Phase.READY);
            // No implicit reopen; deliberate reopen observes actual absence.
            f.witness=first.witness();yes(s.action(true));w.one();u.one();yes(state[0].phase==Phase.EMPTY&&h.runs==0);
            // Wrong-action token cannot dispatch. Recheck an explicit reopen.
            b.wrongAction=Action.REOPEN_LOCAL;yes(!s.action(false)&&w.empty()&&state[0].phase==Phase.REOPEN_ONLY);b.wrongAction=null;
            yes(s.action(true));w.one();u.one();yes(state[0].phase==Phase.EMPTY);
            yes(s.action(false)&&!s.action(false));s.cancel();yes(state[0].phase==Phase.STOPPING);w.one();u.one();yes(state[0].phase==Phase.REOPEN_ONLY&&h.runs==0&&state[0].display==null);
            yes(s.action(true));w.one();u.one();yes(state[0].phase==Phase.EMPTY);
            // Complete actual local result then cancel before UI publishes:
            // the saved immutable sidecar may exist, but no stale words shown.
            yes(s.action(false));w.one();yes(h.runs==1);s.cancel();u.one();yes(state[0].phase==Phase.REOPEN_ONLY&&state[0].display==null);
            yes(s.action(true));w.one();u.one();yes(state[0].phase==Phase.SAVED&&h.runs==1&&state[0].display.sections.equals(Collections.singletonList("synthetic local text")));
            final int[] pages={0};yes(s.withCurrentDisplay(()->pages[0]++)&&pages[0]==1);
            b.revoke();yes(state[0].display==null&&state[0].phase==Phase.UNAVAILABLE&&!s.withCurrentDisplay(()->pages[0]++)&&pages[0]==1);
            Scope two=new Scope(second.original.meeting,3,false);f.witness=second.witness();s.attach(two);w.one();u.one();yes(state[0].phase==Phase.READY);
            yes(s.action(false));s.detach();Scope again=new Scope(first.original.meeting,4,false);f.witness=first.witness();s.attach(again);
            yes(state[0].phase==Phase.STOPPING);w.one();u.one();yes(state[0].phase==Phase.HELD&&state[0].display==null&&h.runs==1);
            s.check();w.one();u.one();yes(state[0].phase==Phase.READY);
            yes(s.action(true));w.one();b.denyPublish=true;u.one();yes(state[0].display==null&&state[0].phase==Phase.UNAVAILABLE&&h.runs==1);b.denyPublish=false;
            // All availability negatives are read-only and cannot create or run work.
            for(Phase blocked:new Phase[]{Phase.SETUP_REQUIRED,Phase.RECOVERY,Phase.TOO_LONG,Phase.NO_VERIFIED_AUDIO}){
                b.blocked=blocked;s.attach(new Scope(first.original.meeting,10+blocked.ordinal(),false));w.one();u.one();
                yes(state[0].phase==blocked&&state[0].display==null&&!s.action(false)&&!s.action(true)&&w.empty());
            }
            s.detach();yes(state[0].display==null&&h.runs==1);
        }
        System.out.println("PRODUCT_HEBREW_DETAIL checks="+checks+" actual presenter + SQLite + immutable synthetic local result; no Android runtime");
    }
}
