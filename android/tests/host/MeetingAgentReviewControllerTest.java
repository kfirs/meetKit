package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.MeetingAgentRecipientRoute.*;
import static com.inpersonmeetkit.app.MeetingAgentReviewController.*;
final class MeetingAgentReviewControllerTest {
    static int checks;
    static void yes(boolean b){if(!b)throw new AssertionError("check "+checks);checks++;}
    static final Selection selected;
    static final Recipient recipient;
    static {try{
        selected=new Selection(MeetingAgentRecipientRouteTest.id(1),MeetingAgentRecipientRouteTest.id(2),MeetingAgentRecipientRouteTest.sha('a'),MeetingAgentRecipientRouteTest.sha('b'));
        recipient=new Recipient(MeetingAgentRecipientRouteTest.id(1),MeetingAgentRecipientRouteTest.id(3),"fixture:alpha",MeetingAgentRecipientRouteTest.id(4),7);
    }catch(Exception e){throw new ExceptionInInitializerError(e);}}
    static final class DurableFixture {boolean pending;String returned;int sends,loads,checks;}
    static final class HostFixture implements Host {
        final DurableFixture durable;Preview route;boolean current=true,fast=true,uncertain=false,retireDuringCheck=false;
        boolean duplicateCallback=false,defer=false;Runnable late;int retired;
        HostFixture(DurableFixture d){durable=d;}
        public boolean fast(){return fast;}
        public boolean current(){return current;}
        public boolean publish(Runnable action){if(defer){late=action;return false;}action.run();if(duplicateCallback)action.run();return true;}
        public Outcome load()throws Exception{
            durable.loads++;
            return durable.returned!=null?Outcome.result(durable.returned):durable.pending?Outcome.pending():Outcome.ready();
        }
        public Outcome send(Confirmation proof)throws Exception{
            yes(proof!=null&&proof.consume(route)&&!proof.consume(route));
            durable.sends++;durable.pending=true;
            if(uncertain)throw new java.io.IOException();
            return Outcome.pending();
        }
        public Outcome check()throws Exception{
            durable.checks++;
            if(retireDuringCheck){current=false;fast=false;}
            return durable.returned==null?Outcome.pending():Outcome.result(durable.returned);
        }
        public void retire(){retired++;fast=false;current=false;}
    }
    static MeetingAgentReviewController bind(HostFixture host)throws Exception{
        host.route=MeetingAgentRecipientRoute.preview(selected,Origin.ORDINARY,recipient,null,(s,r,i)->host.current);
        return new MeetingAgentReviewController(host.route,"Synthetic reviewer","Selected synthetic transcript only.",host);
    }
    static void finish(MeetingAgentReviewController c,Ticket t){yes(t!=null);yes(c.complete(c.execute(t)));}
    public static void main(String[] args)throws Exception{
        DurableFixture d=new DurableFixture();HostFixture h=new HostFixture(d);MeetingAgentReviewController c=bind(h);
        yes(c.view().phase==Phase.HELD&&d.sends==0);
        yes(c.check()==null&&c.confirm(true)==null);
        finish(c,c.load());yes(d.loads==1&&c.view().canPreview()&&c.view().destination.equals("Synthetic reviewer"));
        yes(c.preview());yes(c.view().canConfirm()&&c.view().verifiedPrincipal.equals("fixture:alpha")&&c.view().preview.equals("Selected synthetic transcript only."));
        yes(c.confirm(false)==null&&d.sends==0);c.cancelPreview();yes(!c.view().canConfirm()&&c.view().preview.isEmpty()&&d.sends==0);
        yes(c.preview());Ticket t=c.confirm(true);yes(t!=null&&c.confirm(true)==null&&c.view().preview.isEmpty()&&d.sends==0);
        Completion sent=c.execute(t);yes(c.execute(t)==null&&d.sends==1);yes(c.complete(sent));yes(!c.complete(sent)&&c.view().phase==Phase.PENDING);
        d.returned="Review required: Verify backup.";finish(c,c.check());yes(c.view().result.equals(d.returned)&&d.checks==1);
        c.retire();yes(c.view().phase==Phase.RETIRED&&c.view().result.isEmpty()&&c.view().destination.isEmpty()&&h.retired==1);
        HostFixture cold=new HostFixture(d);MeetingAgentReviewController reopened=bind(cold);
        finish(reopened,reopened.load());yes(reopened.view().phase==Phase.RESULT&&reopened.view().result.equals(d.returned)&&d.sends==1);
        Ticket checking=reopened.check();cold.retireDuringCheck=true;Completion stale=reopened.execute(checking);
        yes(!reopened.complete(stale)&&reopened.view().phase==Phase.RETIRED&&reopened.view().result.isEmpty());
        cold.fast=true;cold.current=true;yes(reopened.view().phase==Phase.RETIRED&&!reopened.view().canConfirm());
        HostFixture lost=new HostFixture(new DurableFixture());MeetingAgentReviewController unknown=bind(lost);
        finish(unknown,unknown.load());yes(unknown.preview());lost.uncertain=true;finish(unknown,unknown.confirm(true));
        yes(unknown.view().phase==Phase.UNKNOWN&&!unknown.view().canPreview()&&!unknown.view().canCheck()&&lost.durable.sends==1);
        HostFixture canceled=new HostFixture(new DurableFixture());MeetingAgentReviewController revoked=bind(canceled);
        finish(revoked,revoked.load());yes(revoked.preview());Ticket staleSend=revoked.confirm(true);revoked.retire();
        yes(revoked.execute(staleSend)==null&&canceled.durable.sends==0);
        HostFixture delayed=new HostFixture(new DurableFixture());MeetingAgentReviewController deferred=bind(delayed);
        delayed.defer=true;yes(deferred.load()==null);delayed.late.run();yes(deferred.view().phase==Phase.RETIRED);
        HostFixture twice=new HostFixture(new DurableFixture());MeetingAgentReviewController duplicate=bind(twice);twice.duplicateCallback=true;
        finish(duplicate,duplicate.load());yes(twice.durable.loads==1);
        HostFixture routeRetired=new HostFixture(d);MeetingAgentReviewController old=bind(routeRetired);finish(old,old.load());
        yes(old.view().phase==Phase.RESULT);routeRetired.route.retire();yes(old.view().phase==Phase.RETIRED&&old.view().result.isEmpty());
        System.out.println("MEETING_AGENT_REVIEW_CONTROLLER_PASS:"+checks);
    }
}
