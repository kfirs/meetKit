const PEOPLE=Object.freeze([{id:'sample-noa',label:'Noa'},{id:'sample-dan',label:'Dan'},{id:'sample-maya',label:'Maya'}]);
const TALKERS=Object.freeze(['talker-1','talker-2']);
const fresh=()=>({people:[...PEOPLE],nextPerson:1,roster:[],assigned:{'talker-1':'','talker-2':''},ready:false,includeNames:false});
function update(s,action){
 if(action.kind==='reset')return fresh();
 if(action.kind==='sampleTranscript')return {...s,ready:true};
 if(action.kind==='addName'&&typeof action.name==='string'){
   const name=action.name.trim().replace(/\s+/g,' ');
   if(!name||name.length>40||s.people.length>=8||s.people.some(p=>p.label.toLocaleLowerCase()===name.toLocaleLowerCase()))return s;
   const person={id:'fiction-'+s.nextPerson,label:name};return {...s,people:[...s.people,person],nextPerson:s.nextPerson+1,roster:[...s.roster,person.id],includeNames:false};
 }
 if(action.kind==='togglePerson'&&s.people.some(p=>p.id===action.id)){
   const roster=s.roster.includes(action.id)?s.roster.filter(id=>id!==action.id):[...s.roster,action.id];
   const assigned=Object.fromEntries(TALKERS.map(id=>[id,roster.includes(s.assigned[id])?s.assigned[id]:'']));
   return {...s,roster,assigned,includeNames:false};
 }
 if(action.kind==='assign'&&s.ready&&TALKERS.includes(action.talker)&& (action.person===''||s.roster.includes(action.person))){
   return {...s,assigned:{...s.assigned,[action.talker]:action.person},includeNames:false};
 }
 if(action.kind==='includeNames'&&s.ready&&TALKERS.some(id=>s.assigned[id]))return {...s,includeNames:action.value===true};
 return s;
}
function label(s,talker,external=false){
 if(!TALKERS.includes(talker))return 'Unknown';
 const raw=talker==='talker-1'?'Talker 1':'Talker 2';
 return (!external||s.includeNames)&&s.people.find(p=>p.id===s.assigned[talker])?.label||raw;
}
if(typeof module!=='undefined')module.exports={PEOPLE,TALKERS,fresh,update,label};
