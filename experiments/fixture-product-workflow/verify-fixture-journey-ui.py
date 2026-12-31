#!/usr/bin/env python3
"""Read-only UI receipt verifier. Input must come from a separately admitted,
exact disposable lab UI snapshot. Never contacts an emulator or prints text.
Synthetic fixture math recomputed independently of the Android handoff.
"""
import argparse,hashlib,json,pathlib,re,struct,unicodedata,uuid,xml.etree.ElementTree as ET
from fixture_product_journal_oracle import journal,bounded
PKG='com.inpersonmeetkit.fixtureproductjourneylab'
OWNER='f1800000-0000-4000-8000-000000000001';MEETING='f1800000-0000-4000-8000-000000000010';ITEM='f1800000-0000-4000-8000-000000000011'
FIXTURE_SHA='97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7';BYTES=105413;FRAMES=254976
REF='דנה תבדוק את המסמך ביום שישי. לא לפרסם את השירות לפני יום שלישי. התקציב הוא ארבעים ושניים שקלים. מאיה תבדוק את הגיבוי ואת מסד הנתונים.'
CRITICAL=('דנה','ביום שישי','לא לפרסם','יום שלישי','42 שקלים','מאיה','הגיבוי','מסד הנתונים')
SCOPE='meetmekit.synthetic-product-journey.source.v1';V='meetmekit.synthetic-product-journey.selected.v1'
def need(ok):
 if not ok:raise ValueError('FIXTURE_UI_RECEIPT_HOLD')
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else x.encode('utf8','strict')).hexdigest()
def field(s):b=s.encode('utf8','strict');return struct.pack('>i',len(b))+b
def expected(text,verified_journal):
 common=dict(id=ITEM,filename=ITEM+'.m4a',sha256=FIXTURE_SHA,size_bytes=BYTES)
 seal=sha('\n'.join(('meetmekit.legacy.verified-audio-completion.v1',OWNER,MEETING,ITEM,ITEM+'.m4a',FIXTURE_SHA,str(BYTES),str(FRAMES),'16000','1'))+'\n')
 doc=dict(meeting_id=MEETING,title='Synthetic fixed fixture',state='finished',started_at='2026-01-01T00:00:00Z',ended_at='2026-01-01T00:00:00Z',consent=True,automatic_upload=False,delivery='local',endpoint='',token_key='',items=[dict(common,kind='audio',captured_at='2026-01-01T00:00:00Z',mime='audio/mp4')],audio_completion_v1=dict(schema_version=1,domain='meetmekit.legacy.verified-audio-completion.v1',installation_id=OWNER,meeting_id=MEETING,ordered_audio=[dict(common,decoded_frames=FRAMES,sample_rate=16000,channels=1)],audio_seal_sha256=seal))
 raw=sha(json.dumps(doc,ensure_ascii=True,separators=(',',':')))
 sourcekey=sha('\n'.join(('meetmekit.legacy.local-transcript.v2',OWNER,MEETING,raw,seal,'he','zipformer2-66m-streaming-he@6c07526ebfdfc71d12ed4ce6aaebe32774a2613a','sherpa-2.0.4','android-aac-normalized-pts-v2','16000',ITEM,FIXTURE_SHA,str(BYTES)))+'\n')
 projected_seal=sha(b''.join(field(x) for x in ('meetmekit.selected-transcript-source.v1',MEETING,raw,seal)))
 projected_version=sha(b''.join(field(x) for x in ('meetmekit.explicit-transcript-projection.v1',projected_seal,sourcekey,'he'))+struct.pack('>i',1)+field(ITEM)+field(sha(text))+field(text))
 provenance=sha('\n'.join((SCOPE,verified_journal['binding'],OWNER,MEETING,FIXTURE_SHA,str(BYTES),str(FRAMES),raw))+'\n')
 synthetic_seal=sha('\n'.join((SCOPE,provenance,projected_seal))+'\n');synthetic_version=sha('\n'.join((V,synthetic_seal,projected_version))+'\n')
 return provenance,synthetic_seal,synthetic_version

def normalize(text):
 text=unicodedata.normalize('NFC',text).replace('ארבעים ושניים','42').replace('ארבעים ושתיים','42').replace('ארבעים ושנים','42');return ' '.join(''.join(c if c.isalnum() else ' ' for c in text).split())
def distance(a,b):
 row=list(range(len(b)+1))
 for x in a:
  nxt=[row[0]+1]
  for j,y in enumerate(b,1):nxt.append(min(row[j]+1,nxt[j-1]+1,row[j-1]+(x!=y)))
  row=nxt
 return row[-1]
def nodes(root,desc):
 found=[n.get('text','') for n in root.iter('node') if n.get('package')==PKG and n.get('content-desc')==desc and n.get('visible-to-user')!='false'];need(len(found)==1);return found[0]
def verify(root,phase,verified_journal,manual_response=None,result_root=None):
 status=nodes(root,'Synthetic journey status');text=nodes(root,'Actual synthetic model transcript');phase_headers={'ready':'SYNTHETIC_TRANSCRIPT_READY','reopen':'SYNTHETIC_TRANSCRIPT_REOPENED','scripted-receipt':'SCRIPTED_FIXTURE_REQUEST_ACCEPTED — no AI','manual-receipt':'MANUAL_SYNTHETIC_REQUEST_STAGED — no external delivery','stored':'FIXTURE_RESULT_STORED_VERIFIED','cold':'FIXTURE_RESULT_COLD_READ_VERIFIED'};need(status==phase_headers[phase]);
 marker='ACTUAL MODEL TEXT · synthetic only · review required\n';need(text.startswith(marker));tail='\nSynthetic source frames: '+str(FRAMES)+'\nSynthetic fixture provenance: ';part,sep,rest=text[len(marker):].rpartition(tail);need(bool(sep) and 0<len(part)<=4096 and bool(normalize(part)))
 m=re.fullmatch(r'([0-9a-f]{64})\nSynthetic selection seal: ([0-9a-f]{64})\nSynthetic version: ([0-9a-f]{64})',rest);need(m is not None and m.groups()==expected(part,verified_journal))
 ref=normalize(REF);recognized=normalize(part);metrics=dict(phase=phase,frames=FRAMES,journal_meeting_id=verified_journal['meeting_id'],journal_manifest_sha256=verified_journal['manifest_sha256'],synthetic_version=m[3],transcript_sha256=sha(part),reference_words=len(ref.split()),word_edits=distance(ref.split(),recognized.split()),critical_matches=sum((' '+normalize(t)+' ') in (' '+recognized+' ') for t in CRITICAL),critical_terms=len(CRITICAL))
 if phase in ('stored','cold'):
  insights=nodes(root if result_root is None else result_root,'Synthetic returned result')
  scripted="SCRIPTED FIXTURE — NOT AN AI SUMMARY\nSCRIPTED FIXTURE ONLY. Selected transcript passed through the local test transport. This is not an AI summary.\n\nobservation: Fixture result: review the actual recognized transcript separately."
  if insights==scripted:
   metrics['result_kind']='scripted'
  else:
   need(type(manual_response) is dict and set(manual_response)=={'schema','result','hmac_sha256'} and manual_response.get('schema')=='meetmekit.synthetic-manual-return.v1' and isinstance(manual_response.get('hmac_sha256'),str) and re.fullmatch('[0-9a-f]{64}',manual_response['hmac_sha256']) and type(manual_response.get('result')) is dict)
   v=manual_response['result'];need(v.get('meeting_id')==verified_journal['meeting_id'] and v.get('seal_digest')==m[2] and v.get('transcript_version_digest')==m[3] and v.get('review_required') is True)
   need(set(v)=={'owner_id','agent_config_id','agent_principal','meeting_id','seal_digest','transcript_version_digest','request_id','result_id','result_revision','summary','entries','review_required','result_digest'})
   rid=str(uuid.UUID(bytes=hashlib.md5(('meetmekit.synthetic-fixture-request.v1\nMANUAL\n'+m[3]).encode('utf8')).digest(),version=3))
   need(v['owner_id']==OWNER and v['agent_config_id']=='f1800000-0000-4000-8000-000000000102' and v['agent_principal']=='synthetic-manual-reviewer' and v['request_id']==rid and type(v['result_revision']) is int and v['result_revision']==1 and str(uuid.UUID(v['result_id']))==v['result_id'] and uuid.UUID(v['result_id']).version==4)
   supplied=v.get('result_digest');unsigned=dict(v);unsigned.pop('result_digest',None)
   need(supplied==sha(json.dumps(unsigned,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf8')))
   need(type(v.get('summary')) is str and type(v.get('entries')) is list and all(type(e) is dict and set(e)=={'kind','text','transcript_version_digest'} and e.get('transcript_version_digest')==m[3] and e.get('kind') in ('decision','observation','question','action_draft') and type(e.get('text')) is str for e in v['entries']))
   expected_insights="MANUAL SYNTHETIC REVIEW — AUTHENTICATED TEST FILE ONLY\n"+v['summary']+''.join('\n\n'+e['kind']+': '+e['text'] for e in v['entries'])
   need(insights==expected_insights);metrics['result_kind']='manual_authenticated_test_file';metrics['expected_manual_result_digest']=supplied
  metrics['displayed_result_sha256']=sha(insights)
 return metrics
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--exact-synthetic-ui-xml',type=pathlib.Path,required=True);p.add_argument('--exact-journal-dir',type=pathlib.Path,required=True);p.add_argument('--expected-manual-response',type=pathlib.Path);p.add_argument('--expected-manual-response-sha256');p.add_argument('--phase',choices=['ready','reopen','scripted-receipt','manual-receipt','stored','cold'],required=True);a=p.parse_args();need(a.exact_synthetic_ui_xml.is_file() and not a.exact_synthetic_ui_xml.is_symlink() and 0<a.exact_synthetic_ui_xml.stat().st_size<=1024*1024);root=ET.parse(a.exact_synthetic_ui_xml).getroot();need((a.expected_manual_response is None)==(a.expected_manual_response_sha256 is None));response_bytes=None if a.expected_manual_response is None else bounded(a.expected_manual_response,131072);need(response_bytes is None or sha(response_bytes)==a.expected_manual_response_sha256);response=None if response_bytes is None else json.loads(response_bytes);print(json.dumps(verify(root,a.phase,journal(a.exact_journal_dir),response),sort_keys=True))
