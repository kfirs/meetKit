/* Synthetic presentation state only: independent from CaptureService and I/O.
   Native ports can map this state/action contract into immutable UI snapshots. */
(function (root) {
  "use strict";
  const PRESET_ACTIVE_MS = 24 * 60 * 1000 + 18 * 1000;
  const BREAK_AT_MS = 21 * 60 * 1000 + 8 * 1000;
  const BREAK_DURATION_MS = 2 * 60 * 1000;
  const SAMPLE_AGENTS=Object.freeze({"dot-demo":"Dot (sample agent)","review-demo":"Review Assistant (sample agent)","project-demo":"Project Assistant (sample agent)"});
  const CAPTURE_DELAY_MS=700,STAGE_DELAY_MS=1100,MAX_HISTORY=12,MAX_FOLLOWUPS=4;
  const seed = [
    {id:"note-1", kind:"note", label:"Check launch assumptions", activeMs:407000, wallMs:407000, timing:"exact", quote:null},
    {id:"photo-1", kind:"photo", label:"Product flow whiteboard", activeMs:1142000, wallMs:1142000, timing:"exact", quote:"Let’s validate onboarding first."},
    {id:"note-2", kind:"note", label:"Decision · test onboarding", activeMs:1292000, wallMs:1412000, timing:"exact", quote:"Validate the flow before adding more features."},
  ];
  const clone = value => JSON.parse(JSON.stringify(value));
  const newState = (configuration={}) => ({
    version:2,mode:"synthetic_demo",phase:"idle",view:"home",title:"Product design workshop",
    history:configuration.history ? clone(configuration.history) : fixtureHistory(),
    nextMeetingId:configuration.nextMeetingId||1,meetingId:null,dateLabel:null,fixture:"workshop",
    consent:false,configuredAgents:configuration.configuredAgents ? [...configuration.configuredAgents] : ["review-demo"],
    defaultAgent:configuration.defaultAgent||"review-demo",origin:"user",initiatingAgent:null,meetingAgent:null,meetingAgents:[],
    destination:"local",autoHandoff:false,
    captureStatus:"idle",nextStageAtMs:null,handoffStatus:"idle",handoffRecipient:null,requestCount:0,
    manualRecipient:"",scopeConfirmed:false,returnView:"replay",
    activeMs:0, wallMs:0, anchorMs:null, breakStartWallMs:null,
    activeSegmentStartMs:null, segments:[], breaks:[], items:[], sequence:0, selectedId:null,
    replayOffsetMs:0,playing:false,insights:[],draft:null,followups:[],

  });
  const fixtureResults={
    workshop:{draft:{title:"Validate onboarding flow",description:"Review the sign-up → onboarding → activation path and validate the proposed changes before building more features."},
      insights:[{text:"Validate onboarding before adding more features.",evidenceId:"photo-1"},{text:"Clarify who will own the validation and when it will be completed.",evidenceId:"note-2"}]},
    planning:{draft:{title:"Confirm sprint priorities",description:"Confirm the backlog scope and identify an owner for the release checklist."},
      insights:[{text:"Keep the two agreed backlog items in the next sprint.",evidenceId:"note-1"},{text:"Confirm an owner and due date for the release checklist.",evidenceId:"note-2"}]},
    feedback:{draft:{title:"Review customer feedback themes",description:"Group the sample feedback themes and validate the suggested navigation improvements."},
      insights:[{text:"Prioritize the navigation issue mentioned in the sample feedback.",evidenceId:"note-1"},{text:"Ask for more examples before assigning a deadline.",evidenceId:"note-2"}]}
  };
  function receiveInsights(s){
    const result=fixtureResults[s.fixture]||fixtureResults.workshop;
    return {...s,insights:clone(result.insights),draft:{...result.draft,owner:null,deadline:null,status:"unreviewed"}};
  }
  function recordOf(s){
    const {history,nextMeetingId,configuredAgents,defaultAgent,...record}=s;
    return clone({...record,view:"replay",playing:false,manualRecipient:"",scopeConfirmed:false,returnView:"replay"});
  }
  function fixtureHistory(){
    const make=(id,title,dateLabel,fixture,activeMs,items,received)=>{
      let sample={...newState({history:[]}),meetingId:id,title,dateLabel,fixture,phase:"sealed",view:"replay",
        consent:true,meetingAgent:"review-demo",meetingAgents:["review-demo"],activeMs,wallMs:activeMs,
        segments:[{startMs:0,endMs:activeMs}],items,selectedId:items[0].id,replayOffsetMs:items[0].activeMs,
        captureStatus:"ready",handoffStatus:received?"insights_ready":"idle",handoffRecipient:received?"review-demo":null,requestCount:received?1:0};
      if(fixture==="workshop")sample={...sample,wallMs:activeMs+BREAK_DURATION_MS,selectedId:"photo-1",replayOffsetMs:1142000,
        segments:[{startMs:0,endMs:BREAK_AT_MS},{startMs:BREAK_AT_MS,endMs:activeMs}],
        breaks:[{activeMs:BREAK_AT_MS,startWallMs:BREAK_AT_MS,endWallMs:BREAK_AT_MS+BREAK_DURATION_MS}]};
      if(received)sample=receiveInsights(sample);
      return recordOf(sample);
    };
    const note=(id,label,ms,quote)=>({id,kind:"note",label,activeMs:ms,wallMs:ms,timing:"exact",quote});
    return [
      make("sample-workshop","Product discovery recap","Yesterday · sample","workshop",1458000,clone(seed),true),
      make("sample-planning","Sprint planning","Earlier this week · sample","planning",1080000,[
        note("note-1","Two backlog priorities",180000,"Let’s focus on the two priority items."),
        note("note-2","Release checklist owner",840000,"We still need someone to own the release checklist.")
      ],false),
      make("sample-feedback","Customer feedback session","Last week · sample","feedback",1920000,[
        note("note-1","Navigation feedback",240000,"The sample user struggled to find the next screen."),
        note("note-2","Validate more examples",1440000,"We should collect a few more examples before setting a deadline.")
      ],true)
    ];
  }
  function archive(s){
    if(s.phase!=="sealed" || !s.meetingId)return s;
    const record=recordOf(s),index=s.history.findIndex(i=>i.meetingId===s.meetingId);
    const history=index<0?[record,...s.history]:s.history.map((i,j)=>j===index?record:i);
    return {...s,history};
  }
  function snapshot(state, now) {
    const delta = state.anchorMs === null ? 0 : Math.max(0, now - state.anchorMs);
    const active = state.activeMs + (state.phase === "recording" ? delta : 0);
    const wall = state.wallMs + (["recording","paused"].includes(state.phase) ? delta : 0);
    return {activeMs:active, wallMs:wall, breakMs: wall-active, liveBreakMs: state.phase === "paused" ? wall-state.breakStartWallMs:0};
  }
  function checkpoint(state, now) {
    const clock=snapshot(state,now);
    return {...state,activeMs:clock.activeMs,wallMs:clock.wallMs,anchorMs:now};
  }
  function requestHandoff(s,recipient,now) {
    // A fixed synthetic request record; no media, user-entered note, recipient
    // account, network call or actual agent action is accessible in this demo.
    if(s.phase!=="sealed" || s.captureStatus!=="ready" || s.handoffStatus!=="idle" ||
       s.requestCount!==0 || !s.meetingAgents.includes(recipient) || (s.origin==="agent" && s.initiatingAgent!==recipient)) return s;
    return {...s,handoffStatus:"requested",handoffRecipient:recipient,requestCount:1,
      nextStageAtMs:now+STAGE_DELAY_MS,scopeConfirmed:false};
  }
  function coreReducer(s,a,now) {
    if (!a || !Number.isFinite(now)) return s;
    switch(a.type) {
      case "OPEN_CONSENT": return ["idle","sealed"].includes(s.phase) && s.history.length<MAX_HISTORY ?
        {...newState(s),view:"consent",origin:"user",initiatingAgent:null,consent:false,autoHandoff:false} : s;
      case "OPEN_AGENT_REQUEST": return ["idle","sealed"].includes(s.phase) && s.history.length<MAX_HISTORY && s.configuredAgents.includes(a.agent) ?
        {...newState(s),view:"consent",origin:"agent",initiatingAgent:a.agent,consent:false,autoHandoff:false} : s;
      case "OPEN_SETTINGS": return ["idle","sealed"].includes(s.phase) ? {...newState(s),view:"settings"} : s;
      case "OPEN_HISTORY": {
        if(!["idle","sealed"].includes(s.phase))return s;
        const record=s.history.find(i=>i.meetingId===a.id);
        return record?{...s,...clone(record),view:"replay",history:s.history,
          nextMeetingId:s.nextMeetingId,configuredAgents:s.configuredAgents,defaultAgent:s.defaultAgent}:s;
      }
      case "ADD_AGENT": return s.phase==="idle" && s.view==="settings" &&
        Object.hasOwn(SAMPLE_AGENTS,a.agent) && !s.configuredAgents.includes(a.agent) ?
        {...s,configuredAgents:[...s.configuredAgents,a.agent]} : s;
      case "SET_DEFAULT_AGENT": return s.phase==="idle" && s.view==="settings" && s.configuredAgents.includes(a.agent) ?
        {...s,defaultAgent:a.agent} : s;
      case "CONSENT": return s.view==="consent" && s.phase==="idle" ? {...s,consent:a.value===true} : s;
      case "AUTO_HANDOFF": return s.view==="consent" && s.phase==="idle" &&
        s.configuredAgents.includes(s.initiatingAgent||s.defaultAgent) ? {...s,autoHandoff:a.value===true} : s;
      case "TITLE": return s.view==="consent" && s.phase==="idle" ? {...s,title:String(a.value).slice(0,120)} : s;
      case "START": {
        if(s.phase!=="idle" || s.view!=="consent" || !s.consent || s.history.length>=MAX_HISTORY) return s;
        const meetingAgent=s.initiatingAgent||s.defaultAgent;
        if(!s.configuredAgents.includes(meetingAgent))return s;
        return {...s, phase:"recording",view:"capture",anchorMs:now,
          meetingAgent,meetingAgents:[...s.configuredAgents],destination:s.autoHandoff?meetingAgent:"local",
          meetingId:"meeting-"+s.nextMeetingId,dateLabel:"This session · sample "+s.nextMeetingId,nextMeetingId:s.nextMeetingId+1,
          title:s.title.trim()||"Product design workshop",
          activeMs:PRESET_ACTIVE_MS,wallMs:PRESET_ACTIVE_MS+BREAK_DURATION_MS,
          activeSegmentStartMs:BREAK_AT_MS,
          segments:[{startMs:0,endMs:BREAK_AT_MS}],breaks:[{activeMs:BREAK_AT_MS,startWallMs:BREAK_AT_MS,endWallMs:BREAK_AT_MS+BREAK_DURATION_MS}],items:clone(seed),
        };
      }
      case "PAUSE": {
        if(s.phase !== "recording") return s;
        const c=checkpoint(s,now);
        return {...c,phase:"paused",breakStartWallMs:c.wallMs,
          activeSegmentStartMs:null,segments:[...s.segments,{startMs:s.activeSegmentStartMs,endMs:c.activeMs}]};
      }
      case "RESUME": {
        if(s.phase !== "paused") return s;
        const c=checkpoint(s,now);
        return {...c,phase:"recording",breakStartWallMs:null,activeSegmentStartMs:c.activeMs,
          breaks:[...s.breaks,{activeMs:c.activeMs,startWallMs:s.breakStartWallMs,endWallMs:c.wallMs}]};
      }
      case "ADD_MOMENT": {
        if(!["recording","paused"].includes(s.phase) || !["photo","note","highlight"].includes(a.kind)) return s;
        const clock=snapshot(s,now);
        const label=String(a.label||"").trim().slice(0,240);
        if(!label) return s;
        const item={id:"demo-"+(s.sequence+1),kind:a.kind,label,activeMs:clock.activeMs,wallMs:clock.wallMs,timing:s.phase==="paused"?"break":"approximate",quote:null};
        return {...s,sequence:s.sequence+1,items:[...s.items,item]};
      }
      case "FINISH": {
        if(!["recording","paused"].includes(s.phase)) return s;
        const c=checkpoint(s,now);
        const segments=s.phase==="recording" ? [...s.segments,{startMs:s.activeSegmentStartMs,endMs:c.activeMs}] : s.segments;
        const breaks=s.phase==="paused" ? [...s.breaks,{activeMs:c.activeMs,startWallMs:s.breakStartWallMs,endWallMs:c.wallMs}] : s.breaks;
        return {...c,phase:"sealed",view:"replay",anchorMs:null,activeSegmentStartMs:null,breakStartWallMs:null,
          segments,breaks,selectedId:"photo-1",replayOffsetMs:1142000,captureStatus:"preparing",nextStageAtMs:now+CAPTURE_DELAY_MS};
      }
      case "ADVANCE_DEMO": {
        if(s.nextStageAtMs===null || now<s.nextStageAtMs) return s;
        if(s.captureStatus==="preparing") {
          const ready={...s,captureStatus:"ready",nextStageAtMs:null};
          return s.autoHandoff ? requestHandoff(ready,s.destination,now) : ready;
        }
        if(s.handoffStatus==="requested") return {...s,handoffStatus:"accepted",nextStageAtMs:now+STAGE_DELAY_MS};
        if(s.handoffStatus==="accepted") return {...s,handoffStatus:"reviewing",nextStageAtMs:now+STAGE_DELAY_MS};
        if(s.handoffStatus==="reviewing") return receiveInsights({...s,handoffStatus:"insights_ready",nextStageAtMs:null});
        return s;
      }
      case "OPEN_HANDOFF":
        return s.phase==="sealed" && s.captureStatus==="ready" && s.handoffStatus==="idle" && s.requestCount===0 &&
          ["replay","action"].includes(s.view) ?
          {...s,returnView:s.view,view:"handoff",playing:false,manualRecipient:s.meetingAgent,scopeConfirmed:false} : s;
      case "MANUAL_RECIPIENT":
        return s.view==="handoff" && s.handoffStatus==="idle" &&
          s.origin==="user" && s.meetingAgents.includes(a.value) ?
          {...s,manualRecipient:a.value,scopeConfirmed:false} : s;
      case "CONFIRM_SCOPE":
        return s.view==="handoff" && s.handoffStatus==="idle" && s.meetingAgents.includes(s.manualRecipient) ?
          {...s,scopeConfirmed:a.value===true} : s;
      case "CANCEL_HANDOFF":
        return s.view==="handoff" ? {...s,view:s.returnView,manualRecipient:"",scopeConfirmed:false} : s;
      case "CONFIRM_HANDOFF":
        return s.view==="handoff" && s.scopeConfirmed && s.meetingAgents.includes(s.manualRecipient) ?
          requestHandoff({...s,view:s.returnView},s.manualRecipient,now) : s;
      case "NAVIGATE": {
        if (a.view==="home") return {...s,view:"home",playing:false,manualRecipient:"",scopeConfirmed:false};
        if (a.view==="capture" && ["recording","paused"].includes(s.phase)) return {...s,view:"capture",playing:false};
        if (s.phase==="sealed" && (a.view==="replay" || (s.captureStatus==="ready" && a.view==="action"))) return {...s,view:a.view,playing:false,manualRecipient:"",scopeConfirmed:false};
        return s;
      }
      case "SELECT_MOMENT": {
        if(s.phase!=="sealed" || s.captureStatus!=="ready") return s;
        const item=s.items.find(i=>i.id===a.id);
        return item ? {...s,view:"replay",selectedId:item.id,playing:false,replayOffsetMs:item.activeMs} : s;
      }
      case "SEEK_EXAMPLE": {
        if(s.phase!=="sealed" || s.captureStatus!=="ready") return s;
        const clip=selectedClip(s);
        if(!clip || !Number.isFinite(a.offsetMs)) return s;
        return {...s,replayOffsetMs:Math.max(clip.startMs,Math.min(clip.endMs,a.offsetMs))};
      }
      case "TOGGLE_EXAMPLE": return s.phase==="sealed" && s.captureStatus==="ready" && selectedClip(s) ? {...s,playing:!s.playing} : s;
      case "STOP_EXAMPLE": return {...s,playing:false};
      case "SAVE_DRAFT": {
        if(s.phase!=="sealed" || s.captureStatus!=="ready" || s.handoffStatus!=="insights_ready" || !s.draft || s.view!=="action") return s;
        const title=String(a.title||"").trim().slice(0,120),description=String(a.description||"").trim().slice(0,1000);
        if(!title || !description) return s;
        return {...s,draft:{...s.draft,title,description,status:"reviewed_local"}};
      }
      case "DISMISS_DRAFT": return s.phase==="sealed" && s.captureStatus==="ready" && s.handoffStatus==="insights_ready" && s.draft && s.view==="action" ? {...s,draft:{...s.draft,status:"dismissed_local"}} : s;
      case "ADD_FOLLOWUP": {
        if(s.phase!=="sealed" || s.view!=="action" || s.handoffStatus!=="insights_ready" || !s.handoffRecipient || s.followups.length>=MAX_FOLLOWUPS)return s;
        const question=String(a.question||"").trim().slice(0,300);
        if(!question || s.followups.some(f=>f.question===question))return s;
        return {...s,followups:[...s.followups,{question,agent:s.handoffRecipient,status:"sample_not_sent"}]};
      }
      case "RESET": return s.phase==="sealed" || s.phase==="idle" ? newState(s) : s;
      default: return s;
    }
  }
  function reducer(s,a,now){
    if(a?.type==="ADVANCE_HISTORY"){
      if(a.id===s.meetingId)return reducer(s,{type:"ADVANCE_DEMO"},now);
      const entry=s.history.find(i=>i.meetingId===a.id);
      if(!entry)return s;
      const next=coreReducer(entry,{type:"ADVANCE_DEMO"},now);
      return next===entry?s:{...s,history:s.history.map(i=>i.meetingId===a.id?recordOf(next):i)};
    }
    const next=coreReducer(s,a,now);
    return next===s?s:archive(next);
  }
  function nextStage(s){
    const records=s.history.filter(i=>Number.isFinite(i.nextStageAtMs));
    if(Number.isFinite(s.nextStageAtMs) && !records.some(i=>i.meetingId===s.meetingId))records.push(s);
    return records.sort((a,b)=>a.nextStageAtMs-b.nextStageAtMs)[0]||null;
  }
  function selectedClip(s) {
    if(s.captureStatus!=="ready") return null;
    const item=s.items.find(i=>i.id===s.selectedId);
    if(!item || item.timing!=="exact") return null;
    const segment=s.segments.find(seg=>item.activeMs>=seg.startMs&&item.activeMs<seg.endMs);
    return segment ? {startMs:Math.max(segment.startMs,item.activeMs-15000),endMs:Math.min(segment.endMs,item.activeMs+15000)} : null;
  }
  function formatClock(ms) {
    const seconds=Math.floor(ms/1000), hours=Math.floor(seconds/3600),minutes=Math.floor(seconds/60)%60;
    return (hours?String(hours)+":":"")+String(minutes).padStart(2,"0")+":"+String(seconds%60).padStart(2,"0");
  }
  const api={newState,reducer,snapshot,formatClock,selectedClip,SAMPLE_AGENTS,nextStage,MAX_HISTORY,MAX_FOLLOWUPS};
  if(typeof module!=="undefined"&&module.exports) module.exports=api; else root.MeetKitState=api;
})(typeof globalThis==="undefined"?window:globalThis);
