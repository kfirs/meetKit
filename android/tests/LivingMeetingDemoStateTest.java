package com.inpersonmeetkit.app;
import static com.inpersonmeetkit.app.LivingMeetingDemoState.*;
public final class LivingMeetingDemoStateTest {
    private static int checks;
    private static void check(boolean b,String name){checks++;if(!b)throw new AssertionError(name);}
    private static void ready(LivingMeetingDemoState s,long finishAt){check(s.finish(finishAt),"fixture sealed");check(s.selectedClip()!=null,"local evidence immediately available after seal");}
    public static void main(String[] args){
        LivingMeetingDemoState s=new LivingMeetingDemoState();
        check(s.defaultAgent()==Agent.REVIEW&&s.configuredAgents().size()==1,"one default configured agent");
        check(s.history(0).size()==2&&s.history(0).get(0).handoff==Handoff.INSIGHTS_READY&&s.history(0).get(1).handoff==Handoff.IDLE,"two seeded historical meetings");
        int returnedId=s.history(0).get(0).id, localId=s.history(0).get(1).id;
        LivingMeetingDemoState returned=s.openMeeting(returnedId);check(returned.title().equals("Product review")&&returned.navigate(Screen.ACTION)&&returned.insightHeading().contains("activation"),"returned history and unique insight");
        returned.navigate(Screen.HOME);LivingMeetingDemoState local=returned.openMeeting(localId);check(local.title().equals("Launch checklist")&&local.handoff()==Handoff.IDLE&&!local.navigate(Screen.ACTION),"local history has no fabricated insight");
        check(local.select("note-2")&&local.selected().label.contains("checks"),"per-meeting notes not shared");local.navigate(Screen.HOME);s=local.resetMeeting();
        check(!s.openAgentRequest(Agent.DOT),"unconfigured initiator not accepted");
        check(s.navigate(Screen.SETTINGS)&&s.navigate(Screen.AGENTS),"settings separate");
        check(s.configureAgent(Agent.DOT)&&s.configureAgent(Agent.PROJECT),"configured entries added");
        check(s.chooseDefaultAgent(Agent.PROJECT),"default chosen");
        check(s.openConsent()&&s.agent()==Agent.PROJECT&&!s.autoHandoff(),"owner sees default but transfer off");
        check(!s.start(1000),"no start without consent");s.setConsent(true);check(s.start(1000),"explicit sample start");
        check(s.clock(2000).active==PRESET_ACTIVE+1000,"active timer");
        check(s.navigate(Screen.SETTINGS)&&s.navigate(Screen.AGENTS)&&s.chooseDefaultAgent(Agent.REVIEW),"change future default independently");
        check(s.agent()==Agent.PROJECT&&s.navigate(Screen.CAPTURE),"active meeting choice stays fixed");
        int liveId=s.history(2000).get(0).id;s.navigate(Screen.HOME);LivingMeetingDemoState archived=s.openMeeting(returnedId);check(!archived.canNewMeeting(),"previous meeting preserves active capture, no second start");archived.navigate(Screen.HOME);s=archived.openMeeting(liveId);check(s.phase()==Phase.RECORDING&&s.screen()==Screen.CAPTURE,"return to live sample");
        check(s.pause(2000),"pause");check(s.clock(9000).active==PRESET_ACTIVE+1000,"pause freezes active");
        check(s.clock(9000).liveBreak==7000,"break grows");
        Moment breakNote=s.add(Kind.NOTE,"Fictional break",9000);check(breakNote.timing==Timing.BREAK&&breakNote.quote==null,"break moment not audio");
        check(s.resume(9000),"resume");
        Moment photo=s.add(Kind.PHOTO,"Sample photo",10000);check(photo.timing==Timing.APPROXIMATE_SAMPLE,"new photo approximate");
        ready(s,11000);check(s.handoff()==Handoff.IDLE,"manual mode stays local");
        check(s.select(breakNote.id)&&s.selectedClip()==null,"break no linked audio");
        check(s.select(photo.id)&&s.selectedClip()==null,"approximate photo no exact clip");
        check(s.select("photo-1")&&s.selectedClip()!=null,"exact fictional photo clip");
        Clip c=s.selectedClip();s.seek(c.end+50000,13000);check(s.previewPosition()==c.end,"seek clamped");
        check(s.togglePreview(13000)&&s.previewPosition()==c.start,"silent preview restarts locally");
        s.tickPreview(13000+40000);check(!s.previewPlaying()&&s.previewPosition()==c.end,"silent preview stops");
        check(!s.send(Agent.DOT,false,15000),"manual send requires scope confirmation");
        check(s.send(Agent.DOT,true,15000)&&s.handoff()==Handoff.REQUESTED&&s.handoffAgent()==Agent.DOT,"manual configured sender");
        check(!s.navigate(Screen.ACTION),"no fabricated returned insight before receipt");
        s.advance(15900);check(s.handoff()==Handoff.ACCEPTED,"fictional acceptance");
        s.advance(16800);check(s.handoff()==Handoff.REVIEWING,"fictional reviewing");
        s.advance(17900);check(s.handoff()==Handoff.INSIGHTS_READY&&s.navigate(Screen.ACTION),"fictional insights delivered");
        check(!s.keepDraft("","text"),"empty draft rejected");check(s.keepDraft("Demo task","Demo description"),"keep local draft");
        check(s.draftStatus()==DraftStatus.REVIEWED_LOCAL,"reviewed local only");
        check(s.dismissDraft()&&!s.keepDraft("Reopen","text"),"dismissed remains dismissed");
        int completedId=s.history(17900).get(0).id; s=s.resetMeeting();check(s.defaultAgent()==Agent.REVIEW&&s.configuredAgents().contains(Agent.DOT),"meeting reset preserves demo settings");
        LivingMeetingDemoState completed=s.openMeeting(completedId);check(completed.draftStatus()==DraftStatus.DISMISSED_LOCAL&&completed.handoffAgent()==Agent.DOT,"review history and destination retained");completed.navigate(Screen.HOME);s=completed.resetMeeting();check(s.openAgentRequest(Agent.DOT)&&s.agent()==Agent.DOT&&s.initiatingAgent()==Agent.DOT&&s.origin()==Origin.AGENT_REQUESTED,"verified initiating configured agent");
        check(!s.start(20000),"agent request not silent start");s.chooseAgent(Agent.PROJECT);check(s.agent()==Agent.DOT,"initiator fixed");
        s.setConsent(true);check(s.start(20000),"agent sample still explicit");ready(s,23000);
        check(s.handoff()==Handoff.IDLE&&!s.autoHandoff(),"agent request does not silently share");
        check(!s.send(Agent.PROJECT,true,24500),"cannot route initiating agent response elsewhere");
        check(s.send(Agent.DOT,true,24500),"confirmed send back to initiator");
        s=s.resetMeeting();check(s.openConsent(),"new owner sample");s.chooseAgent(Agent.LOCAL);s.setAutoHandoff(true);check(!s.autoHandoff(),"local only cannot auto transfer");
        s.chooseAgent(Agent.PROJECT);s.setAutoHandoff(true);s.setConsent(true);check(s.start(30000),"explicit opted-in sample");
        ready(s,31000);check(s.handoff()==Handoff.REQUESTED&&s.handoffAgent()==Agent.PROJECT,"automatic synthetic handoff uses selected configured agent");
        s=s.resetMeeting();check(s.openAgentRequest(Agent.DOT),"verified configured initiating request");s.setAutoHandoff(true);check(!s.start(40000),"opt-in alone never starts agent-requested capture");s.setConsent(true);check(s.start(40000),"consented agent-requested sample");ready(s,41000);check(s.handoff()==Handoff.REQUESTED&&s.handoffAgent()==Agent.DOT,"opted-in return goes only to initiating agent");
        check(s.history(42000).size()==6,"all completed meetings retained");
        s.navigate(Screen.HOME);LivingMeetingDemoState earlier=s.openMeeting(returnedId);check(earlier.handoffAgent()==Agent.REVIEW&&earlier.insightHeading().contains("activation"),"later handoff never changes prior recipient or insight");
        System.out.println("LivingMeetingDemoState: "+checks+" checks passed; fictional state only.");
    }
}
