package com.inpersonmeetkit.app;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
/** Isolated host test entry; accepts only transcript fixed by separate synthetic allowlist server. */
public final class AgentTranscriptActiveHarness {
    static JSONObject read(Path p)throws Exception{return new JSONObject(Files.readString(p));}
    static byte[] post(JSONObject cred,String endpoint,JSONObject data)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL("http://127.0.0.1:"+cred.getInt("port")+endpoint).openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(2000);c.setReadTimeout(5000);c.setRequestMethod("POST");c.setRequestProperty("Authorization","Bearer "+cred.getString("token"));c.setRequestProperty("Content-Type","application/json");c.setDoOutput(true);
        try{try(OutputStream out=c.getOutputStream()){out.write(data.toString().getBytes(StandardCharsets.UTF_8));}if(c.getResponseCode()!=200)throw new IOException("denied");try(InputStream in=c.getInputStream()){byte[] b=in.readNBytes(131073);if(b.length>131072)throw new IOException("oversized");return b;}}finally{c.disconnect();}
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=3||!(args[0].equals("prepare")||args[0].equals("pull")||args[0].equals("cold")))throw new IOException("fixture action required");Path root=Path.of(args[1]),spec=Path.of(args[2]);JSONObject e=read(spec),cred=read(root.resolve("owner.json"));
        AgentTranscriptHandoff.Selection s=new AgentTranscriptHandoff.Selection(e.getString("meeting_id"),e.getString("seal_digest"),e.getString("transcript_version_digest"),e.getString("language"),e.getString("transcript"));AgentTranscriptHandoff.Connection config=new AgentTranscriptHandoff.Connection(e.getString("owner_id"),e.getString("agent_config_id"),e.getString("agent_principal"),"Synthetic verified agent");
        // Fixture authority only: exactly the independently declared local synthetic spec, no real production owner.
        AgentTranscriptHandoff.Authority gate=(selected,c)->!Files.exists(root.resolve("revoked"))&&selected==s&&c==config&&read(spec).similar(e);
        AgentTranscriptHandoff.Transport route=new AgentTranscriptHandoff.Transport(){public byte[] prepare(JSONObject p)throws Exception{return post(cred,"/prepare",p);}public byte[] result(JSONObject p)throws Exception{byte[] raw=post(cred,"/result",p);JSONObject r=AgentTranscriptHandoff.parseCanonical(raw,65536);return r.length()==1&&r.opt("pending")==Boolean.TRUE?null:raw;}};
        AgentTranscriptHandoff.Store store=new AgentTranscriptHandoff.Store(root.toFile());
        if(args[0].equals("prepare")){store.initialize();JSONObject r=AgentTranscriptHandoff.send(s,config,AgentTranscriptHandoff.Consent.explicit(s,config,true),gate,route,store);System.out.println(r.getString("request_id"));return;}
        JSONObject receipt=store.readReceipt(s,config,gate);if(receipt==null)throw new IOException("no receipt");JSONObject result=args[0].equals("pull")?AgentTranscriptHandoff.pull(s,config,receipt,gate,route,store):store.read(s,config,receipt,gate);System.out.println(result==null?"PENDING":result.toString());
    }
}
