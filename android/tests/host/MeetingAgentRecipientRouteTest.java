package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.MeetingAgentRecipientRoute.*;
final class MeetingAgentRecipientRouteTest {
    private static int checks;
    private static void yes(boolean b){if(!b)throw new AssertionError();checks++;}
    interface Attempt {void run()throws Exception;}
    static void denied(Attempt x)throws Exception{try{x.run();throw new AssertionError();}catch(java.io.IOException ok){checks++;}}
    static String id(int i){return String.format("00000000-0000-4000-8000-%012d",i);}
    static String sha(char c){char[] a=new char[64];java.util.Arrays.fill(a,c);return new String(a);}
    public static void main(String[] args)throws Exception {
        Selection selected=new Selection(id(1),id(2),sha('a'),sha('b'));
        Recipient a=new Recipient(id(1),id(3),"fixture:alpha",id(4),7);
        Recipient b=new Recipient(id(1),id(5),"fixture:beta",id(6),8);
        Recipient otherOwner=new Recipient(id(9),id(3),"fixture:alpha",id(4),7);
        Recipient changedRevision=new Recipient(id(1),id(3),"fixture:alpha",id(4),8);
        Initiation launch=new Initiation(selected.meeting,sha('c'),a);
        final boolean[] live={true};Current host=(s,r,i)->live[0];
        Preview ordinary=preview(selected,Origin.ORDINARY,b,null,host);
        yes(!ordinary.confirm(selected,b,false));yes(!ordinary.confirm(selected,a,true));
        yes(!ordinary.confirm(new Selection(id(1),id(2),sha('a'),sha('d')),b,true));
        yes(ordinary.confirm(selected,b,true));yes(!ordinary.confirm(selected,b,true));
        denied(()->preview(selected,Origin.ORDINARY,a,launch,host));
        denied(()->preview(selected,Origin.VERIFIED_AGENT_INITIATED,b,launch,host));
        denied(()->preview(selected,Origin.VERIFIED_AGENT_INITIATED,changedRevision,launch,host));
        denied(()->preview(selected,Origin.VERIFIED_AGENT_INITIATED,a,null,host));
        denied(()->preview(selected,Origin.ORDINARY,otherOwner,null,host));
        denied(()->preview(new Selection(id(1),id(8),sha('a'),sha('b')),Origin.VERIFIED_AGENT_INITIATED,a,launch,host));
        Preview initiated=preview(selected,Origin.VERIFIED_AGENT_INITIATED,a,launch,host);
        yes(initiated.confirm(selected,a,true));live[0]=false;yes(!initiated.current());
        live[0]=true;yes(!initiated.current()); // retired cannot revive
        Preview canceled=preview(selected,Origin.ORDINARY,b,null,host);canceled.retire();yes(!canceled.confirm(selected,b,true));
        final int[] calls={0};Current lossAfterCheck=(s,r,i)->++calls[0]<3;
        Preview race=preview(selected,Origin.ORDINARY,a,null,lossAfterCheck);
        yes(!race.confirm(selected,a,true));yes(!race.current());
        denied(()->preview(selected,Origin.ORDINARY,a,null,(s,r,i)->false));
        final boolean[] interrupted={false};Preview uncertain=preview(selected,Origin.ORDINARY,a,null,(s,r,i)->{if(interrupted[0])throw new java.io.IOException("fixture");return true;});
        interrupted[0]=true;denied(()->uncertain.confirm(selected,a,true));interrupted[0]=false;yes(!uncertain.current());
        System.out.println("MEETING_AGENT_ROUTE_PASS:"+checks);
    }
}
