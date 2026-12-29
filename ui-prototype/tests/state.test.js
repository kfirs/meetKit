"use strict";
const assert=require("node:assert/strict"),S=require("../state.js");
let s=S.newState();
const step=(type,now,args={})=>s=S.reducer(s,{type,...args},now);
const same=(type,now,args={})=>{const old=s;step(type,now,args);assert.equal(s,old)};
same("START",0);
step("OPEN_CONSENT",0);same("START",1);
step("TITLE",2,{value:"A synthetic title"});
step("CONSENT",3,{value:true});step("START",100);
assert.equal(s.phase,"recording");assert.equal(s.items.length,3);
const c=S.snapshot(s,1100);assert.equal(c.activeMs,1459000);assert.equal(c.breakMs,120000);
step("PAUSE",1100);
assert.equal(s.phase,"paused");const active=s.activeMs;
const c2=S.snapshot(s,6100);assert.equal(c2.activeMs,active);assert.equal(c2.liveBreakMs,5000);
same("PAUSE",6100);
step("ADD_MOMENT",6100,{kind:"photo",label:"Sample break photo"});
assert.equal(s.items.at(-1).timing,"break");assert.equal(s.items.at(-1).quote,null);
step("RESUME",6100);same("RESUME",6100);
assert.equal(S.snapshot(s,7100).activeMs,active+1000);assert.equal(s.breaks.length,2);
assert.equal(s.breaks.at(-1).endWallMs-s.breaks.at(-1).startWallMs,5000);
step("ADD_MOMENT",7100,{kind:"note",label:"Sample note"});
assert.equal(s.items.at(-1).timing,"approximate");
step("FINISH",8100);assert.equal(s.phase,"sealed");assert.equal(s.view,"replay");
assert.equal(S.snapshot(s,100000).activeMs,s.activeMs);same("ADD_MOMENT",10000,{kind:"note",label:"after"});
assert.equal(s.destination,"local");assert.equal(s.autoHandoff,false);assert.equal(s.captureStatus,"preparing");
same("OPEN_HANDOFF",8200);same("ADVANCE_DEMO",8101);
step("ADVANCE_DEMO",s.nextStageAtMs);assert.equal(s.captureStatus,"ready");assert.equal(s.handoffStatus,"idle");assert.equal(s.requestCount,0);
assert.deepEqual(S.selectedClip(s),{startMs:1127000,endMs:1157000});
step("SEEK_EXAMPLE",0,{offsetMs:0});assert.equal(s.replayOffsetMs,1127000);
step("SELECT_MOMENT",0,{id:"demo-1"});assert.equal(S.selectedClip(s),null);same("TOGGLE_EXAMPLE",0);
step("SELECT_MOMENT",0,{id:"photo-1"});step("TOGGLE_EXAMPLE",0);assert.equal(s.playing,true);
step("NAVIGATE",0,{view:"action"});assert.equal(s.playing,false);
same("SAVE_DRAFT",0,{title:"Edited demo",description:"Local draft."});assert.equal(s.draft,null);assert.deepEqual(s.insights,[]);
step("OPEN_HANDOFF",10000);step("CONFIRM_SCOPE",10001,{value:true});step("CONFIRM_HANDOFF",10002);
for(const status of ["accepted","reviewing","insights_ready"]){step("ADVANCE_DEMO",s.nextStageAtMs);assert.equal(s.handoffStatus,status);}
same("SAVE_DRAFT",0,{title:"",description:"a"});step("SAVE_DRAFT",0,{title:"Edited demo",description:"Local draft."});
assert.equal(s.draft.status,"reviewed_local");assert.equal(s.draft.owner,null);assert.equal(s.draft.deadline,null);
step("DISMISS_DRAFT",0);assert.equal(s.draft.status,"dismissed_local");
step("RESET",0);assert.equal(s.phase,"idle");assert.equal(s.history.length,4);assert.equal(s.history[0].title,"A synthetic title");
step("OPEN_CONSENT",0);step("CONSENT",0,{value:true});step("START",10);step("PAUSE",20);step("FINISH",30);
assert.equal(s.phase,"sealed");assert.equal(s.breaks.at(-1).endWallMs-s.breaks.at(-1).startWallMs,10);
assert.equal(s.segments.length,2);assert.equal(s.segments.at(-1).endMs,s.activeMs);
assert.equal(S.formatClock(3605000),"1:00:05");
// Explicit settings default, manual scope and one-shot deduplication.
step("RESET",100);
step("OPEN_SETTINGS",100);same("SET_DEFAULT_AGENT",101,{agent:"dot-demo"});
step("ADD_AGENT",102,{agent:"dot-demo"});same("ADD_AGENT",103,{agent:"dot-demo"});
step("SET_DEFAULT_AGENT",104,{agent:"dot-demo"});
step("NAVIGATE",105,{view:"home"});step("OPEN_CONSENT",106);
assert.equal(s.autoHandoff,false);same("START",107);
step("CONSENT",108,{value:true});step("START",109);assert.equal(s.meetingAgent,"dot-demo");assert.equal(s.destination,"local");
same("OPEN_SETTINGS",110);same("SET_DEFAULT_AGENT",110,{agent:"review-demo"});
step("FINISH",111);step("ADVANCE_DEMO",s.nextStageAtMs);
step("OPEN_HANDOFF",1000);assert.equal(s.manualRecipient,"dot-demo");same("CONFIRM_HANDOFF",1001);
step("CONFIRM_SCOPE",1002,{value:true});step("MANUAL_RECIPIENT",1003,{value:"review-demo"});
assert.equal(s.scopeConfirmed,false);same("CONFIRM_HANDOFF",1004);same("MANUAL_RECIPIENT",1004,{value:"unconfigured"});
step("CONFIRM_SCOPE",1005,{value:true});step("CANCEL_HANDOFF",1006);assert.equal(s.requestCount,0);
step("OPEN_HANDOFF",1007);step("MANUAL_RECIPIENT",1008,{value:"review-demo"});step("CONFIRM_SCOPE",1009,{value:true});
step("CONFIRM_HANDOFF",1010);assert.equal(s.requestCount,1);assert.equal(s.handoffRecipient,"review-demo");assert.equal(s.handoffStatus,"requested");
same("CONFIRM_HANDOFF",1011);same("OPEN_HANDOFF",1011);same("ADVANCE_DEMO",1012);
for(const status of ["accepted","reviewing","insights_ready"]){step("ADVANCE_DEMO",s.nextStageAtMs);assert.equal(s.handoffStatus,status);assert.equal(s.requestCount,1);}
same("OPEN_HANDOFF",9999);same("ADVANCE_DEMO",9999);
step("RESET",10000);assert.equal(s.defaultAgent,"dot-demo");assert.deepEqual(s.configuredAgents,["review-demo","dot-demo"]);assert.equal(s.autoHandoff,false);
// A request from an agent distinct from the default remains pinned to that
// initiating agent, with no automatic handoff unless opted in for this meeting.
same("OPEN_AGENT_REQUEST",10001,{agent:"project-demo"});
step("OPEN_AGENT_REQUEST",10002,{agent:"review-demo"});assert.equal(s.initiatingAgent,"review-demo");
same("START",10003);step("CONSENT",10004,{value:true});step("START",10005);assert.equal(s.destination,"local");
step("FINISH",10006);step("ADVANCE_DEMO",s.nextStageAtMs);assert.equal(s.requestCount,0);
step("OPEN_HANDOFF",11000);assert.equal(s.manualRecipient,"review-demo");same("MANUAL_RECIPIENT",11001,{value:"dot-demo"});
step("CONFIRM_SCOPE",11002,{value:true});step("CONFIRM_HANDOFF",11003);assert.equal(s.handoffRecipient,"review-demo");
step("RESET",12000);step("OPEN_AGENT_REQUEST",12001,{agent:"review-demo"});step("CONSENT",12002,{value:true});
step("AUTO_HANDOFF",12003,{value:true});step("START",12004);assert.equal(s.destination,"review-demo");
same("SET_DEFAULT_AGENT",12005,{agent:"dot-demo"});
step("FINISH",12006);assert.equal(s.requestCount,0);step("ADVANCE_DEMO",s.nextStageAtMs);
assert.equal(s.handoffRecipient,"review-demo");assert.equal(s.handoffStatus,"requested");assert.equal(s.requestCount,1);
for(const status of ["accepted","reviewing","insights_ready"]){step("ADVANCE_DEMO",s.nextStageAtMs);assert.equal(s.handoffStatus,status);assert.equal(s.requestCount,1);}
// Returned insights are tied to the exact meeting; background simulated
// stages cannot mutate the selected previous meeting or retarget its agent.
const current=s.meetingId;
assert.equal(s.insights.length,2);
step("NAVIGATE",20000,{view:"action"});step("ADD_FOLLOWUP",20001,{question:"A fictional follow-up?"});
assert.equal(s.followups.length,1);same("ADD_FOLLOWUP",20002,{question:"A fictional follow-up?"});
step("OPEN_HISTORY",20003,{id:"sample-feedback"});
assert.equal(s.meetingId,"sample-feedback");assert.equal(s.draft.title,"Review customer feedback themes");assert.equal(s.followups.length,0);
step("OPEN_HISTORY",20004,{id:current});assert.equal(s.followups.length,1);assert.equal(s.draft.title,"Validate onboarding flow");
step("OPEN_HISTORY",20005,{id:"sample-planning"});assert.equal(s.draft,null);assert.equal(s.insights.length,0);
step("OPEN_HANDOFF",20006);step("CONFIRM_SCOPE",20007,{value:true});step("CONFIRM_HANDOFF",20008);
const pending=s.meetingId;
step("OPEN_HISTORY",20009,{id:"sample-feedback"});
const unchanged=s.draft.title;
for(const status of ["accepted","reviewing","insights_ready"]){
 const entry=s.history.find(i=>i.meetingId===pending);
 step("ADVANCE_HISTORY",entry.nextStageAtMs,{id:pending});
 assert.equal(s.meetingId,"sample-feedback");
 assert.equal(s.draft.title,unchanged);
 assert.equal(s.history.find(i=>i.meetingId===pending).handoffStatus,status);
}
step("OPEN_HISTORY",21000,{id:pending});assert.equal(s.draft.title,"Confirm sprint priorities");assert.equal(s.requestCount,1);
step("OPEN_HISTORY",21001,{id:"sample-feedback"});assert.equal(s.requestCount,1);assert.equal(s.draft.title,unchanged);
// Filling the synthetic archive to its bound refuses a new capture rather
// than evicting an archived result. Active capture cannot switch history.
s=S.newState();
for(let i=s.history.length;i<S.MAX_HISTORY;i++){
  step("OPEN_CONSENT",30000+i*100);step("CONSENT",30001+i*100,{value:true});step("START",30002+i*100);
  same("OPEN_HISTORY",30003+i*100,{id:"sample-feedback"});
  step("FINISH",30004+i*100);step("ADVANCE_DEMO",s.nextStageAtMs);
}
assert.equal(s.history.length,S.MAX_HISTORY);
assert.ok(s.history.some(i=>i.meetingId==="sample-feedback"));
same("OPEN_CONSENT",99999);same("OPEN_AGENT_REQUEST",99999,{agent:"review-demo"});
console.log("PASS history isolation, bounded local archive, exact meeting background review and follow-up");
console.log("PASS synthetic reducer: consent, clocks, pause, break evidence, clip, settings, manual/auto/agent-origin handoff, scope, dedupe, drafts and reset");
