(() => {
  "use strict";
  const S=window.MeetKitState, screen=document.querySelector("#screen"), announcement=document.querySelector("#announce");
  let state=S.newState(), peekId=null, showNote=false, noteText='', editingDraft=false, draftTitle='', draftDescription='', replayTick=0, stageTimer=null, historyQuery='',historyLimit=6,followupText='';
  const el=(s,p=document)=>p.querySelector(s);
  const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const clock=S.formatClock;
  const time=()=>performance.now();
  const glyph=kind=>({photo:"▧",note:"▤",highlight:"✦"}[kind]||"◉");
  const agentLabel=id=>S.SAMPLE_AGENTS[id]||"Unconfigured sample agent";
  const handoffButton=()=>state.origin==="agent"?"Send back to agent":"Send to agent";
  const requestedAgent=()=>state.configuredAgents.find(id=>id!==state.defaultAgent)||state.defaultAgent;
  const agentOptions=(ids, selected)=>ids.map(id=>'<option value="'+esc(id)+'"'+(id===selected?' selected':'')+'>'+esc(agentLabel(id))+'</option>').join("");
  function clearEditors(){
    peekId=null;showNote=false;noteText="";editingDraft=false;draftTitle="";draftDescription="";followupText="";
  }
  function dispatch(action, message, focus){
    const prev=state;
    state=S.reducer(state,action,time());
    if(state===prev)return;
    if(message)announcement.textContent=message;
    render(focus,prev.view!==state.view);
    scheduleStage();
  }
  function statusLabel(){
    if(state.phase==="paused")return '<span class="status paused">PAUSED SAMPLE · NO MIC</span>';
    if(state.phase==="recording")return '<span class="status">SIMULATED RECORDING</span>';
    return '<span class="status sealed">SAMPLE COMPLETE</span>';
  }
  function clockLine(){const c=S.snapshot(state,time());return '<div class="row between meta"><span>Active <b id="active-mini">'+clock(c.activeMs)+'</b></span><span>Breaks <b id="break-mini">'+clock(c.breakMs)+'</b></span></div>'}
  function historyStatus(m){
    if(m.captureStatus==="preparing")return "Preparing capture";
    return ({idle:"Local only",requested:"Review requested",accepted:"Agent accepted",reviewing:"Agent reviewing",insights_ready:"Insights returned"})[m.handoffStatus]||"Local only";
  }
  function historyRows(){
    const query=historyQuery.trim().toLowerCase();
    const matched=state.history.filter(m=>[m.title,m.dateLabel,historyStatus(m),agentLabel(m.handoffRecipient||m.meetingAgent)].join(" ").toLowerCase().includes(query));
    const locked=["recording","paused"].includes(state.phase);
    return '<p class="meta" aria-live="polite">'+matched.length+' of '+state.history.length+' fictional meetings</p>'+
      (matched.length?'<div class="history-list">'+matched.slice(0,historyLimit).map(m=>{
        const photo=m.items.filter(i=>i.kind==="photo").length,notes=m.items.filter(i=>i.kind!=="photo").length;
        return '<button class="meeting-card" data-meeting="'+esc(m.meetingId)+'" '+(locked?"disabled":"")+'><span class="meeting-card-main"><span class="meeting-icon" aria-hidden="true">'+(m.handoffStatus==="insights_ready"?"✧":"◉")+'</span><span><strong>'+esc(m.title)+'</strong><small>'+esc(m.dateLabel)+' · '+clock(m.activeMs)+'</small></span></span><span class="meeting-card-meta"><span class="tag '+(m.handoffStatus==="insights_ready"?"insights-tag":"")+'">'+esc(historyStatus(m))+'</span><span class="meta">'+photo+' photo'+(photo===1?"":"s")+' · '+notes+' note'+(notes===1?"":"s")+'</span></span></button>';
      }).join("")+'</div>':'<div class="local-only">No matching fictional meetings. Try another search.</div>')+
      (matched.length>historyLimit?'<button class="ghost full" data-action="more-history">Show more meetings</button>':'');
  }
  function home(){
    const live=["recording","paused"].includes(state.phase),full=state.history.length>=S.MAX_HISTORY;
    return '<div class="row between"><p class="eyebrow">Your meeting, in motion</p><span class="tag">Local demo</span></div><h1 class="editorial" tabindex="-1" id="heading">Meetings</h1><p class="muted">Capture the room. Revisit the evidence. Read what your agent returns.</p>'+
      (live?'<button class="primary full" data-action="continue">Continue simulated meeting</button><p class="meta">Finish the current sample before opening another meeting.</p>':'<div class="stack"><button class="primary full" data-action="consent" '+(full?"disabled":"")+'>New sample meeting</button><button class="ghost full" data-action="agent-request" '+(full?"disabled":"")+'>Try agent-requested meeting</button><button class="ghost full" data-action="settings">Settings → Agents</button></div><p class="meta">Sample agent request from '+esc(agentLabel(requestedAgent()))+'. You still choose when to start.</p>')+
      (full?'<p class="local-only">The demo is limited to '+S.MAX_HISTORY+' completed fictional meetings. Reload to reset the demo.</p>':'')+
      '<section class="card history-card" aria-labelledby="history-title"><div class="row between"><h2 id="history-title">Previous meetings</h2><span class="tag">'+state.history.length+'</span></div><label class="field">Search meetings<input type="search" id="history-search" maxlength="80" value="'+esc(historyQuery)+'" placeholder="Search title, agent or status"></label><div id="history-list">'+historyRows()+'</div><p class="meta spaced">Fictional captures and returned insights stay available in this open page session. Reload resets the demo; no real recordings are stored.</p></section>';
  }
  function settings(){
    const available=Object.keys(S.SAMPLE_AGENTS).filter(id=>!state.configuredAgents.includes(id));
    return '<p class="eyebrow">Settings → Agents</p><h1 id="heading" tabindex="-1">Your agents</h1><p class="muted">Configure sample agents once, then use your default for future sample meetings. These are fictional choices; no account connection, credential or actual agent.</p>'+
      '<div class="card stack"><h2>Configured agents</h2>'+state.configuredAgents.map(id=>'<div class="row between"><span>'+esc(agentLabel(id))+'</span>'+(id===state.defaultAgent?'<span class="tag">Default</span>':'')+'</div>').join("")+
      '<label class="field">Default agent<select id="default-agent">'+agentOptions(state.configuredAgents,state.defaultAgent)+'</select></label><p class="meta">Default is used when you start a meeting yourself. An agent-requested meeting goes back to its requesting agent.</p></div>'+
      (available.length?'<div class="card stack"><h2>Add a sample agent</h2>'+available.map(id=>'<button data-add-agent="'+esc(id)+'">Add '+esc(agentLabel(id))+'</button>').join("")+'</div>':'')+
      '<p class="local-only">These sample settings stay in this page session, even if you reset a meeting. Reloading clears them.</p><button class="primary full" data-action="home">Done</button>';
  }
  function consent(){
    const agent=state.initiatingAgent||state.defaultAgent,origin=state.origin==="agent";
    return '<p class="eyebrow">Before the sample begins</p><h1 tabindex="-1" id="heading">Start a meeting</h1>'+
      (origin?'<div class="local-only">Sample request from <b>'+esc(agentLabel(agent))+'</b>. You still decide whether to begin and whether to hand off.</div>':'')+
      '<p class="muted">The production app will ask you to confirm participant consent before starting its microphone. This demonstration never requests a device permission and captures no audio or photos.</p><div class="card stack"><label class="field">Sample meeting title<input id="title" type="text" maxlength="120" value="'+esc(state.title)+'"></label><label class="consent"><input id="consent" type="checkbox" '+(state.consent?"checked":"")+'> I understand this is a fictional sample and no recording will begin.</label></div>'+
      '<div class="card stack"><p class="eyebrow">After finishing</p><h2>'+esc(origin?"Requesting agent":"Configured default agent")+'</h2><p><b>'+esc(agentLabel(agent))+'</b></p><p class="meta">Keep the completed capture local by default. You can request a review afterward with “'+handoffButton()+'”.</p><label class="consent"><input id="auto-handoff" type="checkbox" '+(state.autoHandoff?"checked":"")+'> Automatically request a sample review '+(origin?"back to this agent":"from this default agent")+' after the capture is ready.</label><div id="transfer-choice" class="local-only">'+(state.autoHandoff?"Automatic sample review opted in for this meeting.":"Local only · automatic handoff off.")+'</div><p class="meta">Sample scope: fictional audio/segment references and seeded photo/note references. A selected agent would transcribe and analyze after capture-ready. No actual media, user-entered notes, model or network call.</p></div>'+
      '<div class="stack"><button class="primary full" data-action="start" '+(!state.consent?"disabled":"")+'>Start demo meeting</button><button class="ghost full" data-action="home">Back</button></div>';
  }
  function handoff(){
    return '<p class="eyebrow">Your sample capture is ready</p><h1 id="heading" tabindex="-1">'+handoffButton()+'</h1><p class="muted">Ask a sample agent to transcribe and analyze the completed fictional capture, then suggest next steps. This is a demonstration — nothing leaves this page.</p>'+
      '<div class="card stack"><label class="field">Review agent<select id="manual-agent"'+(state.origin==="agent"?' disabled':'')+'>'+agentOptions(state.origin==="agent"?[state.meetingAgent]:state.meetingAgents,state.manualRecipient)+'</select></label>'+
      '<p class="meta">'+(state.origin==="agent"?"Returning to the same requesting agent.":"This uses your configured default. You can choose another configured sample agent.")+'</p><h2>What would be shared?</h2><ul class="scope-list"><li>Fictional capture: audio/segment references</li><li>Seeded photo and note evidence references</li><li>Agent handles transcription and analysis after capture-ready; MeetMeKit does not.</li><li>No actual audio, photos, typed notes, credentials or external actions</li></ul>'+
      '<label class="consent"><input id="scope-confirm" type="checkbox" '+(state.scopeConfirmed?"checked":"")+'> I confirm this sample capture scope and selected agent.</label></div>'+
      '<div class="stack"><button class="primary full" data-action="confirm-handoff" '+(!state.scopeConfirmed?"disabled":"")+'>Confirm sample handoff</button><button class="ghost full" data-action="cancel-handoff">Cancel</button></div>';
  }
  const stageText={"idle":"Capture ready · local only","requested":"Handoff requested · simulated","accepted":"Accepted · simulated","reviewing":"Agent reviewing · simulated","insights_ready":"Sample insights returned"};
  const handoffSteps=["requested","accepted","reviewing","insights_ready"];
  function panelContent(){
    if(state.captureStatus==="preparing")return '<h2 tabindex="-1" id="handoff-title">Preparing sample capture</h2><p class="meta">Illustrative sealing of capture only. No transcription, report, model or network call.</p><div class="tag">Capture preparation</div>';
    if(state.handoffStatus==="idle")return '<h2 tabindex="-1" id="handoff-title">Get an agent’s insights</h2><span class="tag" id="handoff-stage">'+stageText.idle+'</span><p class="spaced">Your sample capture is ready. '+esc(agentLabel(state.meetingAgent))+' is your '+(state.origin==="agent"?"requesting":"configured")+' agent.</p><button class="primary full" data-action="open-handoff">'+handoffButton()+'</button><p class="meta spaced">You confirm the sample capture scope first. No real data is sent.</p>';
    const at=handoffSteps.indexOf(state.handoffStatus);
    return '<h2 tabindex="-1" id="handoff-title">Sample agent review</h2><p><b>'+esc(agentLabel(state.handoffRecipient))+'</b></p><span class="tag" id="handoff-stage">'+stageText[state.handoffStatus]+'</span><ol class="handoff-steps"><li class="done">Capture ready locally</li>'+handoffSteps.map((step,i)=>'<li class="'+(i<at?"done":i===at?"current":"pending")+'"'+(i===at?' aria-current="step"':'')+'>'+stageText[step]+'</li>').join("")+'</ol><p class="meta">One fictional request · no agent called, no data sent.</p>'+
      (state.handoffStatus==="insights_ready" && state.view!=="action"?'<button class="primary full" data-action="action">Review sample insights</button>':'');
  }
  function panel(){return '<section class="card handoff-panel" aria-labelledby="handoff-title" id="handoff-panel">'+panelContent()+'</section>';}
  function insightContent(){
    if(state.handoffStatus!=="insights_ready")return "";
    return '<div class="card"><p class="eyebrow">Sample insights returned · not AI-generated</p><h2>Suggested next steps</h2><ul class="scope-list">'+state.insights.map(i=>{
      const evidence=state.items.find(x=>x.id===i.evidenceId);
      return '<li>'+esc(i.text)+(evidence?' <button class="chip insight-link" data-evidence="'+esc(evidence.id)+'">'+esc(evidence.label)+' · '+clock(evidence.activeMs)+'</button>':'')+'</li>';
    }).join("")+'</ul><p class="meta">Fictional insight fixture from '+esc(agentLabel(state.handoffRecipient))+'. Stored with this sample meeting. Review and edit the draft below. Nothing is created or sent.</p></div>';
  }
  function followup(){
    if(state.handoffStatus!=="insights_ready")return "";
    return '<div class="card stack"><h2>Ask the agent a follow-up</h2><p class="meta">Selected agent: <b>'+esc(agentLabel(state.handoffRecipient))+'</b>. This demo keeps your fictional request with this meeting; no real message or AI response.</p>'+
      state.followups.map(f=>'<div class="local-only"><b>'+esc(f.question)+'</b><br><span class="meta">Sample follow-up saved locally for '+esc(agentLabel(f.agent))+'. Not sent.</span></div>').join("")+
      (state.followups.length<S.MAX_FOLLOWUPS?'<label class="field">Fictional follow-up<textarea id="followup" maxlength="300" placeholder="e.g. What should we validate first?">'+esc(followupText)+'</textarea></label><button class="secondary full" data-action="add-followup">Request sample follow-up</button>':'<p class="meta">Demo follow-up limit reached.</p>')+'</div>';
  }
  function ring(){
    const svg=[];
    for(let i=0;i<84;i++){
      const angle=i*Math.PI/42, r=104, length=13+15*(.5+.5*Math.sin(i*.39))*Math.abs(Math.cos(i*.12)) + 10*Math.abs(Math.sin(i*.89));
      const ox=162+Math.cos(angle)*r,oy=162+Math.sin(angle)*r;
      const ex=162+Math.cos(angle)*(r+length),ey=162+Math.sin(angle)*(r+length);
      const t=(Math.cos(angle)+1)/2;
      const rgb=[Math.round(255-39*t),Math.round(154+14*t),Math.round(86+158*t)];
      svg.push('<line class="wave-bar phase-'+(i%7)+'" x1="'+ox.toFixed(1)+'" y1="'+oy.toFixed(1)+'" x2="'+ex.toFixed(1)+'" y2="'+ey.toFixed(1)+'" stroke="rgb('+rgb.join(",")+')" stroke-width="2.8" stroke-linecap="round"/>');
    }
    const latest=state.items.slice(-4);
    return '<div class="ring-wrap '+(state.phase==="paused"?"paused":"")+'"><svg class="ring-svg" viewBox="0 0 324 324" aria-hidden="true"><defs><radialGradient id="halo"><stop stop-color="#21152b" offset="0.4"/><stop stop-color="#dc7d6b" stop-opacity=".2" offset=".7"/><stop stop-color="#cf8df7" stop-opacity=".06" offset="1"/></radialGradient><linearGradient id="orbit-line"><stop stop-color="#ffb36e"/><stop offset="1" stop-color="#d5aef5"/></linearGradient></defs><circle class="ring-halo" cx="162" cy="162" r="148" fill="url(#halo)"/><circle cx="162" cy="162" r="146" stroke="url(#orbit-line)" fill="none" stroke-width="1" opacity=".46"/><circle cx="162" cy="162" r="98" stroke="#665172" fill="#181320" opacity=".9"/>'+svg.join("")+'</svg><div class="ring-center"><span class="timer" id="timer">'+clock(S.snapshot(state,time()).activeMs)+'</span><span class="timer-caption">Sample active time</span></div>'+
      latest.map(i=>'<button type="button" class="orbit-badge" data-peek="'+esc(i.id)+'" aria-label="'+esc("View "+i.label+" at "+clock(i.activeMs))+'">'+(i.kind==="photo"?'<img src="assets/whiteboard.svg" alt="">':'<span class="mark" aria-hidden="true">'+glyph(i.kind)+'</span>')+'<strong>'+clock(i.activeMs)+'</strong></button>').join("")+'</div>';
  }
  function listMoment(i, replay){
    const timing=i.timing==="break"?" · during break":i.timing==="approximate"?" · approximate time":"";
    return '<button class="moment" type="button" '+(replay?'data-select="'+esc(i.id)+'" aria-pressed="'+(state.selectedId===i.id)+'"':'data-peek="'+esc(i.id)+'" aria-pressed="'+(peekId===i.id)+'"')+'><span class="stamp">'+clock(i.activeMs)+'</span><span><strong><span aria-hidden="true">'+glyph(i.kind)+'</span> '+esc(i.label)+'</strong><br><span class="meta">'+i.kind+timing+'</span></span></button>';
  }
  function capture(){
    const c=S.snapshot(state,time()),peek=state.items.find(i=>i.id===peekId),paused=state.phase==="paused";
    return '<div class="row between">'+statusLabel()+'<span class="meta">'+(state.autoHandoff?"Auto sample review opted in":"Local-only sample")+'</span></div><h2 tabindex="-1" id="heading">'+esc(state.title)+'</h2>'+
      ring()+clockLine()+
      (paused?'<div class="local-only" id="break-status">Paused. Active time is frozen. Sample break: <b id="live-break">'+clock(c.liveBreakMs)+'</b>.</div>':'<p class="meta">Illustrative waveform · not a microphone signal.</p>')+
      '<div class="grid3"><button class="capture-tool" data-action="photo"><span class="tool-glyph" aria-hidden="true">▧</span>Sample photo</button><button class="capture-tool" data-action="note"><span class="tool-glyph" aria-hidden="true">▤</span>Note</button><button class="capture-tool" data-action="mark"><span class="tool-glyph" aria-hidden="true">✦</span>Mark</button></div>'+
      (showNote?'<div class="card stack"><label class="field">Fictional note (optional)<textarea id="note" maxlength="240" placeholder="Use sample text, not meeting information." >'+esc(noteText)+'</textarea></label><div class="grid2"><button data-action="cancel-note">Cancel</button><button class="primary" data-action="save-note">Save sample note</button></div></div>':'')+
      '<div class="grid2"><button class="secondary" data-action="'+(paused?"resume":"pause")+'"><span aria-hidden="true">'+(paused?"▶":"Ⅱ")+'</span> '+(paused?"Resume":"Pause")+'</button><button class="primary" data-action="finish"><span aria-hidden="true">■</span> Finish demo</button></div>'+
      '<div class="card"><div class="row between"><h3>Moments</h3><span class="meta">'+state.items.length+' samples</span></div>'+
      (peek?'<div class="local-only">Selected: <b>'+esc(peek.label)+'</b> · '+clock(peek.activeMs)+(peek.timing==="break"?" · during break":"")+'</div>':'')+
      '<div class="moment-list">'+state.items.slice().reverse().map(i=>listMoment(i,false)).join("")+'</div></div>';
  }
  function replay(){
    const item=state.items.find(i=>i.id===state.selectedId),clip=S.selectedClip(state);
    let detail="";
    if(item){
      detail='<div class="card"><p class="eyebrow">'+esc(item.kind)+' · '+clock(item.activeMs)+' active time</p><h2>'+esc(item.label)+'</h2>'+
        (item.kind==="photo"?'<img class="image" src="assets/whiteboard.svg" alt="Fictional whiteboard diagram, sign-up to onboarding to activation."><p class="meta">Illustrative sample photo. No camera capture.</p>':'')+
        (item.quote&&state.handoffStatus==="insights_ready"?'<blockquote class="quote">“'+esc(item.quote)+'”</blockquote><p class="meta">Example transcript returned by sample agent · fixture only.</p>':'<p>'+ (item.timing==="break"?'Captured during a sample break. No linked audio.':item.timing==="exact"?'Sample capture time reference. No agent transcript until review returns.':'No verified linked audio or transcript. Timing is illustrative.')+'</p>')+
        (clip?'<div class="evidence-line"><span class="stamp">'+clock(clip.startMs)+'</span><div class="timeline" aria-hidden="true"></div><span class="stamp">'+clock(clip.endMs)+'</span></div><label class="field meta" for="seek">Illustrative clip position · silent preview</label><input type="range" class="seek" id="seek" min="'+clip.startMs+'" max="'+clip.endMs+'" step="1000" value="'+state.replayOffsetMs+'"><div class="row between meta"><b id="clip-clock">'+clock(state.replayOffsetMs)+'</b><span>Not actual audio</span></div><div class="grid3"><button data-action="back15" aria-label="Seek sample 15 seconds backward">−15s</button><button class="play" data-action="play">'+(state.playing?"Ⅱ Pause":"▶ Preview")+'</button><button data-action="forward15" aria-label="Seek sample 15 seconds forward">+15s</button></div>':'')+'</div>';
    }
    return '<p class="eyebrow">'+(state.captureStatus==="preparing"?"Preparing sample capture · fixture only":"Sample capture ready · fixture only")+'</p><h1 class="editorial" tabindex="-1" id="heading">Replay <em>the moment.</em></h1><p><b>'+esc(state.title)+'</b> · <span class="meta">'+esc(state.dateLabel)+'</span></p>'+clockLine()+panel()+(state.captureStatus!=="ready"?"":detail+
      '<div class="card"><h3>Evidence timeline</h3><div class="break-row">Sample break · '+clock(state.breaks.reduce((n,b)=>n+b.endWallMs-b.startWallMs,0))+'</div><div class="moment-list">'+state.items.map(i=>listMoment(i,true)).join("")+'</div></div><button class="secondary full" data-action="action">See agent insights</button>');
  }
  function action(){
    if(state.handoffStatus!=="insights_ready" || !state.draft){
      return '<p class="eyebrow">Agent insights</p><h1 class="editorial" tabindex="-1" id="heading">The meeting is over.<br><em>The work begins.</em></h1><p><b>'+esc(state.title)+'</b></p><p class="muted">MeetMeKit has captured the fictional meeting. An agent can review the approved capture and return a transcript and insights; MeetMeKit does not create a report first.</p>'+panel()+'<p class="local-only">No returned insights yet.</p><button class="ghost full spaced" data-action="home">Back to meetings</button>';
    }
    const d=state.draft,dismissed=d.status==="dismissed_local";
    return '<p class="eyebrow">Saved agent insights</p><h1 class="editorial" tabindex="-1" id="heading">The meeting is over.<br><em>The work begins.</em></h1><p><b>'+esc(state.title)+'</b> · <span class="meta">'+esc(state.dateLabel)+'</span></p><p class="muted">Returned sample insights and actions stay with this meeting. No AI call, sharing or issue creation.</p>'+panel()+'<div id="insight-content">'+insightContent()+'</div>'+
      '<div class="grid2">'+state.insights.map(i=>state.items.find(x=>x.id===i.evidenceId)).filter(Boolean).map(i=>'<button class="chip" data-evidence="'+esc(i.id)+'">'+glyph(i.kind)+' '+esc(i.label)+' · '+clock(i.activeMs)+'</button>').join("")+'</div>'+
      '<svg class="bridge" viewBox="0 0 320 42" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="left"><stop stop-color="#ffae70"/><stop offset="1" stop-color="#f1a7f6"/></linearGradient></defs><path d="M70 0 C70 25 160 13 160 42 M250 0 C250 25 160 13 160 42" stroke="url(#left)" stroke-width="2" fill="none"/></svg>'+
      '<div class="draft-card"><p class="eyebrow">‹› Draft GitHub issue · not sent</p><h2 class="draft-title">'+esc(d.title)+'</h2><p>'+esc(d.description)+'</p><div class="row"><span class="tag">Needs owner</span><span class="tag">No deadline specified</span></div></div>'+
      (editingDraft?'<div class="card stack"><label class="field">Draft title<input id="draft-title" maxlength="120" value="'+esc(draftTitle)+'"></label><label class="field">Draft text<textarea id="draft-description" maxlength="1000">'+esc(draftDescription)+'</textarea></label><p class="meta">Changes stay with this sample meeting in the page session.</p><div class="grid2"><button data-action="cancel-draft">Cancel</button><button class="primary" data-action="save-draft">Keep sample draft</button></div></div>':dismissed?'<p class="local-only">Sample draft dismissed locally. Nothing sent.</p>':d.status==="reviewed_local"?'<p class="local-only">Reviewed sample draft saved with this meeting. Nothing sent.</p>':'')+
      (!editingDraft&&!dismissed?'<div class="stack spaced"><button class="primary full" data-action="review">'+(d.status==="reviewed_local"?"Edit sample draft":"Review draft")+'</button><button class="ghost full" data-action="dismiss">Dismiss sample draft</button></div>':'')+
      followup()+'<button class="ghost full spaced" data-action="home">Back to meetings</button>';
  }
  function render(focus,navigated=false){
    // View transitions need visible heading focus. In-place actions retain the
    // triggering control where possible, rather than jumping across the page.
    const oldScroll=window.scrollY;
    let view=state.view;
    for(const b of document.querySelectorAll("[data-view]")){
      b.disabled=b.dataset.view==="capture"?!["recording","paused"].includes(state.phase):state.phase!=="sealed" || (b.dataset.view==="action" && state.captureStatus!=="ready");
      if(b.dataset.view===view)b.setAttribute("aria-current","step");else b.removeAttribute("aria-current");
    }
    screen.innerHTML=({home,settings,consent,capture,replay,action,handoff}[view]||home)();
    if(focus){
      let target=el(focus,screen);
      if(!target)target=el("#heading",screen);
      if(target && !target.getClientRects().length && target.dataset.peek){
        target=el('.moment[data-peek="'+target.dataset.peek+'"]',screen);
      }
      if(target && target.getClientRects().length){
        if(navigated || target.id==="heading"){
          window.scrollTo({top:0,behavior:"instant"});
          target.focus({preventScroll:true});
          const rect=target.getBoundingClientRect();
          if(rect.top<0 || rect.bottom>window.innerHeight){
            target.scrollIntoView({block:"start",behavior:"instant"});
          }
        }else{
          // Keep the existing scroll position after replacing the same screen.
          window.scrollTo({top:oldScroll,behavior:"instant"});
          const rect=target.getBoundingClientRect();
          target.focus({preventScroll:true});
          if(rect.top<0 || rect.bottom>window.innerHeight){
            target.scrollIntoView({block:"nearest",behavior:"instant"});
          }
        }
      }
    }
    updateTimers();
  }
  function updateTimers(){
    const c=S.snapshot(state,time());
    for(const [id,v] of Object.entries({"#timer":c.activeMs,"#active-mini":c.activeMs,"#break-mini":c.breakMs,"#live-break":c.liveBreakMs})){
      const element=el(id,screen);if(element){const value=clock(v);if(element.textContent!==value)element.textContent=value;}
    }
  }
  el("#app").addEventListener("click",event=>{
    const button=event.target.closest("button");
    if(!button || button.disabled)return;
    if(button.id==="home-button"){dispatch({type:"NAVIGATE",view:"home"},"Home", "#heading");return;}
    if(button.dataset.view){dispatch({type:"NAVIGATE",view:button.dataset.view},"Opened "+button.dataset.view,"#heading");return;}
    if(button.dataset.meeting){
      clearEditors();dispatch({type:"OPEN_HISTORY",id:button.dataset.meeting},"Opened previous fictional meeting","#heading");return;
    }
    if(button.dataset.addAgent){dispatch({type:"ADD_AGENT",agent:button.dataset.addAgent},"Sample agent added","#default-agent");return;}
    if(button.dataset.peek){
      peekId=button.dataset.peek;announcement.textContent="Sample moment selected";
      const source=button.classList.contains("orbit-badge")?".orbit-badge":".moment";
      render(source+'[data-peek="'+button.dataset.peek+'"]');return;
    }
    if(button.dataset.select||button.dataset.evidence){dispatch({type:"SELECT_MOMENT",id:button.dataset.select||button.dataset.evidence},"Sample evidence selected","#heading");return;}
    const a=button.dataset.action;
    if(!a)return;
    switch(a){
      case "more-history":historyLimit+=6;el("#history-list",screen).innerHTML=historyRows();el(".meeting-card:last-child",screen)?.focus();break;
      case "add-followup":{
        const question=el("#followup",screen)?.value.trim();
        if(!question){announcement.textContent="Enter a fictional question.";el("#followup",screen)?.focus();break;}
        const prev=state;state=S.reducer(state,{type:"ADD_FOLLOWUP",question},time());
        if(state===prev){announcement.textContent="That sample follow-up is already saved or the demo limit was reached.";break;}
        followupText="";announcement.textContent="Sample follow-up saved with this meeting. Nothing sent.";render("#followup");break;
      }
      case "settings":clearEditors();dispatch({type:"OPEN_SETTINGS"},"Agent settings","#heading");break;
      case "agent-request":clearEditors();dispatch({type:"OPEN_AGENT_REQUEST",agent:requestedAgent()},"Sample agent request; your consent is required","#heading");break;
      case "open-handoff":dispatch({type:"OPEN_HANDOFF"},"Confirm sample capture scope","#heading");break;
      case "cancel-handoff":dispatch({type:"CANCEL_HANDOFF"},"Sample handoff cancelled","[data-action=open-handoff]");break;
      case "confirm-handoff":dispatch({type:"CONFIRM_HANDOFF"},"Synthetic review requested. Nothing sent.","#handoff-title");break;
      case "consent":clearEditors();dispatch({type:"OPEN_CONSENT"},"Demo start confirmation","#heading");break;
      case "start":dispatch({type:"START"},"Simulated recording started; no microphone used","#heading");break;
      case "continue":dispatch({type:"NAVIGATE",view:"capture"},"Returned to sample meeting","#heading");break;
      case "home":dispatch({type:"NAVIGATE",view:"home"},"Home","#heading");break;
      case "pause":dispatch({type:"PAUSE"},"Demo paused; active time frozen","[data-action=resume]");break;
      case "resume":dispatch({type:"RESUME"},"Demo resumed","[data-action=pause]");break;
      case "photo":dispatch({type:"ADD_MOMENT",kind:"photo",label:"Added sample whiteboard"},"Sample photo moment added","[data-action=photo]");break;
      case "mark":dispatch({type:"ADD_MOMENT",kind:"highlight",label:"Sample highlight"},"Sample highlight added","[data-action=mark]");break;
      case "note":showNote=true;render("#note");break;
      case "cancel-note":showNote=false;noteText="";render("[data-action=note]");break;
      case "save-note":{
        const v=el("#note",screen).value;
        if(!v.trim()){announcement.textContent="Enter a short fictional note";el("#note",screen).focus();break;}
        showNote=false;noteText="";dispatch({type:"ADD_MOMENT",kind:"note",label:v},"Sample note saved only in memory","[data-action=note]");break;
      }
      case "finish":{
        if(showNote && el("#note",screen)?.value.trim()){announcement.textContent="Save or cancel the open sample note before finishing.";el("#note",screen).focus();break;}
        showNote=false;dispatch({type:"FINISH"},"Sample meeting finished; preparing fictional capture","#heading");break;
      }
      case "replay":dispatch({type:"NAVIGATE",view:"replay"},"Sample replay","#heading");break;
      case "action":dispatch({type:"NAVIGATE",view:"action"},"Sample action draft","#heading");break;
      case "play":replayTick=time();dispatch({type:"TOGGLE_EXAMPLE"},"Silent preview toggled","[data-action=play]");break;
      case "back15":case "forward15": dispatch({type:"SEEK_EXAMPLE",offsetMs:state.replayOffsetMs+(a==="back15"?-15000:15000)},"Sample clip position changed","[data-action="+a+"]");break;
      case "review":editingDraft=true;draftTitle=state.draft.title;draftDescription=state.draft.description;render("#draft-title");break;
      case "cancel-draft":editingDraft=false;render("[data-action=review]");break;
      case "save-draft":{
        const title=el("#draft-title",screen).value,description=el("#draft-description",screen).value;
        if(!title.trim()||!description.trim()){announcement.textContent="Both sample fields are required";return;}
        editingDraft=false;dispatch({type:"SAVE_DRAFT",title,description},"Sample draft reviewed locally; nothing sent","[data-action=review]");break;
      }
      case "dismiss":dispatch({type:"DISMISS_DRAFT"},"Sample draft dismissed locally","[data-action=home]");break;
      case "reset":peekId=null;showNote=false;noteText="";editingDraft=false;draftTitle="";draftDescription="";dispatch({type:"RESET"},"Demo reset","#heading");break;
    }
  });
  screen.addEventListener("input",event=>{
    if(event.target.id==="history-search"){
      historyQuery=event.target.value;historyLimit=6;el("#history-list",screen).innerHTML=historyRows();
    }
    if(event.target.id==="followup")followupText=event.target.value;
    if(event.target.id==="note")noteText=event.target.value;
    if(event.target.id==="draft-title")draftTitle=event.target.value;
    if(event.target.id==="draft-description")draftDescription=event.target.value;
    if(event.target.id==="title"){state=S.reducer(state,{type:"TITLE",value:event.target.value},time());}
    if(event.target.id==="consent"){state=S.reducer(state,{type:"CONSENT",value:event.target.checked},time());el("[data-action=start]",screen).disabled=!state.consent;}
    if(event.target.id==="auto-handoff"){
      state=S.reducer(state,{type:"AUTO_HANDOFF",value:event.target.checked},time());
      el("#transfer-choice",screen).textContent=state.autoHandoff?"Automatic sample review opted in for this meeting.":"Local only · automatic handoff off.";
    }
    if(event.target.id==="default-agent"){dispatch({type:"SET_DEFAULT_AGENT",agent:event.target.value},"Sample default agent changed","#default-agent");}
    if(event.target.id==="manual-agent"){
      state=S.reducer(state,{type:"MANUAL_RECIPIENT",value:event.target.value},time());
      el("#scope-confirm",screen).checked=false;el("[data-action=confirm-handoff]",screen).disabled=true;
    }
    if(event.target.id==="scope-confirm"){
      state=S.reducer(state,{type:"CONFIRM_SCOPE",value:event.target.checked},time());
      el("[data-action=confirm-handoff]",screen).disabled=!state.scopeConfirmed;
    }
    if(event.target.id==="seek"){state=S.reducer(state,{type:"SEEK_EXAMPLE",offsetMs:Number(event.target.value)},time());const label=el("#clip-clock",screen);if(label)label.textContent=clock(state.replayOffsetMs);}
  });
  function scheduleStage(){
    if(stageTimer!==null){clearTimeout(stageTimer);stageTimer=null;}
    const next=S.nextStage(state);
    if(!next)return;
    stageTimer=setTimeout(()=>{
      const previous=state,currentId=state.meetingId;
      state=S.reducer(state,{type:"ADVANCE_HISTORY",id:next.meetingId},time());
      if(state!==previous){
        if(state.view==="home"){
          const list=el("#history-list",screen);
          if(list){
            const active=document.activeElement,focused=active?.dataset.meeting,more=active?.dataset.action==="more-history";
            list.innerHTML=historyRows();
            if(focused||more){
              const refreshed=focused?el('[data-meeting="'+focused+'"]',list):el('[data-action="more-history"]',list);
              const fallback=Array.from(list.querySelectorAll(".meeting-card:not(:disabled)")).at(-1)||el("#history-search",screen);
              const target=refreshed&&!refreshed.disabled?refreshed:fallback;
              if(target){
                target.focus({preventScroll:true});
                const rect=target.getBoundingClientRect();
                if(rect.top<0||rect.bottom>window.innerHeight)target.scrollIntoView({block:"nearest",behavior:"instant"});
              }
            }
          }
        }
        if(currentId===next.meetingId){
          announcement.textContent=state.handoffStatus==="idle"?"Sample capture ready locally.":stageText[state.handoffStatus]+". Nothing sent.";
          const newlyReady=previous.captureStatus==="preparing" && state.captureStatus==="ready";
          const newlyReturned=previous.handoffStatus!=="insights_ready"&&state.handoffStatus==="insights_ready";
          if((newlyReady&&state.view==="replay")||(newlyReturned&&["replay","action"].includes(state.view))){
            const active=document.activeElement,focused=active?.id==="heading"?"#heading":active?.id==="handoff-title"?"#handoff-title":null;
            const selector=focused||(active?.id==="seek"?"#seek":null)||(active?.dataset.select?'[data-select="'+active.dataset.select+'"]':null)||
              (active?.dataset.evidence?'[data-evidence="'+active.dataset.evidence+'"]':null)||(active?.dataset.action?'[data-action="'+active.dataset.action+'"]':null);
            render(selector||undefined);
          }else{
            const current=el("#handoff-panel",screen);
            if(current){const focusedTitle=document.activeElement?.id==="handoff-title";current.innerHTML=panelContent();if(focusedTitle)el("#handoff-title",current).focus({preventScroll:true});}
          }
        }
      }
      scheduleStage();
    },Math.max(1,next.nextStageAtMs-time()+2));
  }
  let timer=null;
  function scheduleTick(){
    if(timer!==null)clearInterval(timer);
    if(document.hidden)return;
    timer=setInterval(()=>{
      updateTimers();
      if(state.view==="replay"&&state.playing){
        const clip=S.selectedClip(state),now=time(),delta=Math.max(0,now-replayTick);
        replayTick=now;
        if(!clip)return;
        state=S.reducer(state,{type:"SEEK_EXAMPLE",offsetMs:state.replayOffsetMs+delta},now);
        const slider=el("#seek",screen),label=el("#clip-clock",screen);
        if(slider)slider.value=state.replayOffsetMs;
        if(label)label.textContent=clock(state.replayOffsetMs);
        if(state.replayOffsetMs>=clip.endMs){
          state=S.reducer(state,{type:"STOP_EXAMPLE"},now);
          // Async end updates only the existing control; don't rebuild the
          // screen or destroy keyboard focus.
          const play=el("[data-action=play]",screen);
          if(play)play.textContent="▶ Preview";
          announcement.textContent="Silent preview ended.";
        }
      }
    },250);
  }
  document.addEventListener("visibilitychange",()=>{
    if(document.hidden&&state.playing){
      state=S.reducer(state,{type:"STOP_EXAMPLE"},time());
      const play=el("[data-action=play]",screen);if(play)play.textContent="▶ Preview";
    }
    scheduleTick();
  });
  render();scheduleTick();scheduleStage();
})();
