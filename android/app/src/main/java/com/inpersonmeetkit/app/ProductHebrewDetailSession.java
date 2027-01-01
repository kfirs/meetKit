package com.inpersonmeetkit.app;

import java.util.*;
import java.util.concurrent.Executor;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.Action;

/** UI-only selected-meeting presenter; the normal app supplies no binding.
 * No source, consent, installation or recipient authority is minted here. */
final class ProductHebrewDetailSession {
    enum Phase { UNAVAILABLE, CHECKING, SETUP_REQUIRED, RECOVERY, TOO_LONG, NO_VERIFIED_AUDIO,
        READY, PROCESSING, REOPENING, STOPPING, REOPEN_ONLY, EMPTY, SAVED, HELD }
    static final class Scope {
        final String meeting; final long generation; final boolean recoveryHint;
        Scope(String meeting,long generation,boolean recoveryHint) {
            if(!LegacyTranscriptSelectionSpike.id(meeting)||generation<=0)throw new IllegalArgumentException();
            this.meeting=meeting;this.generation=generation;this.recoveryHint=recoveryHint;
        }
    }
    static final class Offer {
        final Scope scope;final Phase phase;final String witness,pack;
        Offer(Scope scope,Phase phase,String witness,String pack) {
            this.scope=Objects.requireNonNull(scope);this.phase=Objects.requireNonNull(phase);
            if(phase==Phase.READY) {
                if(witness==null||pack==null||!witness.matches("[0-9a-f]{64}")||!pack.matches("[0-9a-f]{64}"))throw new IllegalArgumentException();
            } else if(phase!=Phase.SETUP_REQUIRED&&phase!=Phase.RECOVERY&&phase!=Phase.TOO_LONG&&phase!=Phase.NO_VERIFIED_AUDIO&&phase!=Phase.HELD)throw new IllegalArgumentException();
            else if(witness!=null||pack!=null)throw new IllegalArgumentException();
            this.witness=witness;this.pack=pack;
        }
    }
    interface HostLease extends AutoCloseable {
        ProductHebrewExecution.Host host();
        default void recordResult(ProductHebrewExecution.Request request,LegacyTranscriptWorkerSpike.Result result)throws Exception{}
        @Override void close()throws Exception;
    }
    interface Binding {
        /** UI only, exact presentation lease. The host must retire its current
         * authority synchronously on owner/setup/source changes and notify
         * invalidation on UI; no blocking I/O in attach, retire, current. */
        void attach(Scope exact,Runnable invalidated);
        void retire(Scope exact);
        boolean current(Scope exact);
        /** Read-only bounded worker check. READY needs exact witness and pack;
         * never infer them from meeting-list metadata or display title. */
        Offer inspect(Scope exact)throws Exception;
        /** UI-only fresh explicit gesture; validate host owner and exact scope.
         * No wait, storage or remote work. */
        ProductHebrewExecution.Request authorizeTap(Offer exact,Action action)throws Exception;
        HostLease openOnWorker(Offer exact,ProductHebrewExecution.Request request)throws Exception;
        /** Lightweight presentation fence: synchronous at most once under
         * current owner, exact offer, selection and request/result authority;
         * no I/O or asynchronous callback. The host must deny on uncertainty. */
        boolean publishCurrent(Offer exact,ProductHebrewExecution.Request request,
                               LegacyTranscriptWorkerSpike.Result result,Runnable publication);
        /** Separate selected cold-read gate after the explicit REOPEN tap has
         * superseded the displayed request. No default authority, no I/O. */
        default boolean shareCurrent(Offer exact,ProductHebrewExecution.Request request){return false;}
        default boolean publishShareCurrent(Offer exact,ProductHebrewExecution.Request request,Runnable publication){return false;}
    }
    interface Listener {void changed(State state);}
    static final class Display {
        final List<String> sections;final boolean wholeShareHeld;
        private Display(List<String> sections){this.sections=Collections.unmodifiableList(new ArrayList<>(sections));long bytes=0;
            for(String row:sections)bytes+=row.getBytes(java.nio.charset.StandardCharsets.UTF_8).length+2L;
            wholeShareHeld=Math.max(0,bytes-2)>SelectedTranscriptProjection.MAX_UTF8;}
        static Display verified(Offer o,LegacyTranscriptWorkerSpike.Result r)throws Exception {
            if(r==null||!o.scope.meeting.equals(r.meeting)||r.shareable||r.wholeMeetingComplete||
               r.ordered.isEmpty()||r.ordered.size()>LegacyTranscriptSelectionSpike.MAX_AUDIO||
               r.frames<=0||r.frames>LegacyTranscriptSelectionSpike.MAX_FRAMES)throw new IllegalArgumentException();
            List<String> rows=new ArrayList<>();long frames=0;int chars=0;
            for(LegacyTranscriptWorkerSpike.Segment s:r.ordered){
                if(s.frames<=0||s.frames>r.frames-frames)throw new IllegalArgumentException();
                String text=LegacyTranscriptWorkerSpike.text(s.text,LegacyTranscriptWorkerSpike.MAX_SEGMENT_TEXT);
                frames+=s.frames;chars+=text.length();if(chars>LegacyTranscriptWorkerSpike.MAX_TEXT)throw new IllegalArgumentException();
                rows.add(text);
            }
            if(frames!=r.frames)throw new IllegalArgumentException();return new Display(rows);
        }
    }
    static final class State {
        final Phase phase;final Display display;
        State(Phase phase,Display display){this.phase=phase;this.display=display;}
        boolean canStart(){return phase==Phase.READY||phase==Phase.EMPTY;}
        boolean canReopen(){return canStart()||phase==Phase.SAVED||phase==Phase.REOPEN_ONLY;}
        boolean canCancel(){return phase==Phase.PROCESSING||phase==Phase.REOPENING;}
        boolean canCheck(){return phase==Phase.HELD||phase==Phase.SETUP_REQUIRED||phase==Phase.NO_VERIFIED_AUDIO;}
    }
    private final Binding binding;private final Executor worker,ui;private final Listener listener;
    private volatile Scope scope;
    private State state=new State(Phase.UNAVAILABLE,null);
    private Offer offer;private boolean busy;private ProductHebrewExecution.Request request,displayRequest;
    private LegacyTranscriptWorkerSpike.Result displayResult;
    private volatile ProductHebrewShareSource.Choice shareChoice;
    private volatile ShareRead shareRead;
    ProductHebrewDetailSession(Binding binding,Executor worker,Executor ui,Listener listener){
        this.binding=binding;this.worker=Objects.requireNonNull(worker);this.ui=Objects.requireNonNull(ui);this.listener=Objects.requireNonNull(listener);
    }
    private void show(Phase p,Display d){retireShare();if(p!=Phase.SAVED){displayRequest=null;displayResult=null;}state=new State(p,d);listener.changed(state);}
    private boolean live(Scope s){try{return binding!=null&&s!=null&&scope==s&&binding.current(s);}catch(RuntimeException denied){return false;}}
    void attach(Scope s){
        Objects.requireNonNull(s);if(scope==s)return;detach();scope=s;
        if(s.recoveryHint){show(Phase.RECOVERY,null);return;}
        if(binding==null){show(Phase.UNAVAILABLE,null);return;}
        try{binding.attach(s,()->{if(scope==s)detach();});}catch(RuntimeException held){detach();return;}
        if(!live(s)){detach();return;}
        if(busy){show(Phase.STOPPING,null);return;}
        inspect();
    }
    void detach(){
        Scope old=scope;scope=null;offer=null;
        if(request!=null)try{request.cancel();}catch(RuntimeException ignored){}
        if(binding!=null&&old!=null)try{binding.retire(old);}catch(RuntimeException ignored){}
        show(Phase.UNAVAILABLE,null);
    }
    boolean draining(){return busy;}
    /** Metadata only; no implicit reopen or recognition. */
    void check(){if(shareRead==null&&state.canCheck())inspect();}
    private void inspect(){
        Scope s=scope;if(busy||!live(s)||s.recoveryHint)return;
        offer=null;busy=true;show(Phase.CHECKING,null);
        try{worker.execute(()->{
            Offer value=null;try{if(live(s))value=binding.inspect(s);}catch(Exception|LinkageError held){}
            Offer observed=value;ui.execute(()->finishCheck(s,observed));
        });}catch(RuntimeException rejected){busy=false;show(Phase.HELD,null);}
    }
    private void finishCheck(Scope s,Offer value){
        busy=false;if(scope!=s){settleRetired();return;}
        if(!live(s)){detach();return;}
        if(value==null||value.scope!=s){show(Phase.HELD,null);return;}
        // READY is presentation only. The actual execution always revalidates.
        if(!publish(value,null,null,()->{offer=value;show(value.phase,null);})){detach();}
    }
    boolean action(boolean reopen){
        Scope s=scope;Offer exact=offer;if(shareRead!=null||busy||!live(s)||exact==null||exact.scope!=s||
            (reopen?!state.canReopen():!state.canStart()))return false;
        Action action=reopen?Action.REOPEN_LOCAL:Action.TRANSCRIBE_LOCAL;
        ProductHebrewExecution.Request r;
        try{r=binding.authorizeTap(exact,action);
            if(r==null||r.action.action!=action||!s.meeting.equals(r.meeting)||s.generation!=r.generation||
                !exact.witness.equals(r.witnessSha)||!exact.pack.equals(r.packReceipt)||r.canceled()||!live(s)){
                if(r!=null)r.cancel();show(Phase.REOPEN_ONLY,null);return false;}
        }catch(Exception|LinkageError denied){show(Phase.REOPEN_ONLY,null);return false;}
        request=r;busy=true;show(reopen?Phase.REOPENING:Phase.PROCESSING,null);
        try{worker.execute(()->{
            LegacyTranscriptWorkerSpike.Result result=null;Display display=null;boolean success=false;
            try{
                if(!live(s)||r.canceled())throw new IllegalStateException();
                try(HostLease lease=binding.openOnWorker(exact,r)){
                    if(lease==null||!live(s)||r.canceled())throw new IllegalStateException();
                    result=ProductHebrewExecution.run(lease.host(),r);
                    display=result==null?null:Display.verified(exact,result);
                    if(!reopen&&result==null)throw new IllegalStateException();lease.recordResult(r,result);
                }
                success=true;
            }catch(Exception|LinkageError held){}
            LegacyTranscriptWorkerSpike.Result returned=result;Display verified=display;boolean completed=success;
            ui.execute(()->finishAction(s,exact,r,returned,verified,completed));
        });}catch(RuntimeException rejected){r.cancel();request=null;busy=false;show(Phase.REOPEN_ONLY,null);}
        return true;
    }
    void cancel(){if(request!=null&&busy&&scope!=null){try{request.cancel();}catch(RuntimeException ignored){}show(Phase.STOPPING,null);}}
    private void settleRetired(){
        if(scope==null)return;
        if(scope.recoveryHint){show(Phase.RECOVERY,null);return;}
        if(live(scope))show(Phase.HELD,null);else detach();
    }
    private void finishAction(Scope s,Offer exact,ProductHebrewExecution.Request r,
                              LegacyTranscriptWorkerSpike.Result result,Display display,boolean success){
        if(request!=r)return;
        request=null;busy=false;
        if(scope!=s){settleRetired();return;}
        if(!live(s)){detach();return;}
        if(r.canceled()||!success){show(Phase.REOPEN_ONLY,null);return;}
        if(!publish(exact,r,result,()->{displayRequest=r;displayResult=result;show(display==null?Phase.EMPTY:Phase.SAVED,display);}))detach();
    }
    /** One explicit visible section selection. A separate qualified launcher
     * must obtain a fresh exact REOPEN action and held product read before
     * constructing the existing agent preview. No consent or data sent here. */
    ProductHebrewShareSource.Choice chooseShare(int section){
        retireShare();
        if(state.phase!=Phase.SAVED||offer==null||displayRequest==null||displayResult==null)return null;
        final ProductHebrewShareSource.Choice[] selected={null};
        if(!withCurrentDisplay(()->{
            try{selected[0]=new ProductHebrewShareSource.Choice(offer,displayResult,section);}catch(Exception unavailable){}
        }))return null;
        shareChoice=selected[0];return shareChoice;
    }
    void retireShare(){
        ShareRead read=shareRead;shareRead=null;ProductHebrewShareSource.Choice old=shareChoice;shareChoice=null;
        try{if(read!=null)read.request.cancel();}catch(RuntimeException ignored){/* local fence retired */}
        finally{if(old!=null)try{old.retire();}catch(RuntimeException ignored){/* ticket retired */}}
    }
    boolean agentAvailable(MeetingAgentSelectedSession.Binding agent){
        Scope s=scope;try{return agent!=null&&shareRead==null&&live(s)&&agent.available(s);}catch(RuntimeException held){return false;}
    }
    /** One actual explicit tap, new independently authorized cold read.
     * No automatic dispatch. The old local display authority is superseded
     * and hidden immediately; the new held read revalidates every byte. */
    ShareRead beginShare(int section,MeetingAgentSelectedSession.Binding agent){
        if(!agentAvailable(agent)||busy)return null;
        ProductHebrewShareSource.Choice choice=chooseShare(section);if(choice==null)return null;
        ProductHebrewExecution.Request fresh=null;
        try{
            if(!agentAvailable(agent))throw new IllegalStateException();
            fresh=binding.authorizeTap(choice.offer,Action.REOPEN_LOCAL);
            if(fresh==null||!choice.exact(fresh)||!binding.shareCurrent(choice.offer,fresh))throw new IllegalStateException();
            ShareRead next=new ShareRead(choice,fresh,agent);shareRead=next;
            if(!next.current())throw new IllegalStateException();
            displayRequest=null;displayResult=null;state=new State(Phase.REOPEN_ONLY,null);listener.changed(state);
            return next;
        }catch(Exception|LinkageError held){
            if(fresh!=null)fresh.cancel();retireShare();show(Phase.REOPEN_ONLY,null);return null;
        }
    }
    final class ShareRead {
        final ProductHebrewShareSource.Choice choice;final ProductHebrewExecution.Request request;
        final MeetingAgentSelectedSession.Binding agent;
        private final java.util.concurrent.atomic.AtomicBoolean started=new java.util.concurrent.atomic.AtomicBoolean();
        private ShareRead(ProductHebrewShareSource.Choice c,ProductHebrewExecution.Request r,MeetingAgentSelectedSession.Binding a){choice=c;request=r;agent=a;}
        boolean current(){
            try{return shareRead==this&&shareChoice==choice&&choice.exact(request)&&live(choice.offer.scope)&&binding.shareCurrent(choice.offer,request)&&agent.available(choice.offer.scope);}
            catch(RuntimeException held){return false;}
        }
        /** Worker-only open. Unverified exceptions after a lease attempt
         * are deliberately held; a null result never implies cleanup. */
        OpenResult openForPresentation(){
            if(!current()||!started.compareAndSet(false,true))return OpenResult.denied();
            HostLease owner;
            try{owner=binding.openOnWorker(choice.offer,request);if(owner==null)return OpenResult.held();}
            catch(Exception|LinkageError unknown){return OpenResult.held();}
            if(!current()){
                try{owner.close();return OpenResult.denied();}
                catch(Exception|LinkageError unknown){return OpenResult.held();}
            }
            ProductHebrewShareSource.Pin pin=new ProductHebrewShareSource.Pin(){
                public boolean current(ProductHebrewShareSource.Choice c,LocalHebrewPilotAuthorization.State state){return c==choice&&ShareRead.this.current();}
                public boolean withCurrent(ProductHebrewShareSource.Choice c,LocalHebrewPilotAuthorization.State state,Runnable publish){
                    return current(c,state)&&binding.publishShareCurrent(choice.offer,request,()->{if(current(c,state))publish.run();})&&current(c,state);
                }
            };
            try{return OpenResult.opened(MeetingAgentSelectedSession.open(owner,request,choice,pin,agent));}
            catch(Exception|LinkageError unknown){return OpenResult.held();}
        }
        /** Direct host regression entry; product UI consumes typed outcome. */
        MeetingAgentSelectedSession open()throws Exception{
            OpenResult result=openForPresentation();
            if(result.phase!=OpenPhase.OPENED)throw new java.io.IOException(result.phase.name());
            return result.session;
        }
    }
    enum OpenPhase { OPENED, DENIED_NO_RESOURCE, CLEANUP_HELD }
    static final class OpenResult {
        final OpenPhase phase;final MeetingAgentSelectedSession session;
        private OpenResult(OpenPhase phase,MeetingAgentSelectedSession session){this.phase=phase;this.session=session;}
        static OpenResult opened(MeetingAgentSelectedSession session){return new OpenResult(OpenPhase.OPENED,Objects.requireNonNull(session));}
        static OpenResult denied(){return new OpenResult(OpenPhase.DENIED_NO_RESOURCE,null);}
        static OpenResult held(){return new OpenResult(OpenPhase.CLEANUP_HELD,null);}
    }
    /** Paging exposes another section; pin the same exact authority again. */
    boolean withCurrentDisplay(Runnable publication){
        Offer exact=offer;ProductHebrewExecution.Request r=displayRequest;LegacyTranscriptWorkerSpike.Result result=displayResult;
        if(state.phase!=Phase.SAVED||exact==null||r==null||result==null||!publish(exact,r,result,publication)){detach();return false;}
        return true;
    }
    private boolean publish(Offer exact,ProductHebrewExecution.Request r,LegacyTranscriptWorkerSpike.Result result,Runnable show){
        if(!live(exact.scope))return false;
        Thread caller=Thread.currentThread();boolean[] open={true},called={false},invalid={false};
        try{
            boolean approved=binding.publishCurrent(exact,r,result,()->{
                if(!open[0]||Thread.currentThread()!=caller)return;
                if(called[0]){invalid[0]=true;return;}
                called[0]=true;
                if(live(exact.scope)&&(r==null||!r.canceled()))show.run();else invalid[0]=true;
            });
            return approved&&called[0]&&!invalid[0]&&live(exact.scope)&&(r==null||!r.canceled());
        }catch(RuntimeException held){return false;}
        finally{open[0]=false;}
    }
}
