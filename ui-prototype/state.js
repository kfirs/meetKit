/* Synthetic presentation state only: independent from CaptureService and I/O.
   Native ports can map this state/action contract into immutable UI snapshots. */
(function (root) {
  "use strict";
  const PRESET_ACTIVE_MS = 24 * 60 * 1000 + 18 * 1000;
  const BREAK_AT_MS = 21 * 60 * 1000 + 8 * 1000;
  const BREAK_DURATION_MS = 2 * 60 * 1000;
  const seed = [
    {id:"note-1", kind:"note", label:"Check launch assumptions", activeMs:407000, wallMs:407000, timing:"exact", quote:null},
    {id:"photo-1", kind:"photo", label:"Product flow whiteboard", activeMs:1142000, wallMs:1142000, timing:"exact", quote:"Let’s validate onboarding first."},
    {id:"note-2", kind:"note", label:"Decision · test onboarding", activeMs:1292000, wallMs:1412000, timing:"exact", quote:"Validate the flow before adding more features."},
  ];
  const clone = value => JSON.parse(JSON.stringify(value));
  const newState = () => ({
    version:1, mode:"synthetic_demo", phase:"idle", view:"home", title:"Product design workshop",
    consent:false, activeMs:0, wallMs:0, anchorMs:null, breakStartWallMs:null,
    activeSegmentStartMs:null, segments:[], breaks:[], items:[], sequence:0, selectedId:null,
    replayOffsetMs:0, playing:false, draft:{title:"Validate onboarding flow",description:"Review the sign-up → onboarding → activation path and validate the proposed changes before building more features.",owner:null,deadline:null,status:"unreviewed"},
  });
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
  function reducer(s,a,now) {
    if (!a || !Number.isFinite(now)) return s;
    switch(a.type) {
      case "OPEN_CONSENT": return s.phase==="idle" ? {...s,view:"consent"} : s;
      case "CONSENT": return s.view==="consent" && s.phase==="idle" ? {...s,consent:a.value===true} : s;
      case "TITLE": return s.view==="consent" && s.phase==="idle" ? {...s,title:String(a.value).slice(0,120)} : s;
      case "START": {
        if(s.phase!=="idle" || s.view!=="consent" || !s.consent) return s;
        return {...s, phase:"recording",view:"capture",anchorMs:now,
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
        return {...c,phase:"sealed",view:"replay",anchorMs:null,activeSegmentStartMs:null,breakStartWallMs:null,segments,breaks,selectedId:"photo-1",replayOffsetMs:1142000};
      }
      case "NAVIGATE": {
        if (a.view==="home") return {...s,view:"home",playing:false};
        if (a.view==="capture" && ["recording","paused"].includes(s.phase)) return {...s,view:"capture",playing:false};
        if (s.phase==="sealed" && ["replay","action"].includes(a.view)) return {...s,view:a.view,playing:false};
        return s;
      }
      case "SELECT_MOMENT": {
        if(s.phase!=="sealed") return s;
        const item=s.items.find(i=>i.id===a.id);
        return item ? {...s,view:"replay",selectedId:item.id,playing:false,replayOffsetMs:item.activeMs} : s;
      }
      case "SEEK_EXAMPLE": {
        if(s.phase!=="sealed") return s;
        const clip=selectedClip(s);
        if(!clip || !Number.isFinite(a.offsetMs)) return s;
        return {...s,replayOffsetMs:Math.max(clip.startMs,Math.min(clip.endMs,a.offsetMs))};
      }
      case "TOGGLE_EXAMPLE": return s.phase==="sealed" && selectedClip(s) ? {...s,playing:!s.playing} : s;
      case "STOP_EXAMPLE": return {...s,playing:false};
      case "SAVE_DRAFT": {
        if(s.phase!=="sealed" || s.view!=="action") return s;
        const title=String(a.title||"").trim().slice(0,120),description=String(a.description||"").trim().slice(0,1000);
        if(!title || !description) return s;
        return {...s,draft:{...s.draft,title,description,status:"reviewed_local"}};
      }
      case "DISMISS_DRAFT": return s.phase==="sealed" && s.view==="action" ? {...s,draft:{...s.draft,status:"dismissed_local"}} : s;
      case "RESET": return s.phase==="sealed" || s.phase==="idle" ? newState() : s;
      default: return s;
    }
  }
  function selectedClip(s) {
    const item=s.items.find(i=>i.id===s.selectedId);
    if(!item || item.timing!=="exact" || !item.quote) return null;
    const segment=s.segments.find(seg=>item.activeMs>=seg.startMs&&item.activeMs<seg.endMs);
    return segment ? {startMs:Math.max(segment.startMs,item.activeMs-15000),endMs:Math.min(segment.endMs,item.activeMs+15000)} : null;
  }
  function formatClock(ms) {
    const seconds=Math.floor(ms/1000), hours=Math.floor(seconds/3600),minutes=Math.floor(seconds/60)%60;
    return (hours?String(hours)+":":"")+String(minutes).padStart(2,"0")+":"+String(seconds%60).padStart(2,"0");
  }
  const api={newState,reducer,snapshot,formatClock,selectedClip};
  if(typeof module!=="undefined"&&module.exports) module.exports=api; else root.MeetKitState=api;
})(typeof globalThis==="undefined"?window:globalThis);
