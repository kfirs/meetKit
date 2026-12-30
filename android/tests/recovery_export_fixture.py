"""Exact synthetic sealed recovery fixture; no real capture or arbitrary paths."""
import hashlib,io,json,re,zipfile
from local_export_proof import Hold,need,MAX_MEMBER,MAX_ZIP,FIELDS
from local_media_fixture import MEETING_ID,AUDIO_ID,PHOTO6_ID,PHOTO8_ID,TITLE as SOURCE_TITLE,STAMP
TITLE="Synthetic recovery export fixture"
CANCEL_ID="9f564a10-46bc-4cde-8ce1-004ab0000005"
DIR="files/meetings/"+MEETING_ID
NAMES={"AUDIO":AUDIO_ID+".m4a","PHOTO":PHOTO6_ID+".jpg","SECOND_AUDIO":PHOTO8_ID+".m4a","STAGE_SAVE":PHOTO6_ID+".camera.tmp","STAGE_CANCEL":CANCEL_ID+".camera.tmp","MANIFEST":"meeting.json"}
SOURCE_NAMES={"AUDIO":AUDIO_ID+".m4a","PHOTO6":PHOTO6_ID+".jpg","PHOTO8":PHOTO8_ID+".jpg","MANIFEST":"meeting.json"}
MEDIA_ROLES=("AUDIO","PHOTO","SECOND_AUDIO")
RETAINED=[{"id":ident,"retention":"unverified camera source; no cleanup proof"} for ident in (PHOTO6_ID,CANCEL_ID)]
LATE=b"MEETMEKIT_SYNTHETIC_RECOVERY_LATE_FD"

def digest(raw):return hashlib.sha256(raw).hexdigest()
def row(kind,ident,raw,stamp):
 return {"id":ident,"kind":kind,"filename":ident+('.m4a' if kind=='audio' else '.jpg'),"mime":"audio/mp4" if kind=='audio' else 'image/jpeg',"captured_at":stamp,"size_bytes":len(raw),"sha256":digest(raw)}
def seal(audio,jpeg):
 need(type(audio) is bytes and 0<len(audio)<=MAX_MEMBER and type(jpeg) is bytes and 4<len(jpeg)<=MAX_MEMBER-len(LATE) and jpeg[:2]==b'\xff\xd8' and jpeg[-2:]==b'\xff\xd9','FIXTURE_SCOPE')
 return {"meeting_id":MEETING_ID,"title":TITLE,"state":"finished","started_at":STAMP,"ended_at":"2026-12-29T10:00:48Z","consent":True,"automatic_upload":False,"delivery":"local (recovery)","endpoint":"","token_key":"","recovery_required":True,"camera_original_upload_opt_in":False,"retained_camera_sources":[dict(x) for x in RETAINED],"items":[row('audio',AUDIO_ID,audio,STAMP),row('photo',PHOTO6_ID,jpeg,'2026-12-29T10:00:08Z'),row('audio',PHOTO8_ID,audio,'2026-12-29T10:00:24Z')]}

def prepare(normal):
 need(type(normal) is tuple and len(normal)==4,'FIXTURE_SCOPE')
 values={}
 for role,name,raw,sha in normal:
  need(role not in values and SOURCE_NAMES.get(role)==name and type(raw) is bytes and 0<len(raw)<=MAX_MEMBER and digest(raw)==sha,'FIXTURE_SCOPE')
  values[role]=raw
 need(set(values)==set(SOURCE_NAMES),'FIXTURE_SCOPE')
 source=json.loads(values['MANIFEST']);need(source.get('meeting_id')==MEETING_ID and source.get('title')==SOURCE_TITLE and source.get('state')=='finished' and source.get('delivery')=='local' and source.get('consent') is True and source.get('automatic_upload') is False and source.get('endpoint')==source.get('token_key')=='' and set(x['filename'] for x in source['items'])==set(SOURCE_NAMES.values())-{'meeting.json'},'FIXTURE_SCOPE')
 for role in ('AUDIO','PHOTO6','PHOTO8'):
  item=next(x for x in source['items'] if x['filename']==SOURCE_NAMES[role]);need(item['sha256']==digest(values[role]) and item['size_bytes']==len(values[role]),'FIXTURE_SCOPE')
 audio,jpeg=values['AUDIO'],values['PHOTO6'];manifest=seal(audio,jpeg)
 payload={"AUDIO":audio,"PHOTO":jpeg,"SECOND_AUDIO":audio,"STAGE_SAVE":jpeg+LATE,"STAGE_CANCEL":LATE,"MANIFEST":json.dumps(manifest,separators=(',',':')).encode()}
 return tuple((role,NAMES[role],raw,digest(raw)) for role,raw in payload.items())

def target(role,name,data,sha):
 need(NAMES.get(role)==name and type(data) is bytes and 0<len(data)<= (8192 if role=='MANIFEST' else MAX_MEMBER) and digest(data)==sha,'FIXTURE_SCOPE')
 return DIR+'/'+name

def copy(serial,role,name,data,sha,media_adb):
 dest=target(role,name,data,sha)
 need(media_adb(serial,'shell','-T',f"run-as com.inpersonmeetkit.app sh -c 'umask 077; set -C; cat > {dest}'",data=data)==b'','FIXTURE_WRITE')

def readback(serial,role,name,data,sha,media_adb):
 dest=target(role,name,data,sha)
 need(media_adb(serial,'shell','-T','run-as','com.inpersonmeetkit.app','stat','-c','%s',dest).strip()==str(len(data)).encode(),'FIXTURE_SIZE')
 need(re.fullmatch(re.escape(sha.encode())+rb' +'+re.escape(dest.encode()),media_adb(serial,'shell','-T','run-as','com.inpersonmeetkit.app','sha256sum',dest).strip()) is not None,'FIXTURE_DIGEST')
 need(media_adb(serial,'shell','-T','run-as','com.inpersonmeetkit.app','head','-c',str(len(data)+1),dest)==data,'FIXTURE_BYTES')

def exact_directory(serial,media_adb):
 raw=media_adb(serial,'shell','-T','run-as','com.inpersonmeetkit.app','ls','-1A',DIR)
 need(sorted(raw.decode('ascii','strict').splitlines())==sorted(NAMES.values()),'FIXTURE_FILES')

def exact_zip(data,fixture,media):
 need(type(data) is bytes and 0<len(data)<=MAX_ZIP and type(media) is dict and set(media)=={NAMES[x] for x in MEDIA_ROLES},'ZIP_BOUND')
 audio=media[NAMES['AUDIO']];jpeg=media[NAMES['PHOTO']];need(media[NAMES['SECOND_AUDIO']]==audio and fixture==seal(audio,jpeg),'FIXTURE_SCOPE')
 expected={k:fixture[k] for k in FIELDS};expected.update({"retained_unverified_camera_source_count":2,"unverified_local_media":[],"recovery_required":True})
 try:
  with zipfile.ZipFile(io.BytesIO(data)) as archive:
   entries=archive.infolist();need(len(entries)==4 and {x.filename for x in entries}==set(media)|{'meeting.json'},'ZIP_MEMBERS')
   for item in entries:
    need(not item.is_dir() and 0<item.file_size<=MAX_MEMBER and not(item.flag_bits&1),'ZIP_MEMBER_BOUND')
    with archive.open(item) as stream:raw=stream.read(MAX_MEMBER+1)
    need(len(raw)==item.file_size,'ZIP_SIZE')
    if item.filename=='meeting.json':
     def pairs(rows):
      need(len({k for k,_ in rows})==len(rows),'ZIP_DUPLICATE');return dict(rows)
     actual=json.loads(raw.decode('utf8','strict'),object_pairs_hook=pairs)
     need(type(actual) is dict and type(actual.get('retained_unverified_camera_source_count')) is int and actual.get('recovery_required') is True and json.dumps(actual,sort_keys=True,separators=(',',':'))==json.dumps(expected,sort_keys=True,separators=(',',':')),'ZIP_MANIFEST')
     need(CANCEL_ID.encode() not in raw and b'.camera.tmp' not in raw and LATE not in raw,'ZIP_STAGE_METADATA')
    else:need(raw==media[item.filename] and LATE not in raw,'ZIP_MEDIA')
 except (zipfile.BadZipFile,UnicodeError,ValueError,KeyError,RuntimeError) as exc:
  if isinstance(exc,Hold):raise
  raise Hold('ZIP_INVALID') from None
 return digest(data)
