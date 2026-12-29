let state=fresh();const by=id=>document.getElementById(id);const selectIds=TALKERS;
const excerpts=[['00:14','talker-1','Let’s review the plan before Friday.'],['00:22','talker-2','I’ll check the draft and follow up.'],['00:31','unknown','A quiet segment needs review.']];
function dispatch(action){state=update(state,action);render();}
const roster=by('roster');
function syncRoster(){for(const person of state.people){if([...roster.children].some(b=>b.dataset.id===person.id))continue;const b=document.createElement('button');b.type='button';b.textContent=person.label;b.dataset.id=person.id;b.addEventListener('click',()=>dispatch({kind:'togglePerson',id:person.id}));roster.append(b);}for(const b of [...roster.children])if(!state.people.some(p=>p.id===b.dataset.id))b.remove();}
const clips=[by('clip-1'),by('clip-2')];const buttons=[by('play-1'),by('play-2')];let played=[false,false];let activeClip=-1;
function stopClips(){activeClip=-1;clips.forEach((a,i)=>{a.pause();a.currentTime=0;buttons[i].textContent=played[i]?'Replay sample':'Play sample';buttons[i].setAttribute('aria-label',buttons[i].textContent+' for Talker '+(i+1));});}
buttons.forEach((button,i)=>{button.addEventListener('click',async()=>{if(!state.ready)return;if(activeClip===i){stopClips();return;}stopClips();activeClip=i;try{await clips[i].play();if(activeClip!==i){clips[i].pause();return;}played[i]=true;button.textContent='Stop sample';button.setAttribute('aria-label','Stop sample for Talker '+(i+1));by('playNotice').textContent='Playing fictional sample for Talker '+(i+1)+'.';}catch(error){if(activeClip===i){stopClips();by('playNotice').textContent='Playback unavailable in this viewer; use the transcript line.';}}});clips[i].addEventListener('ended',()=>{if(activeClip===i){stopClips();by('playNotice').textContent='Sample finished. Replay or select a name when ready.';}});});
by('addName').addEventListener('click',()=>{const old=state;dispatch({kind:'addName',name:by('fictionName').value});by('nameNotice').textContent=state===old?'Use a different fictional name (1–40 characters, maximum 8 names).':'Fictional name added to this local roster.';if(state!==old)by('fictionName').value='';});
by('fictionName').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();by('addName').click();}});
function render(){
 syncRoster();
 for(const button of roster.children)button.setAttribute('aria-pressed',String(state.roster.includes(button.dataset.id)));
 by('rosterCount').textContent=state.roster.length?`${state.roster.length} sample participant${state.roster.length===1?'':'s'} · local labels only`:'No participants added. This is fine.';
 by('waiting').hidden=state.ready;by('mapping').hidden=!state.ready;by('transcriptCard').hidden=!state.ready;by('exportCard').hidden=!state.ready;
 for(const talker of selectIds){const sel=by(talker);sel.replaceChildren();const un=document.createElement('option');un.value='';un.textContent='Unassigned';sel.append(un);
 for(const person of state.people.filter(p=>state.roster.includes(p.id))){const op=document.createElement('option');op.value=person.id;op.textContent=person.label;sel.append(op);}sel.value=state.assigned[talker];}
 by('includeNames').checked=state.includeNames;by('includeNames').disabled=!selectIds.some(id=>state.assigned[id]);
 by('transcript').replaceChildren();for(const [time,talker,words] of excerpts){const el=document.createElement('div');el.className='segment';const meta=document.createElement('div'),speaker=document.createElement('span');meta.className='time';meta.textContent=time+' · ';speaker.className='speaker';speaker.textContent=label(state,talker);meta.append(speaker);const body=document.createElement('div');body.textContent=words;el.append(meta,body);by('transcript').append(el);}
 by('preview').textContent=`${label(state,'talker-2',true)} will check the draft. ${label(state,'unknown',true)} segment needs review. ${state.includeNames?'Names explicitly included in this preview.':'Anonymous speaker labels only.'}`;
}
selectIds.forEach(talker=>by(talker).addEventListener('change',e=>dispatch({kind:'assign',talker,person:e.target.value})));
by('sample').addEventListener('click',()=>{dispatch({kind:'sampleTranscript'});by('talker-1').focus();});by('includeNames').addEventListener('change',e=>dispatch({kind:'includeNames',value:e.target.checked}));
by('skip').addEventListener('click',()=>{for(const id of [...state.roster])state=update(state,{kind:'togglePerson',id});render();if(!state.ready)by('sample').focus();else by('talker-1').focus();});by('reset').addEventListener('click',()=>{stopClips();played=[false,false];stopClips();by('fictionName').value='';by('nameNotice').textContent='';by('playNotice').textContent='';dispatch({kind:'reset'});roster.firstChild.focus();});render();
