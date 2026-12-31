"""Host-independent parser for an exact disposable app-private journal export.
No device commands, no writes, no caller-selected arbitrary audio files.
Runner must first admit the permissionless package and privately export
only its sole exact meeting directory, with no symlinks or extra files.
"""
import hashlib,json,pathlib,uuid,datetime
FIXTURE_SHA='97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7'
BYTES=105413
TITLE='Synthetic product workflow — not a recording'
DOMAIN='meetmekit.synthetic-product-journal.v1'
def need(ok):
 if not ok:raise ValueError('FIXTURE_JOURNAL_ORACLE_HOLD')
def sha(x):return hashlib.sha256(x if isinstance(x,bytes) else x.encode('utf8','strict')).hexdigest()
def uid(s):
 try:return type(s) is str and str(uuid.UUID(s))==s and uuid.UUID(s).int!=0 and uuid.UUID(s).version==4
 except (ValueError,TypeError,AttributeError):return False
def unique(pairs):
 result={}
 for k,v in pairs:
  need(k not in result);result[k]=v
 return result
def time(s):
 try:return type(s) is str and s.endswith('Z') and datetime.datetime.fromisoformat(s[:-1]+'+00:00').tzinfo is not None
 except (ValueError,TypeError):return False
def bounded(p,maxsize):
 need(p.is_file() and not p.is_symlink() and p.resolve()==p and 0<p.stat().st_size<=maxsize)
 with p.open('rb') as f:data=f.read(maxsize+1)
 need(0<len(data)<=maxsize and p.stat().st_size==len(data));return data
def journal(directory):
 # Reject relative/normalized aliases and any mismatched meeting ID.
 need(isinstance(directory,pathlib.Path) and directory.is_absolute() and directory.resolve()==directory and directory.is_dir() and not directory.is_symlink() and uid(directory.name))
 raw=bounded(directory/'meeting.json',1024*1024)
 m=json.loads(raw.decode('utf8','strict'),object_pairs_hook=unique,parse_constant=lambda _:need(False))
 need(type(m) is dict and set(m)=={'meeting_id','title','started_at','consent','items','state','automatic_upload','endpoint','token_key','ended_at','delivery'})
 mid=m['meeting_id'];need(uid(mid) and mid==directory.name and m['title']==TITLE and m['state']=='finished' and m['delivery']=='local' and m['consent'] is True and m['automatic_upload'] is False and m['endpoint']==m['token_key']=='' and time(m['started_at']) and time(m['ended_at']))
 need(type(m['items']) is list and len(m['items'])==1);item=m['items'][0]
 need(type(item) is dict and set(item)=={'id','kind','captured_at','filename','mime','sha256','size_bytes'})
 seg=item['id'];need(uid(seg) and mid!=seg and item['kind']=='audio' and item['mime']=='audio/mp4' and item['filename']==seg+'.m4a' and item['sha256']==FIXTURE_SHA and type(item['size_bytes']) is int and item['size_bytes']==BYTES and time(item['captured_at']))
 need({p.name for p in directory.iterdir()}=={'meeting.json',seg+'.m4a'})
 audio=bounded(directory/(seg+'.m4a'),BYTES);need(len(audio)==BYTES and sha(audio)==FIXTURE_SHA)
 digest=sha(raw)
 return {'meeting_id':mid,'segment_id':seg,'manifest_sha256':digest,'binding':sha('\n'.join((DOMAIN,mid,seg,digest,FIXTURE_SHA))+'\n')}
