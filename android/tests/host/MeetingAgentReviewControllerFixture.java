package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.MeetingAgentRecipientRoute.*;
import static com.inpersonmeetkit.app.MeetingAgentReviewController.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Base64;

/** Synthetic process bridge only. Parent fixture hosts actual local ASGI.
 * No real credentials, meeting, network or product registration. */
final class MeetingAgentReviewControllerFixture {
    static final String TEXT="Synthetic decision: verify the backup before release.";
    static final String RESULT="Synthetic review: verify backup before release.";
    static class Local implements Host{
        final BufferedReader in;Preview route;boolean live=true;
        Local(BufferedReader input){in=input;}
        public boolean fast(){return live;}
        public boolean current(){return live;}
        public boolean publish(Runnable action){if(!live)return false;action.run();return live;}
        Outcome ask(String op)throws Exception{
            System.out.println(op);System.out.flush();
            String answer=in.readLine();
            if("READY".equals(answer))return Outcome.ready();
            if("PENDING".equals(answer))return Outcome.pending();
            if(answer!=null&&answer.startsWith("RESULT:")&&answer.length()<1024){
                String value=new String(Base64.getDecoder().decode(answer.substring(7)),StandardCharsets.UTF_8);
                if(!RESULT.equals(value))throw new IOException("fixture_result");
                return Outcome.result(value);
            }
            throw new IOException("fixture_held");
        }
        public Outcome load()throws Exception{return ask("LOAD");}
        public Outcome send(Confirmation confirmation)throws Exception{
            if(!confirmation.consume(route))throw new IOException("fixture_held");
            return ask("SEND");
        }
        public Outcome check()throws Exception{return ask("CHECK");}
        public void retire(){live=false;}
    }
    static void need(boolean x){if(!x)throw new AssertionError();}
    static void finish(MeetingAgentReviewController c,Ticket t){need(t!=null&&c.complete(c.execute(t)));}
    public static void main(String[] args)throws Exception{
        if(args.length!=5)throw new IOException("fixture_args");
        Selection s=new Selection(MeetingAgentRecipientRouteTest.id(1),args[1],MeetingAgentRecipientRouteTest.sha('a'),MeetingAgentRecipientRouteTest.sha('b'));
        Recipient r=new Recipient(s.owner,args[2],args[3],args[4],7);
        Local h=new Local(new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8)));
        boolean initiated=args[0].startsWith("initiated");
        h.route=MeetingAgentRecipientRoute.preview(s,initiated?Origin.VERIFIED_AGENT_INITIATED:Origin.ORDINARY,r,
                initiated?new Initiation(s.meeting,MeetingAgentRecipientRouteTest.sha('c'),r):null,(a,b,i)->h.live);
        MeetingAgentReviewController c=new MeetingAgentReviewController(h.route,"Verified synthetic recipient",TEXT,h);
        finish(c,c.load());
        if(args[0].endsWith("cold")){
            need(c.view().phase==Phase.RESULT&&RESULT.equals(c.view().result));System.out.println("COLD_VISIBLE");
        }else{
            need(c.view().canPreview()&&c.preview()&&r.principal.equals(c.view().verifiedPrincipal)&&TEXT.equals(c.view().preview));
            need(c.confirm(false)==null);c.cancelPreview();need(c.view().canPreview()&&c.preview());
            System.out.println("PREVIEW_VISIBLE");System.out.flush();
            need("CONFIRM".equals(h.in.readLine()));
            finish(c,c.confirm(true));need(c.view().phase==Phase.PENDING);
            finish(c,c.check());need(c.view().phase==Phase.RESULT&&RESULT.equals(c.view().result));System.out.println("RESULT_VISIBLE");
        }
        System.out.flush();
        need("REVOKE".equals(h.in.readLine()));h.live=false;
        need(c.view().phase==Phase.RETIRED&&c.view().result.isEmpty()&&c.view().destination.isEmpty());
        System.out.println("RETIRED_CLEAR");
    }
}
