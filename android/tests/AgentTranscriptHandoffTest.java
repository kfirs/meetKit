package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.atomic.AtomicBoolean;
import com.sun.net.httpserver.*;

/** Host-only actual loopback transport and private received-result persistence. Not model analysis. */
public final class AgentTranscriptHandoffTest {
    static int checks;
    static void check(boolean b){if(!b)throw new AssertionError();checks++;}
    interface Work {void run()throws Exception;}
    static void denied(Work w)throws Exception{try{w.run();throw new AssertionError("expected denial");}catch(IOException e){checks++;}}
    static String uid(){return UUID.randomUUID().toString();}
    static JSONObject copy(JSONObject o)throws Exception{return new JSONObject(o.toString());}
    static final String OWNER_TOKEN=uid(), AGENT_TOKEN=uid();
    static JSONObject saved,receipt,result;
    static byte[] rawCall(int port,String path,String token,JSONObject in)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL("http://127.0.0.1:"+port+path).openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(2000);c.setReadTimeout(2000);c.setRequestMethod("POST");c.setRequestProperty("Authorization","Bearer "+token);c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);
        try{try(OutputStream out=c.getOutputStream()){out.write(in.toString().getBytes(StandardCharsets.UTF_8));}if(c.getResponseCode()!=200)throw new IOException("denied");try(InputStream raw=c.getInputStream()){return raw.readAllBytes();}}finally{c.disconnect();}
    }
    static JSONObject call(int port,String path,String token,JSONObject in)throws Exception{return new JSONObject(new String(rawCall(port,path,token,in),StandardCharsets.UTF_8));}
    static void reply(HttpExchange x,int code,JSONObject o)throws IOException {byte[] data;try{data=AgentTranscriptHandoff.canonicalBytes(o);}catch(Exception e){throw new IOException(e);}x.getResponseHeaders().set("Content-Type","application/json");x.getResponseHeaders().set("Cache-Control","no-store");x.sendResponseHeaders(code,data.length);try(OutputStream out=x.getResponseBody()){out.write(data);}}
    static JSONObject idFields(JSONObject e)throws Exception{JSONObject r=new JSONObject();for(String k:new String[]{"meeting_id","seal_digest","transcript_version_digest","owner_id","agent_config_id","agent_principal"})r.put(k,e.get(k));return r;}
    static synchronized void handler(HttpExchange x)throws IOException{
        try{String path=x.getRequestURI().getPath(), token=x.getRequestHeaders().getFirst("Authorization");if(!x.getRemoteAddress().getAddress().isLoopbackAddress()||!"POST".equals(x.getRequestMethod())||x.getRequestURI().getQuery()!=null)throw new IOException();byte[] data=x.getRequestBody().readNBytes(65537);if(data.length>65536)throw new IOException();JSONObject q=new JSONObject(new String(data,StandardCharsets.UTF_8));JSONObject r;
            if(path.equals("/prepare")&&("Bearer "+OWNER_TOKEN).equals(token)&&saved==null){if(!"transcript_only".equals(q.getString("scope"))||q.has("audio")||q.has("photos")||q.has("notes"))throw new IOException();saved=copy(q);receipt=idFields(q).put("request_id",uid()).put("envelope_digest",NativeTimeline.digest(q));r=receipt;}
            else if(path.equals("/read")&&("Bearer "+AGENT_TOKEN).equals(token)&&receipt!=null&&receipt.getString("request_id").equals(q.optString("request_id"))){r=saved;}
            else if(path.equals("/return")&&("Bearer "+AGENT_TOKEN).equals(token)&&receipt!=null&&receipt.getString("request_id").equals(q.optString("request_id"))&&result==null){result=copy(q);r=new JSONObject().put("accepted",true);}
            else if(path.equals("/result")&&("Bearer "+OWNER_TOKEN).equals(token)&&receipt!=null&&receipt.similar(q)){r=result==null?new JSONObject().put("pending",true):result;}
            else throw new IOException();reply(x,200,r);
        }catch(Exception e){reply(x,403,new JSONObject());}finally{x.close();}
    }
    public static void main(String[] args)throws Exception{
        HttpServer server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);server.createContext("/",AgentTranscriptHandoffTest::handler);server.start();int port=server.getAddress().getPort();Path root=Files.createTempDirectory("meetkit-agent-test-");
        try{
            AgentTranscriptHandoff.Selection s=new AgentTranscriptHandoff.Selection(uid(),"a".repeat(64),"b".repeat(64),"he","Synthetic text only");
            denied(()->new AgentTranscriptHandoff.Selection(uid(),"a".repeat(64),"b".repeat(64),"he",new String(new char[]{(char)0xD800})));denied(()->new AgentTranscriptHandoff.Selection("00000000-0000-0000-0000-000000000000","a".repeat(64),"b".repeat(64),"he","x"));
            AgentTranscriptHandoff.Connection c=new AgentTranscriptHandoff.Connection(uid(),uid(),"configured-fixture-agent","Synthetic agent");AtomicBoolean active=new AtomicBoolean(true);
            AgentTranscriptHandoff.Authority a=(ss,cc)->active.get()&&ss.meeting.equals(s.meeting)&&ss.seal.equals(s.seal)&&ss.version.equals(s.version)&&cc.owner.equals(c.owner)&&cc.config.equals(c.config)&&cc.principal.equals(c.principal);
            AgentTranscriptHandoff.Transport t=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject q)throws Exception{return rawCall(port,"/prepare",OWNER_TOKEN,q);}public byte[] result(JSONObject q)throws Exception{byte[] raw=rawCall(port,"/result",OWNER_TOKEN,q);JSONObject r=AgentTranscriptHandoff.parseCanonical(raw,65536);return r.length()==1&&r.opt("pending")==Boolean.TRUE?null:raw;}};
            AgentTranscriptHandoff.Store store=new AgentTranscriptHandoff.Store(root.toFile());store.initialize();
            denied(()->AgentTranscriptHandoff.Consent.explicit(s,c,false));denied(()->AgentTranscriptHandoff.send(s,c,null,a,t,store));check(saved==null);
            JSONObject fabricated=idFields(AgentTranscriptHandoff.envelope(s,c)).put("request_id",uid()).put("envelope_digest",NativeTimeline.digest(AgentTranscriptHandoff.envelope(s,c)));
            int[] remotePulls={0};AgentTranscriptHandoff.Transport counted=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject q){throw new AssertionError();}public byte[] result(JSONObject q){remotePulls[0]++;return null;}};
            denied(()->AgentTranscriptHandoff.pull(s,c,fabricated,a,counted,store));denied(()->store.read(s,c,fabricated,a));check(remotePulls[0]==0);
            AgentTranscriptHandoff.Consent consent=AgentTranscriptHandoff.Consent.explicit(s,c,true);
            JSONObject r=AgentTranscriptHandoff.send(s,c,consent,a,t,store);check(saved.getString("transcript").equals(s.text));check(store.readReceipt(s,c,a).similar(r));
            denied(()->AgentTranscriptHandoff.send(s,c,consent,a,t,store));check(AgentTranscriptHandoff.pull(s,c,r,a,t,store)==null);
            JSONObject q=new JSONObject().put("request_id",r.getString("request_id"));denied(()->call(port,"/read",OWNER_TOKEN,q));denied(()->call(port,"/read",AGENT_TOKEN,new JSONObject().put("request_id",uid())));JSONObject data=call(port,"/read",AGENT_TOKEN,q);check(data.getString("transcript").equals(s.text));check(!data.has("audio")&&!data.has("notes")&&!data.has("photos"));
            JSONObject answer=idFields(r).put("request_id",r.getString("request_id")).put("result_id",uid()).put("result_revision",1).put("summary","Fixture response; not generated by a model").put("review_required",true).put("entries",new JSONArray().put(new JSONObject().put("kind","observation").put("text","Synthetic observation").put("transcript_version_digest",s.version)));answer.put("result_digest",NativeTimeline.digest(answer));
            denied(()->call(port,"/return",OWNER_TOKEN,answer));check(call(port,"/return",AGENT_TOKEN,answer).getBoolean("accepted"));check(AgentTranscriptHandoff.pull(s,c,r,a,t,store).similar(answer));check(AgentTranscriptHandoff.pull(s,c,r,a,t,store).similar(answer));
            AgentTranscriptHandoff.Store reopened=new AgentTranscriptHandoff.Store(root.toFile());check(reopened.readReceipt(s,c,a).similar(r));check(reopened.read(s,c,r,a).similar(answer));
            JSONObject otherRequest=copy(r).put("request_id",uid());JSONObject otherAnswer=copy(answer).put("request_id",otherRequest.getString("request_id"));otherAnswer.remove("result_digest");otherAnswer.put("result_digest",NativeTimeline.digest(otherAnswer));
            denied(()->AgentTranscriptHandoff.pull(s,c,otherRequest,a,counted,reopened));denied(()->reopened.read(s,c,otherRequest,a));denied(()->reopened.put(s,c,otherRequest,otherAnswer,a));check(remotePulls[0]==0);
            JSONObject missingReceiptResult=copy(answer).put("request_id",fabricated.getString("request_id"));missingReceiptResult.remove("result_digest");missingReceiptResult.put("result_digest",NativeTimeline.digest(missingReceiptResult));denied(()->reopened.put(s,c,fabricated,missingReceiptResult,a));
            JSONObject badSummary=copy(answer).put("summary",123);badSummary.remove("result_digest");badSummary.put("result_digest",NativeTimeline.digest(badSummary));denied(()->reopened.put(s,c,r,badSummary,a));
            JSONObject badEntry=copy(answer);badEntry.getJSONArray("entries").getJSONObject(0).put("text",true);badEntry.remove("result_digest");badEntry.put("result_digest",NativeTimeline.digest(badEntry));denied(()->reopened.put(s,c,r,badEntry,a));
            JSONObject badReceipt=copy(r).put("agent_principal",123);denied(()->reopened.read(s,c,badReceipt,a));
            denied(()->AgentTranscriptHandoff.parseCanonical("{\"a\":1,\"a\":1}".getBytes(StandardCharsets.UTF_8),99));
            denied(()->AgentTranscriptHandoff.parseCanonical(new byte[]{(byte)0xC3,(byte)0x28},99));
            denied(()->AgentTranscriptHandoff.parseCanonical("{ \"a\":1}".getBytes(StandardCharsets.UTF_8),99));
            check(AgentTranscriptHandoff.parseCanonical(AgentTranscriptHandoff.canonicalBytes(r),4096).similar(r));
            AgentTranscriptHandoff.Transport revokedInFlight=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject q){throw new AssertionError();}public byte[] result(JSONObject q)throws Exception{active.set(false);return AgentTranscriptHandoff.canonicalBytes(answer);}};
            denied(()->AgentTranscriptHandoff.pull(s,c,r,a,revokedInFlight,reopened));denied(()->reopened.read(s,c,r,a));active.set(true);check(reopened.read(s,c,r,a).similar(answer));
            Path receiptPath;try(java.util.stream.Stream<Path> paths=Files.list(root.resolve("selected-agent-insights-v1"))){receiptPath=paths.filter(x->x.getFileName().toString().endsWith(".receipt.json")).findFirst().orElseThrow();}
            byte[] receiptBytes=Files.readAllBytes(receiptPath);AgentTranscriptHandoff.Transport missingDuringFetch=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject q){throw new AssertionError();}public byte[] result(JSONObject q)throws Exception{Files.delete(receiptPath);return AgentTranscriptHandoff.canonicalBytes(answer);}};
            denied(()->AgentTranscriptHandoff.pull(s,c,r,a,missingDuringFetch,reopened));denied(()->reopened.read(s,c,r,a));denied(()->reopened.put(s,c,r,answer,a));Files.write(receiptPath,receiptBytes,StandardOpenOption.CREATE_NEW);check(reopened.read(s,c,r,a).similar(answer));
            AgentTranscriptHandoff.Connection wrong=new AgentTranscriptHandoff.Connection(c.owner,uid(),c.principal,c.label);denied(()->reopened.read(s,wrong,r,a));
            JSONObject tampered=copy(answer).put("summary","tamper");denied(()->reopened.put(s,c,r,tampered,a));JSONObject conflicting=copy(answer).put("summary","changed");conflicting.remove("result_digest");conflicting.put("result_digest",NativeTimeline.digest(conflicting));denied(()->reopened.put(s,c,r,conflicting,a));
            AgentTranscriptHandoff.Selection lost=new AgentTranscriptHandoff.Selection(uid(),"c".repeat(64),"d".repeat(64),"he","Another synthetic selection");
            AgentTranscriptHandoff.Authority aa=(ss,cc)->ss.meeting.equals(lost.meeting)&&cc.owner.equals(c.owner);int[] sends={0};
            AgentTranscriptHandoff.Transport uncertain=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject body)throws Exception{sends[0]++;throw new IOException("response lost");}public byte[] result(JSONObject r){throw new AssertionError();}};
            denied(()->AgentTranscriptHandoff.send(lost,c,AgentTranscriptHandoff.Consent.explicit(lost,c,true),aa,uncertain,store));check(reopened.pending(lost,c,aa));denied(()->AgentTranscriptHandoff.send(lost,c,AgentTranscriptHandoff.Consent.explicit(lost,c,true),aa,uncertain,reopened));check(sends[0]==1);
            Path lostCommitRoot=Files.createDirectory(root.resolve("lost-commit"));int[] attempted={0};
            AgentTranscriptHandoff.Transport acceptedBeforeCommit=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject body)throws Exception{attempted[0]++;return AgentTranscriptHandoff.canonicalBytes(idFields(body).put("request_id",uid()).put("envelope_digest",NativeTimeline.digest(body)));}public byte[] result(JSONObject r){throw new AssertionError();}};
            AgentTranscriptHandoff.Store crashStore=new AgentTranscriptHandoff.Store(lostCommitRoot.toFile(),p->{try(java.nio.channels.FileChannel ch=java.nio.channels.FileChannel.open(p,StandardOpenOption.READ)){ch.force(true);}},(dest,tmp)->{if(dest.getFileName().toString().endsWith(".receipt.json"))throw new IOException("receipt commitment unknown");Files.createLink(dest,tmp);},st->{});crashStore.initialize();
            denied(()->AgentTranscriptHandoff.send(lost,c,AgentTranscriptHandoff.Consent.explicit(lost,c,true),aa,acceptedBeforeCommit,crashStore));check(attempted[0]==1);crashStore.close();
            AgentTranscriptHandoff.Store coldCrash=new AgentTranscriptHandoff.Store(lostCommitRoot.toFile());coldCrash.initialize();check(coldCrash.pending(lost,c,aa)&&coldCrash.readReceipt(lost,c,aa)==null);denied(()->AgentTranscriptHandoff.send(lost,c,AgentTranscriptHandoff.Consent.explicit(lost,c,true),aa,acceptedBeforeCommit,coldCrash));check(attempted[0]==1);
            Path revokeRoot=Files.createDirectory(root.resolve("revoke-post-reserve"));AtomicBoolean reserveAuthority=new AtomicBoolean(true);AgentTranscriptHandoff.Authority ra=(ss,cc)->reserveAuthority.get();
            AgentTranscriptHandoff.Store revokeStore=new AgentTranscriptHandoff.Store(revokeRoot.toFile(),p->{try(java.nio.channels.FileChannel ch=java.nio.channels.FileChannel.open(p,StandardOpenOption.READ)){ch.force(true);}},Files::createLink,stage->{if(stage==AgentTranscriptHandoff.Stage.TRANSPORT_AUTHORITY)reserveAuthority.set(false);});revokeStore.initialize();
            denied(()->AgentTranscriptHandoff.send(lost,c,AgentTranscriptHandoff.Consent.explicit(lost,c,true),ra,acceptedBeforeCommit,revokeStore));check(attempted[0]==1);reserveAuthority.set(true);check(revokeStore.pending(lost,c,ra));
            AgentTranscriptHandoff.PublicationFence publication=new AgentTranscriptHandoff.PublicationFence();AtomicBoolean lease=new AtomicBoolean(true);int[] visible={0};Runnable[] delayed={null};
            AgentTranscriptHandoff.PublicationGate gate=new AgentTranscriptHandoff.PublicationGate(){public boolean withCurrent(AgentTranscriptHandoff.Selection ss,AgentTranscriptHandoff.Connection cc,Runnable show){if(!lease.get())return false;show.run();return true;}public AgentTranscriptHandoff.Registration observeInvalidation(Runnable clear){return ()->{};}};
            check(publication.publish(s,c,a,gate,()->visible[0]++));check(visible[0]==1);lease.set(false);check(!publication.publish(s,c,a,gate,()->visible[0]++));check(visible[0]==1);
            lease.set(true);active.set(false);check(!publication.publish(s,c,a,gate,()->visible[0]++));check(visible[0]==1);active.set(true);
            AgentTranscriptHandoff.PublicationGate late=new AgentTranscriptHandoff.PublicationGate(){public boolean withCurrent(AgentTranscriptHandoff.Selection ss,AgentTranscriptHandoff.Connection cc,Runnable show){delayed[0]=show;return true;}public AgentTranscriptHandoff.Registration observeInvalidation(Runnable clear){return ()->{};}};
            check(!publication.publish(s,c,a,late,()->visible[0]++));delayed[0].run();check(visible[0]==1);
            publication.invalidate(()->visible[0]=0);check(!publication.publish(s,c,a,gate,()->visible[0]++));check(visible[0]==0);
            active.set(false);denied(()->AgentTranscriptHandoff.pull(s,c,r,a,t,reopened));denied(()->reopened.read(s,c,r,a));
            System.out.println("Agent transcript-only loopback journey: "+checks+" checks passed; distinct owner/agent credential, exact receipt, cold store and negative gates. Synthetic responder only.");
        }finally{server.stop(0);try(java.util.stream.Stream<Path> paths=Files.walk(root)){for(Path p:paths.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(p);}}
    }
}
