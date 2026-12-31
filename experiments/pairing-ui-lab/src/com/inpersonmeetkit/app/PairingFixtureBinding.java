package com.inpersonmeetkit.app;

import java.io.IOException;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Isolated overlay-only scripted recipient, fixed synthetic evidence and
 * actual controller/consent/handoff protocol. Never a real provider or token. */
final class PairingFixtureBinding implements PairingPanelSession.Binding {
    interface Data {
        byte[] read(String key)throws Exception;
        boolean cas(String key,byte[] before,byte[] after)throws Exception;
    }
    static final String ORIGIN="https://pairing-fixture.invalid";
    static final String LABEL="Synthetic fixture reviewer (not a live agent)";
    private static final String TOKEN=String.join("",Collections.nCopies(48,"T"));
    private static final String SLOT="44444444-4444-4444-8444-444444444444";
    private static final String REQUEST="55555555-5555-4555-8555-555555555555";
    private static final String RESULT="66666666-6666-4666-8666-666666666666";
    final Connection c;final Selection s;private final Data data;
    private volatile boolean visible;private final PairingSettingsController controller;
    PairingFixtureBinding(Data data)throws Exception{
        this.data=Objects.requireNonNull(data);
        c=new Connection("11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222","fixture-agent",LABEL);
        String seal=NativeTimeline.digest(new JSONObject().put("domain","meetmekit.pairing-lab.synthetic.v1").put("fixture","backup"));
        String text="Synthetic meeting: Dana will verify the database backup by Friday. Do not publish the draft.";
        String version=NativeTimeline.digest(new JSONObject().put("seal",seal).put("text",text));
        s=new Selection("33333333-3333-4333-8333-333333333333",seal,version,"en",text);
        PairingSettingsController.Gate gate=(recipient,origin)->visible&&recipient==c&&ORIGIN.equals(origin);
        PairingSettingsController.Journal journal=new PairingSettingsController.Journal(){
            public PairingSettingsController.Entry read()throws Exception{byte[] b=data.read("owner");return b==null?null:PairingSettingsController.decode(b,c,ORIGIN,now());}
            public boolean compareAndSet(long expected,PairingSettingsController.Entry next)throws Exception{
                if(!visible)return false;byte[] b=data.read("owner");PairingSettingsController.Entry old=b==null?null:PairingSettingsController.decode(b,c,ORIGIN,now());
                return (old==null?0:old.revision)==expected&&visible&&data.cas("owner",b,PairingSettingsController.encode(next));
            }
        };
        controller=new PairingSettingsController(c,ORIGIN,gate,journal,new PairingSettingsClientAdapter(ORIGIN,c,gate,this::client),PairingFixtureBinding::now);
    }
    static long now(){return System.currentTimeMillis()/1000L;}
    public Connection recipient(){return c;}
    public PairingSettingsController controller(){return controller;}
    public boolean current(){return visible;}
    public synchronized void visible(boolean value){visible=value;}
    public synchronized boolean publishCurrent(Connection expected,Runnable action){if(!visible||expected!=c)return false;action.run();return true;}
    private static void need(boolean b)throws IOException{if(!b)throw new IOException("fixture_held");}
    private static boolean eq(JSONObject a,JSONObject b)throws Exception{return Arrays.equals(canonicalBytes(a),canonicalBytes(b));}
    private JSONObject get(String key,int limit)throws Exception{byte[] b=data.read(key);return b==null?null:parseCanonical(b,limit);}
    private void set(String key,JSONObject old,JSONObject next)throws Exception {
        need(visible&&data.cas(key,old==null?null:canonicalBytes(old),canonicalBytes(next)));
    }
    private JSONObject id()throws Exception{return ConfiguredAgentPairingStatus.request(c);}
    private JSONObject slot(String state,long by,long expiry,long term)throws Exception{return id().put("enrollment_id",SLOT).put("state",state).put("confirm_by",by).put("expires_at",expiry).put("duration_seconds",term);}
    private JSONObject slotRef()throws Exception{return id().put("enrollment_id",SLOT);}
    private boolean active(JSONObject slot)throws Exception{return slot!=null&&"active".equals(slot.getString("state"))&&slot.getLong("expires_at")>now();}
    private ConfiguredAgentEnrollment.Client client(String origin,Connection recipient)throws Exception{
        need(visible&&ORIGIN.equals(origin)&&recipient==c);
        return new ConfiguredAgentEnrollment.Client(origin,c,new ConfiguredAgentEnrollment.VerifiedOwnerAccess(){
            public boolean current(String o,Connection r){return visible&&ORIGIN.equals(o)&&r==c;}
            public String ownerBearer(String o,Connection r)throws Exception{need(current(o,r));return TOKEN;}
        },this::wire,PairingFixtureBinding::now);
    }
    private byte[] wire(String origin,String path,String token,byte[] raw,String key,BoundedAgentCall.Cancellation cancel)throws Exception{
        cancel.check();need(visible&&ORIGIN.equals(origin)&&TOKEN.equals(token));JSONObject request=parseCanonical(raw,4096);need(key.equals(NativeTimeline.digest(request)));
        JSONObject old=get("remote_slot",4096),reply;
        switch(path){
            case ConfiguredAgentEnrollment.ENROLLMENT+"begin":
            case ConfiguredAgentEnrollment.ENROLLMENT+"lookup":
            case ConfiguredAgentEnrollment.ENROLLMENT+"cancel-proposal":
                long term=request.getLong("duration_seconds");need(term==3600&&eq(request,ConfiguredAgentEnrollment.beginBody(c,term)));
                if(path.endsWith("/lookup"))reply=old==null?new JSONObject().put("state","unknown"):new JSONObject().put("state","found").put("slot",old);
                else if(old==null){reply=slot(path.endsWith("/begin")?"pending_agent":"canceled",now()+600,0,term);set("remote_slot",null,reply);}
                else if(path.endsWith("/cancel-proposal")){reply=slot("canceled",old.getLong("confirm_by"),old.getLong("expires_at"),term);set("remote_slot",old,reply);}
                else reply=old;
                break;
            case ConfiguredAgentEnrollment.ENROLLMENT+"status":
            case ConfiguredAgentEnrollment.ENROLLMENT+"confirm":
            case ConfiguredAgentEnrollment.ENROLLMENT+"cancel":
                need(old!=null&&eq(request,slotRef()));reply=old;
                if(path.endsWith("/confirm")){need("pending_owner".equals(old.getString("state"))&&old.getLong("confirm_by")>now());reply=slot("active",old.getLong("confirm_by"),now()+3600,3600);set("remote_slot",old,reply);}
                if(path.endsWith("/cancel")){reply=slot("canceled",old.getLong("confirm_by"),old.getLong("expires_at"),3600);set("remote_slot",old,reply);}
                break;
            case ConfiguredAgentEnrollment.TRANSPORT+"pairing":
                need(eq(request,id())&&active(old));reply=id().put("state","active").put("expires_at",old.getLong("expires_at"));break;
            default:throw new IOException("fixture_route_held");
        }
        cancel.check();need(visible);return canonicalBytes(reply);
    }
    /** Explicit separate scripted actor. No owner action can silently accept. */
    void acceptAsFixtureAgent()throws Exception{acceptAsFixtureAgent(()->true);}
    void acceptAsFixtureAgent(java.util.function.BooleanSupplier admitted)throws Exception{
        need(admitted.getAsBoolean());JSONObject old=get("remote_slot",4096);need(visible&&old!=null&&"pending_agent".equals(old.getString("state"))&&old.getLong("confirm_by")>now());
        need(admitted.getAsBoolean());set("remote_slot",old,slot("pending_owner",old.getLong("confirm_by"),0,3600));
    }
    private JSONObject fixtureReceipt()throws Exception{return id().put("request_id",REQUEST).put("meeting_id",s.meeting).put("seal_digest",s.seal).put("transcript_version_digest",s.version).put("envelope_digest",NativeTimeline.digest(envelope(s,c)));}
    private Authority authority(PairingSettingsController.PairingPermit permit){return (selected,recipient)->visible&&selected==s&&recipient==c&&permit.current()&&active(get("remote_slot",4096));}
    private ConfiguredAgentTransport transport(ConfiguredAgentEnrollment.Client client,PairingSettingsController.PairingPermit permit,Authority auth)throws Exception{
        return new ConfiguredAgentTransport(client.pairing(permit.slot(),true),s,auth,new SelectedTranscriptDispatchFence(),(origin,op,token,raw,max,cancel)->{
            cancel.check();need(ORIGIN.equals(origin)&&TOKEN.equals(token)&&auth.current(s,c));JSONObject body=parseCanonical(raw,128*1024);
            JSONObject r=get("remote_receipt",4096),response;
            if("prepare".equals(op)){need(eq(body,envelope(s,c)));response=fixtureReceipt();if(r==null)set("remote_receipt",null,response);else need(eq(r,response));}
            else if("result".equals(op)){need(r!=null&&eq(body,r));response=get("remote_result",MAX_RESULT);if(response==null)response=new JSONObject().put("pending",true);}
            else throw new IOException("fixture_route_held");
            byte[] output=canonicalBytes(response);cancel.check();need(output.length<=max&&auth.current(s,c));return output;
        });
    }
    void returnScriptedResult()throws Exception{returnScriptedResult(()->true);}
    void returnScriptedResult(java.util.function.BooleanSupplier admitted)throws Exception{
        need(admitted.getAsBoolean());JSONObject r=get("remote_receipt",4096);need(visible&&r!=null&&active(get("remote_slot",4096)));validateReceipt(r,s,c);
        JSONObject result=id().put("request_id",REQUEST).put("meeting_id",s.meeting).put("seal_digest",s.seal).put("transcript_version_digest",s.version)
            .put("result_id",RESULT).put("result_revision",1).put("summary","Scripted fixture result: Dana will verify the database backup by Friday. The draft remains unpublished.")
            .put("entries",new JSONArray().put(new JSONObject().put("kind","action_draft").put("text","Dana: verify database backup by Friday.").put("transcript_version_digest",s.version))).put("review_required",true);
        result.put("result_digest",NativeTimeline.digest(result));validateResult(result,r,s,c);
        JSONObject old=get("remote_result",MAX_RESULT);need(admitted.getAsBoolean());if(old==null)set("remote_result",null,result);else need(eq(old,result));
    }
    private DurableStore store(){return new DurableStore(){
        private void current(Selection a,Connection b,Authority auth)throws Exception{need(a==s&&b==c);check(a,b,auth);}
        public void initialize(){}
        public void note(Stage stage){}
        public boolean pending(Selection a,Connection b,Authority auth)throws Exception{current(a,b,auth);return get("intent",128*1024)!=null&&readReceipt(a,b,auth)==null;}
        public void reserve(Selection a,Connection b,JSONObject body,Authority auth)throws Exception{current(a,b,auth);need(eq(body,envelope(s,c))&&get("intent",128*1024)==null&&get("receipt",4096)==null);set("intent",null,new JSONObject().put("envelope_digest",NativeTimeline.digest(body)));}
        public JSONObject readReceipt(Selection a,Connection b,Authority auth)throws Exception{
            current(a,b,auth);JSONObject r=get("receipt",4096);if(r!=null){JSONObject i=get("intent",4096);need(i!=null&&NativeTimeline.digest(envelope(s,c)).equals(i.getString("envelope_digest")));validateReceipt(r,s,c);}return r;
        }
        public void saveReceipt(Selection a,Connection b,JSONObject r,Authority auth)throws Exception{
            current(a,b,auth);validateReceipt(r,s,c);JSONObject i=get("intent",4096);need(i!=null&&NativeTimeline.digest(envelope(s,c)).equals(i.getString("envelope_digest")));
            JSONObject old=readReceipt(a,b,auth);if(old==null)set("receipt",null,r);else need(eq(old,r));
        }
        public JSONObject requireReceipt(Selection a,Connection b,JSONObject r,Authority auth)throws Exception{JSONObject old=readReceipt(a,b,auth);need(old!=null&&eq(old,r));return old;}
        public JSONObject read(Selection a,Connection b,JSONObject r,Authority auth)throws Exception{JSONObject durable=requireReceipt(a,b,r,auth),result=get("result",MAX_RESULT);if(result!=null)validateResult(result,durable,s,c);return result;}
        public void put(Selection a,Connection b,JSONObject r,JSONObject result,Authority auth)throws Exception{JSONObject durable=requireReceipt(a,b,r,auth);validateResult(result,durable,s,c);JSONObject old=read(a,b,durable,auth);if(old==null)set("result",null,result);else need(eq(old,result));}
    };}
    public PairingPanelSession.Review read(PairingSettingsController.PairingPermit permit)throws Exception{
        Authority auth=authority(permit);check(s,c,auth);
        try(DurableStore d=store()){JSONObject r=d.readReceipt(s,c,auth);if(r==null)return new PairingPanelSession.Review(d.pending(s,c,auth)?PairingPanelSession.ReviewPhase.PENDING:PairingPanelSession.ReviewPhase.AVAILABLE,s,"");
            JSONObject output=d.read(s,c,r,auth);return new PairingPanelSession.Review(output==null?PairingPanelSession.ReviewPhase.RECEIPT:PairingPanelSession.ReviewPhase.RESULT,s,output==null?"":output.getString("summary"));}
    }
    public void send(PairingSettingsController.PairingPermit permit,Selection selected,Consent consent)throws Exception{
        need(selected==s);Authority auth=authority(permit);ConfiguredAgentEnrollment.Client client=client(ORIGIN,c);
        try(DurableStore d=store()){AgentTranscriptHandoff.send(s,c,consent,auth,transport(client,permit,auth),d);}finally{client.retire();}
    }
    public void pull(PairingSettingsController.PairingPermit permit,Selection selected)throws Exception{
        need(selected==s);Authority auth=authority(permit);ConfiguredAgentEnrollment.Client client=client(ORIGIN,c);
        try(DurableStore d=store()){JSONObject r=d.readReceipt(s,c,auth);need(r!=null);AgentTranscriptHandoff.pull(s,c,r,auth,transport(client,permit,auth),d);}finally{client.retire();}
    }
}
