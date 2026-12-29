(() => {
  "use strict";
  const S=window.MeetKitState, screen=document.querySelector("#screen"), announcement=document.querySelector("#announce");
  let state=S.newState(), peekId=null, showNote=false, noteText='', editingDraft=false, draftTitle='', draftDescription='', replayTick=0;
  const el=(s,p=document)=>p.querySelector(s);
  const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const clock=S.formatClock;
  const time=()=>performance.now();
  const glyph=kind=>({photo:"▧",note:"▤",highlight:"✦"}[kind]||"◉");
  function dispatch(action, message, focus){
    const prev=state;
    state=S.reducer(state,action,time());
    if(state===prev)return;
    if(message)announcement.textContent=message;
    render(focus,prev.view!==state.view);
  }
  function statusLabel(){
    if(state.phase==="paused")return '<span class="status paused">PAUSED SAMPLE · NO MIC</span>';
    if(state.phase==="recording")return '<span class="status">SIMULATED RECORDING</span>';
    return '<span class="status sealed">SAMPLE COMPLETE</span>';
  }
  function clockLine(){const c=S.snapshot(state,time());return '<div class="row between meta"><span>Active <b id="active-mini">'+clock(c.activeMs)+'</b></span><span>Breaks <b id="break-mini">'+clock(c.breakMs)+'</b></span></div>'}
  function home(){
    const live=["recording","paused"].includes(state.phase);
    return '<p class="eyebrow">Your meeting, in motion</p><h1 class="editorial" tabindex="-1" id="heading">The conversation<br><em>comes alive.</em></h1><div class="hero-orb" aria-hidden="true"><b>Make it<br>matter.</b></div><p class="muted">A single space for ideas, moments and the work that follows. Explore a fictional meeting already in progress, with no access to your microphone or camera.</p>'+
      (live?'<button class="primary full" data-action="continue">Continue simulated meeting</button>':state.phase==="sealed"?'<div class="stack"><button class="primary full" data-action="replay">Open sample report</button><button data-action="reset">Reset demo</button></div>':'<button class="primary full" data-action="consent">Try a sample meeting</button>')+
      '<div class="card"><p class="eyebrow">One meeting · three experiences</p><div class="row"><span aria-hidden="true">◉</span> Capture moments</div><div class="row"><span aria-hidden="true">↳</span> Replay the evidence</div><div class="row"><span aria-hidden="true">✧</span> Review a useful draft</div></div>';
  }
  function consent(){
    return '<p class="eyebrow">Before the sample begins</p><h1 tabindex="-1" id="heading">Start a meeting</h1><p class="muted">The production app will ask you to confirm participant consent before starting its microphone. This demonstration never requests a device permission and captures no audio or photos.</p><div class="card stack"><label class="field">Sample meeting title<input id="title" type="text" maxlength="120" value="'+esc(state.title)+'"></label><label class="consent"><input id="consent" type="checkbox" '+(state.consent?"checked":"")+'> I understand this is a fictional sample and no recording will begin.</label><div class="local-only">Local-only demo. No upload or external destination.</div></div><div class="stack"><button class="primary full" data-action="start" '+(!state.consent?"disabled":"")+'>Start demo meeting</button><button class="ghost full" data-action="home">Back</button></div>';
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
    return '<div class="row between">'+statusLabel()+'<span class="meta">Local sample</span></div><h2 tabindex="-1" id="heading">'+esc(state.title)+'</h2>'+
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
        (item.quote?'<blockquote class="quote">“'+esc(item.quote)+'”</blockquote>':'<p>'+ (item.timing==="break"?'Captured during a sample break. No linked audio.':'No verified linked audio or transcript. Timing is illustrative.')+'</p>')+
        (clip?'<div class="evidence-line"><span class="stamp">'+clock(clip.startMs)+'</span><div class="timeline" aria-hidden="true"></div><span class="stamp">'+clock(clip.endMs)+'</span></div><label class="field meta" for="seek">Illustrative clip position · silent preview</label><input type="range" class="seek" id="seek" min="'+clip.startMs+'" max="'+clip.endMs+'" step="1000" value="'+state.replayOffsetMs+'"><div class="row between meta"><b id="clip-clock">'+clock(state.replayOffsetMs)+'</b><span>Not actual audio</span></div><div class="grid3"><button data-action="back15" aria-label="Seek sample 15 seconds backward">−15s</button><button class="play" data-action="play">'+(state.playing?"Ⅱ Pause":"▶ Preview")+'</button><button data-action="forward15" aria-label="Seek sample 15 seconds forward">+15s</button></div>':'')+'</div>';
    }
    return '<p class="eyebrow">Sample report ready · fixture only</p><h1 class="editorial" tabindex="-1" id="heading">Replay <em>the moment.</em></h1>'+clockLine()+detail+
      '<div class="card"><h3>Evidence timeline</h3><div class="break-row">Sample break · '+clock(state.breaks.reduce((n,b)=>n+b.endWallMs-b.startWallMs,0))+'</div><div class="moment-list">'+state.items.map(i=>listMoment(i,true)).join("")+'</div></div><button class="primary full" data-action="action">See the sample action draft</button>';
  }
  function action(){
    const d=state.draft, dismissed=d.status==="dismissed_local";
    return '<p class="eyebrow">The evidence becomes action</p><h1 class="editorial" tabindex="-1" id="heading">The meeting is over.<br><em>The work begins.</em></h1><p class="muted">A fictional draft based only on the two seeded evidence moments below. No AI call, sharing or issue creation.</p>'+
      '<div class="grid2"><button class="chip" data-evidence="photo-1">▧ Whiteboard · 19:02</button><button class="chip" data-evidence="note-2">✓ Decision · 21:32</button></div>'+
      '<svg class="bridge" viewBox="0 0 320 42" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="left"><stop stop-color="#ffae70"/><stop offset="1" stop-color="#f1a7f6"/></linearGradient></defs><path d="M70 0 C70 25 160 13 160 42 M250 0 C250 25 160 13 160 42" stroke="url(#left)" stroke-width="2" fill="none"/></svg>'+
      '<div class="draft-card"><p class="eyebrow">‹› Draft GitHub issue · not sent</p><h2 class="draft-title">'+esc(d.title)+'</h2><p>'+esc(d.description)+'</p><div class="row"><span class="tag">Needs owner</span><span class="tag">No deadline specified</span></div></div>'+
      (editingDraft?'<div class="card stack"><label class="field">Draft title<input id="draft-title" maxlength="120" value="'+esc(draftTitle)+'"></label><label class="field">Draft text<textarea id="draft-description" maxlength="1000">'+esc(draftDescription)+'</textarea></label><p class="meta">Changes remain only in this sandbox page session.</p><div class="grid2"><button data-action="cancel-draft">Cancel</button><button class="primary" data-action="save-draft">Keep sample draft</button></div></div>':dismissed?'<p class="local-only">Sample draft dismissed locally. Nothing sent.</p>':d.status==="reviewed_local"?'<p class="local-only">Reviewed sample draft saved in memory only. Nothing sent.</p>':'')+
      (!editingDraft&&!dismissed?'<div class="stack spaced"><button class="primary full" data-action="review">'+(d.status==="reviewed_local"?"Edit sample draft":"Review draft")+'</button><button class="ghost full" data-action="dismiss">Dismiss sample draft</button></div>':'')+
      '<button class="ghost full spaced" data-action="home">Return home</button>';
  }
  function render(focus,navigated=false){
    // View transitions need visible heading focus. In-place actions retain the
    // triggering control where possible, rather than jumping across the page.
    const oldScroll=window.scrollY;
    let view=state.view;
    for(const b of document.querySelectorAll("[data-view]")){
      b.disabled=b.dataset.view==="capture"?!["recording","paused"].includes(state.phase):state.phase!=="sealed";
      if(b.dataset.view===view)b.setAttribute("aria-current","step");else b.removeAttribute("aria-current");
    }
    screen.innerHTML=({home,consent,capture,replay,action}[view]||home)();
    if(focus){
      let target=el(focus,screen);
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
    if(button.dataset.peek){
      peekId=button.dataset.peek;announcement.textContent="Sample moment selected";
      const source=button.classList.contains("orbit-badge")?".orbit-badge":".moment";
      render(source+'[data-peek="'+button.dataset.peek+'"]');return;
    }
    if(button.dataset.select||button.dataset.evidence){dispatch({type:"SELECT_MOMENT",id:button.dataset.select||button.dataset.evidence},"Sample evidence selected","#heading");return;}
    const a=button.dataset.action;
    if(!a)return;
    switch(a){
      case "consent":dispatch({type:"OPEN_CONSENT"},"Demo start confirmation","#heading");break;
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
        showNote=false;dispatch({type:"FINISH"},"Sample meeting finished; fictional report ready","#heading");break;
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
    if(event.target.id==="note")noteText=event.target.value;
    if(event.target.id==="draft-title")draftTitle=event.target.value;
    if(event.target.id==="draft-description")draftDescription=event.target.value;
    if(event.target.id==="title"){state=S.reducer(state,{type:"TITLE",value:event.target.value},time());}
    if(event.target.id==="consent"){state=S.reducer(state,{type:"CONSENT",value:event.target.checked},time());el("[data-action=start]",screen).disabled=!state.consent;}
    if(event.target.id==="seek"){state=S.reducer(state,{type:"SEEK_EXAMPLE",offsetMs:Number(event.target.value)},time());const label=el("#clip-clock",screen);if(label)label.textContent=clock(state.replayOffsetMs);}
  });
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
  render();scheduleTick();
})();
