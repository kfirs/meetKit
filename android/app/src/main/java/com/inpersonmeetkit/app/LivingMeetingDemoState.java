package com.inpersonmeetkit.app;

import java.util.*;

/** Fictional, memory-only presentation model. Never a production capture/report authority. */
final class LivingMeetingDemoState {
    enum Phase {IDLE, RECORDING, PAUSED, SEALED}
    enum Screen {HOME, SETTINGS, AGENTS, CONSENT, CAPTURE, REPLAY, ACTION}
    enum Timing {EXACT_FIXTURE, APPROXIMATE_SAMPLE, BREAK}
    enum Kind {PHOTO, NOTE, HIGHLIGHT}
    enum Agent {LOCAL("Local only"), REVIEW("Review sample agent"), DOT("Dot (sample)"), PROJECT("Project Assistant (sample)");
        final String label;Agent(String label){this.label=label;}}
    enum Origin {OWNER, AGENT_REQUESTED}
    enum Report {NOT_STARTED, PREPARING, READY}
    enum Handoff {IDLE, REQUESTED, ACCEPTED, REVIEWING, INSIGHTS_READY}
    enum DraftStatus {UNREVIEWED, REVIEWED_LOCAL, DISMISSED_LOCAL}
    static final long PRESET_ACTIVE=1458000L,BREAK_AT=1268000L,BREAK_DURATION=120000L;
    static final class Moment {
        final String id,label,quote;final Kind kind;final long activeMs,wallMs;final Timing timing;
        Moment(String id,Kind kind,String label,long active,long wall,Timing timing,String quote){this.id=id;this.kind=kind;this.label=label;activeMs=active;wallMs=wall;this.timing=timing;this.quote=quote;}
        String timingText(){return timing==Timing.BREAK?"During sample break":timing==Timing.APPROXIMATE_SAMPLE?"Approximate sample time":"Exact fictional fixture";}
        String kindText(){return kind==Kind.PHOTO?"Photo":kind==Kind.NOTE?"Note":"Highlight";}
    }
    static final class Interval {final long start,end;Interval(long start,long end){this.start=start;this.end=end;}}
    static final class Clock {final long active,wall,breaks,liveBreak;Clock(long a,long w,long b){active=a;wall=w;breaks=Math.max(0,w-a);liveBreak=Math.max(0,b);}}
    static final class Clip {final long start,end;Clip(long a,long b){start=a;end=b;}long clamp(long value){return Math.max(start,Math.min(end,value));}}
    private Phase phase=Phase.IDLE;private Screen screen=Screen.HOME;private Agent agent=Agent.LOCAL,defaultAgent=Agent.REVIEW,initiatingAgent=Agent.LOCAL,handoffAgent=Agent.LOCAL;
    private Origin origin=Origin.OWNER;private final EnumSet<Agent> configured=EnumSet.of(Agent.REVIEW);
    private Report report=Report.NOT_STARTED;private Handoff handoff=Handoff.IDLE;
    private boolean consent,autoHandoff;private String title="Product design workshop";
    private long active,wall,anchor=-1,segmentStart=-1,breakStart=-1,previewPosition,previewAnchor,reportAt,handoffAt;
    private int sequence;
    private final ArrayList<Moment> moments=new ArrayList<>();private final ArrayList<Interval> segments=new ArrayList<>(),breaks=new ArrayList<>();
    private String selectedId;private boolean previewPlaying;
    private String draftTitle="Validate onboarding flow",draftText="Review the sign-up → onboarding → activation path and validate the proposed changes before building more features.";
    private DraftStatus draftStatus=DraftStatus.UNREVIEWED;
    Phase phase(){return phase;}Screen screen(){return screen;}boolean consent(){return consent;}String title(){return title;}
    Agent agent(){return agent;}Agent defaultAgent(){return defaultAgent;}Origin origin(){return origin;}Agent initiatingAgent(){return initiatingAgent;}Agent handoffAgent(){return handoffAgent;}
    Set<Agent> configuredAgents(){return Collections.unmodifiableSet(EnumSet.copyOf(configured));}boolean autoHandoff(){return autoHandoff;}Report report(){return report;}Handoff handoff(){return handoff;}
    String draftTitle(){return draftTitle;}String draftText(){return draftText;}DraftStatus draftStatus(){return draftStatus;}
    List<Moment> moments(){return Collections.unmodifiableList(new ArrayList<>(moments));}
    boolean live(){return phase==Phase.RECORDING||phase==Phase.PAUSED;}
    boolean previewPlaying(){return previewPlaying;}
    Clock clock(long now){long delta=anchor<0?0:Math.max(0,now-anchor),a=active+(phase==Phase.RECORDING?delta:0),w=wall+(live()?delta:0);return new Clock(a,w,phase==Phase.PAUSED?w-breakStart:0);}
    private void checkpoint(long now){Clock c=clock(now);active=c.active;wall=c.wall;anchor=Math.max(anchor,now);}
    boolean openConsent(){if(phase!=Phase.IDLE)return false;if(screen!=Screen.CONSENT){origin=Origin.OWNER;initiatingAgent=Agent.LOCAL;agent=defaultAgent;autoHandoff=false;consent=false;}screen=Screen.CONSENT;return true;}
    boolean openAgentRequest(Agent initiator){if(phase!=Phase.IDLE||!configured.contains(initiator))return false;origin=Origin.AGENT_REQUESTED;initiatingAgent=initiator;agent=initiator;autoHandoff=false;consent=false;screen=Screen.CONSENT;return true;}
    boolean configureAgent(Agent value){return screen==Screen.AGENTS&&value!=null&&value!=Agent.LOCAL&&configured.add(value);}
    boolean chooseDefaultAgent(Agent value){if(screen!=Screen.AGENTS||!configured.contains(value))return false;defaultAgent=value;return true;}
    void setConsent(boolean value){if(phase==Phase.IDLE&&screen==Screen.CONSENT)consent=value;}
    void setTitle(String value){if(phase==Phase.IDLE&&screen==Screen.CONSENT)title=bound(value,120);}
    void chooseAgent(Agent value){if(phase==Phase.IDLE&&screen==Screen.CONSENT&&origin==Origin.OWNER&&(value==Agent.LOCAL||configured.contains(value))){agent=value;autoHandoff=false;}}
    void setAutoHandoff(boolean value){if(phase==Phase.IDLE&&screen==Screen.CONSENT)autoHandoff=value&&agent!=Agent.LOCAL;}
    boolean start(long now){
        if(phase!=Phase.IDLE||screen!=Screen.CONSENT||!consent)return false;
        phase=Phase.RECORDING;screen=Screen.CAPTURE;title=title.trim();if(title.isEmpty())title="Product design workshop";
        active=PRESET_ACTIVE;wall=active+BREAK_DURATION;anchor=now;segmentStart=BREAK_AT;
        segments.add(new Interval(0,BREAK_AT));breaks.add(new Interval(BREAK_AT,BREAK_AT+BREAK_DURATION));
        moments.add(new Moment("note-1",Kind.NOTE,"Check launch assumptions",407000,407000,Timing.EXACT_FIXTURE,null));
        moments.add(new Moment("photo-1",Kind.PHOTO,"Product flow whiteboard",1142000,1142000,Timing.EXACT_FIXTURE,"Let’s validate onboarding first."));
        moments.add(new Moment("note-2",Kind.NOTE,"Decision · test onboarding",1292000,1412000,Timing.EXACT_FIXTURE,"Validate the flow before adding more features."));
        return true;
    }
    boolean pause(long now){if(phase!=Phase.RECORDING||screen!=Screen.CAPTURE)return false;checkpoint(now);segments.add(new Interval(segmentStart,active));segmentStart=-1;breakStart=wall;phase=Phase.PAUSED;return true;}
    boolean resume(long now){if(phase!=Phase.PAUSED||screen!=Screen.CAPTURE)return false;checkpoint(now);breaks.add(new Interval(breakStart,wall));breakStart=-1;segmentStart=active;phase=Phase.RECORDING;return true;}
    Moment add(Kind kind,String value,long now){
        if(kind==null||!live()||screen!=Screen.CAPTURE||moments.size()>=50)return null;
        String label=bound(value,240).trim();if(label.isEmpty())return null;Clock c=clock(now);
        Moment m=new Moment("demo-"+(++sequence),kind,label,c.active,c.wall,phase==Phase.PAUSED?Timing.BREAK:Timing.APPROXIMATE_SAMPLE,null);moments.add(m);return m;
    }
    boolean finish(long now){
        if(!live()||screen!=Screen.CAPTURE)return false;checkpoint(now);
        if(phase==Phase.RECORDING)segments.add(new Interval(segmentStart,active));else breaks.add(new Interval(breakStart,wall));
        phase=Phase.SEALED;screen=Screen.REPLAY;anchor=-1;segmentStart=-1;breakStart=-1;report=Report.PREPARING;reportAt=now;selectedId="photo-1";previewPosition=1142000;return true;
    }
    /** Only deterministic presentation time. A real report/agent UI must render actual acknowledged events. */
    boolean advance(long now){
        boolean changed=false;if(report==Report.PREPARING&&now-reportAt>=1100){report=Report.READY;changed=true;if(autoHandoff&&configured.contains(agent)){handoffAgent=agent;handoff=Handoff.REQUESTED;handoffAt=now;}}
        if(handoff==Handoff.REQUESTED&&now-handoffAt>=900){handoff=Handoff.ACCEPTED;handoffAt=now;changed=true;}
        else if(handoff==Handoff.ACCEPTED&&now-handoffAt>=900){handoff=Handoff.REVIEWING;handoffAt=now;changed=true;}
        else if(handoff==Handoff.REVIEWING&&now-handoffAt>=1100){handoff=Handoff.INSIGHTS_READY;changed=true;}
        return changed;
    }
    boolean send(Agent selected,boolean scopeConfirmed,long now){
        if(phase!=Phase.SEALED||report!=Report.READY||handoff!=Handoff.IDLE||!configured.contains(selected)||!scopeConfirmed||(origin==Origin.AGENT_REQUESTED&&selected!=initiatingAgent))return false;
        handoffAgent=selected;handoff=Handoff.REQUESTED;handoffAt=now;return true;
    }
    boolean navigate(Screen target){
        if(target==Screen.HOME||target==Screen.SETTINGS||target==Screen.AGENTS){stopPreview();screen=target;return true;}
        if(target==Screen.CONSENT)return openConsent();
        if(target==Screen.CAPTURE&&live()){stopPreview();screen=target;return true;}
        if(target==Screen.REPLAY&&phase==Phase.SEALED){stopPreview();screen=target;return true;}
        if(target==Screen.ACTION&&handoff==Handoff.INSIGHTS_READY){stopPreview();screen=target;return true;}
        return false;
    }
    Moment moment(String id){for(Moment m:moments)if(m.id.equals(id))return m;return null;}
    Moment selected(){return moment(selectedId);}
    boolean select(String id){Moment m=moment(id);if(phase!=Phase.SEALED||report!=Report.READY||m==null)return false;screen=Screen.REPLAY;stopPreview();selectedId=id;previewPosition=m.activeMs;return true;}
    Clip selectedClip(){
        Moment m=selected();if(phase!=Phase.SEALED||report!=Report.READY||screen!=Screen.REPLAY||m==null||m.timing!=Timing.EXACT_FIXTURE||m.quote==null)return null;
        for(Interval seg:segments)if(m.activeMs>=seg.start&&m.activeMs<seg.end)return new Clip(Math.max(seg.start,m.activeMs-15000),Math.min(seg.end,m.activeMs+15000));return null;
    }
    long previewPosition(){return previewPosition;}
    boolean seek(long target,long now){Clip c=selectedClip();if(c==null)return false;previewPosition=c.clamp(target);previewAnchor=now;if(previewPosition==c.end)previewPlaying=false;return true;}
    boolean togglePreview(long now){Clip c=selectedClip();if(c==null)return false;if(previewPlaying){tickPreview(now);previewPlaying=false;}else{if(previewPosition>=c.end)previewPosition=c.start;previewAnchor=now;previewPlaying=true;}return true;}
    void tickPreview(long now){Clip c=selectedClip();if(!previewPlaying||c==null)return;previewPosition=c.clamp(previewPosition+Math.max(0,now-previewAnchor));previewAnchor=now;if(previewPosition>=c.end)previewPlaying=false;}
    void stopPreview(){previewPlaying=false;}
    boolean keepDraft(String heading,String body){
        if(handoff!=Handoff.INSIGHTS_READY||screen!=Screen.ACTION||draftStatus==DraftStatus.DISMISSED_LOCAL)return false;
        String a=bound(heading,120).trim(),b=bound(body,1000).trim();if(a.isEmpty()||b.isEmpty())return false;draftTitle=a;draftText=b;draftStatus=DraftStatus.REVIEWED_LOCAL;return true;
    }
    boolean dismissDraft(){if(handoff!=Handoff.INSIGHTS_READY||screen!=Screen.ACTION)return false;draftStatus=DraftStatus.DISMISSED_LOCAL;return true;}
    boolean canReset(){return phase==Phase.SEALED||phase==Phase.IDLE;}
    LivingMeetingDemoState resetMeeting(){if(!canReset())return this;LivingMeetingDemoState fresh=new LivingMeetingDemoState();fresh.configured.addAll(configured);fresh.defaultAgent=defaultAgent;return fresh;}
    static String format(long ms){long sec=Math.max(0,ms)/1000,h=sec/3600,m=sec/60%60,s=sec%60;return (h>0?h+":":"")+String.format(Locale.ROOT,"%02d:%02d",m,s);}
    private static String bound(String value,int max){String v=value==null?"":value;return v.substring(0,Math.min(v.length(),max));}
}
