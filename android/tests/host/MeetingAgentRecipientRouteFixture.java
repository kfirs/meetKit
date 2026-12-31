package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.MeetingAgentRecipientRoute.*;
/** Fixed synthetic host CLI, no app/runtime authority or network. */
final class MeetingAgentRecipientRouteFixture {
    public static void main(String[] args)throws Exception{
        if(args.length!=6)throw new IllegalArgumentException("fixture_arguments");
        Selection s=new Selection(MeetingAgentRecipientRouteTest.id(1),args[1],args[2],args[3]);
        Recipient a=new Recipient(s.owner,MeetingAgentRecipientRouteTest.id(3),"fixture:alpha",args[4],7);
        Recipient b=new Recipient(s.owner,MeetingAgentRecipientRouteTest.id(5),"fixture:beta",args[5],8);
        boolean initiated=args[0].startsWith("initiated");
        Recipient shown=args[0].endsWith("beta")?b:a;
        Initiation launch=initiated?new Initiation(s.meeting,MeetingAgentRecipientRouteTest.sha('c'),a):null;
        try{
            Preview p=preview(s,initiated?Origin.VERIFIED_AGENT_INITIATED:Origin.ORDINARY,shown,launch,(x,y,i)->true);
            if(!p.confirm(s,shown,!args[0].endsWith("preview")))throw new java.io.IOException("fixture_hold");
            System.out.println(p.recipient.config+" "+p.recipient.principal+" "+p.recipient.enrollment);
        }catch(java.io.IOException held){System.out.println("HOLD");}
    }
}
