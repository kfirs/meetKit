package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.channels.FileChannel;
import org.json.*;
/** Host-only synthetic journal/wire fixture. No Android storage or TLS claim.
 * Every owner call goes through bounded enrollment client and private ASGI
 * bridge; server can accept an operation while its response is lost.
 */
public final class SettingsPairingRoundTripHarness {
    static final String ORIGIN="https://fixture.invalid",TOKEN="O".repeat(48);
    static final BufferedReader in=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8));
    static synchronized byte[] exchange(String origin,String path,String bearer,byte[] raw,String key,BoundedAgentCall.Cancellation cancel)throws Exception{
        if(!ORIGIN.equals(origin)||!TOKEN.equals(bearer))throw new IOException();
        cancel.check();
        System.out.println(NativeTimeline.canonical(new JSONObject().put("path",path).put("body",AgentTranscriptHandoff.parseCanonical(raw,128*1024)).put("idempotency_key",key)));System.out.flush();
        String r=in.readLine();if(r==null||r.equals("LOST"))throw new IOException("synthetic_uncertain");cancel.check();return r.getBytes(StandardCharsets.UTF_8);
    }
    static final class Journal implements PairingSettingsController.Journal {
        final Path file;final AgentTranscriptHandoff.Connection c;
        Journal(Path file,AgentTranscriptHandoff.Connection expected){this.file=file;c=expected;}
        public synchronized PairingSettingsController.Entry read()throws Exception{
            if(!Files.exists(file,LinkOption.NOFOLLOW_LINKS))return null;
            if(!Files.isRegularFile(file,LinkOption.NOFOLLOW_LINKS)||Files.size(file)>8192)throw new IOException();
            return PairingSettingsController.decode(Files.readAllBytes(file),c,ORIGIN,1000);
        }
        public synchronized boolean compareAndSet(long revision,PairingSettingsController.Entry next)throws Exception{
            PairingSettingsController.Entry current=read();if((current==null?0:current.revision)!=revision)return false;
            Path tmp=Files.createTempFile(file.getParent(),"pairing-", ".tmp");
            try{
                try(FileOutputStream out=new FileOutputStream(tmp.toFile())){out.write(PairingSettingsController.encode(next));out.getFD().sync();}
                Files.move(tmp,file,StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
                try(FileChannel dir=FileChannel.open(file.getParent(),StandardOpenOption.READ)){dir.force(true);}return true;
            }finally{Files.deleteIfExists(tmp);}
        }
    }
    static void phase(PairingSettingsController c,PairingSettingsController.Phase expected)throws Exception{
        if(c.view().phase!=expected)throw new IOException("synthetic_phase_mismatch");
    }
    interface Checked{void run()throws Exception;}
    static void uncertain(Checked work)throws Exception{
        boolean lost=false;try{work.run();}catch(IOException e){lost=true;}if(!lost)throw new IOException();
    }
    static PairingSettingsController controller(Path file,AgentTranscriptHandoff.Connection c,PairingSettingsController.Gate gate,PairingSettingsClientAdapter.Factory factory)throws Exception{
        return new PairingSettingsController(c,ORIGIN,gate,new Journal(file,c),new PairingSettingsClientAdapter(ORIGIN,c,gate,factory),()->1000L);
    }
    public static void main(String[] args)throws Exception{
        if(args.length!=1)throw new IOException();Path root=Paths.get(args[0]);
        AgentTranscriptHandoff.Connection c=SelectedTranscriptWireHarness.recipient();AgentTranscriptHandoff.Selection s=SelectedTranscriptWireHarness.selection();
        PairingSettingsController.Gate gate=(recipient,origin)->recipient==c&&ORIGIN.equals(origin);
        ConfiguredAgentEnrollment.VerifiedOwnerAccess access=new ConfiguredAgentEnrollment.VerifiedOwnerAccess(){
            public boolean current(String o,AgentTranscriptHandoff.Connection r){return ORIGIN.equals(o)&&r==c;}
            public String ownerBearer(String o,AgentTranscriptHandoff.Connection r){return TOKEN;}
        };
        PairingSettingsClientAdapter.Factory factory=(o,r)->new ConfiguredAgentEnrollment.Client(o,r,access,SettingsPairingRoundTripHarness::exchange,()->1000L);
        Path file=root.resolve("pairing.json");
        PairingSettingsController first=controller(file,c,gate,factory);uncertain(()->first.begin(3600,true));phase(first,PairingSettingsController.Phase.BEGIN_UNCERTAIN);
        PairingSettingsController next=controller(file,c,gate,factory);next.check();phase(next,PairingSettingsController.Phase.WAITING_AGENT);
        next.check();phase(next,PairingSettingsController.Phase.WAITING_OWNER);uncertain(()->next.confirm(true));phase(next,PairingSettingsController.Phase.CONFIRM_UNCERTAIN);
        PairingSettingsController cold=controller(file,c,gate,factory);cold.check();phase(cold,PairingSettingsController.Phase.ACTIVE);
        ConfiguredAgentEnrollment.Client paired=factory.fresh(ORIGIN,c);
        ConfiguredAgentTransport.Pairing pairing=paired.pairing(cold.confirmedSlotForFreshCheck().slot(),true);
        AgentTranscriptHandoff.Authority owner=(selection,recipient)->selection==s&&recipient==c;
        ConfiguredAgentTransport transport=new ConfiguredAgentTransport(pairing,s,owner,new SelectedTranscriptDispatchFence(),
            (o,op,t,raw,max,cancel)->{
                byte[] got=exchange(o,ConfiguredAgentEnrollment.TRANSPORT+op,t,raw,NativeTimeline.digest(AgentTranscriptHandoff.parseCanonical(raw,128*1024)),cancel);
                if(got.length>max)throw new IOException();return got;
            });
        AgentTranscriptHandoff.Store results=new AgentTranscriptHandoff.Store(root.toFile());results.initialize();
        JSONObject r=AgentTranscriptHandoff.send(s,c,AgentTranscriptHandoff.Consent.explicit(s,c,true),owner,transport,results);
        JSONObject result=AgentTranscriptHandoff.pull(s,c,r,owner,transport,results);
        if(result==null||!NativeTimeline.canonical(result).equals(NativeTimeline.canonical(new AgentTranscriptHandoff.Store(root.toFile()).read(s,c,r,owner))))throw new IOException();
        paired.retire();
        uncertain(()->cold.disconnect(true));phase(cold,PairingSettingsController.Phase.CANCEL_UNCERTAIN);
        PairingSettingsController revoked=controller(file,c,gate,factory);revoked.check();phase(revoked,PairingSettingsController.Phase.CANCELED);
        if(revoked.view().connectedLastVerified)throw new IOException();
        System.out.println("SETTINGS_ENROLLMENT_UNKNOWN_COLD_REVOKE:PASS");System.out.flush();
    }
}
