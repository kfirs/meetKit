"""Deterministic local synthetic AAC fixture recipe; no network or user audio."""
import argparse,hashlib,json,pathlib,subprocess
SHA='b92abc43cd82afbb9bb8a876690cfcfc0c1ddd1e3123ac3cf6b7876d1715a838'
VERSION='ffmpeg version 7.1.6-0+deb13u1'
def run(args):return subprocess.check_output(args,stderr=subprocess.PIPE,timeout=120)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('known_synthetic_wav',type=pathlib.Path);p.add_argument('fresh_output',type=pathlib.Path);a=p.parse_args();w=a.known_synthetic_wav;out=a.fresh_output
 if not w.is_file() or w.is_symlink() or w.stat().st_size!=509624 or digest(w)!=SHA:raise SystemExit('Unverified synthetic source')
 version=run(['ffmpeg','-version']).decode().splitlines()[0]
 if not version.startswith(VERSION+' '):raise SystemExit('Unpinned fixture encoder version')
 out.mkdir();specs={'short.m4a':['-i',str(w)],'long-a.m4a':['-stream_loop','3','-i',str(w)],'long-b.m4a':['-stream_loop','3','-i',str(w),'-af','adelay=400:all=1'],'silence.m4a':['-f','lavfi','-i','anullsrc=r=16000:cl=mono','-t','5']}
 m={'scope':'Synthetic generated Noa/ReNikud voice only; no person/meeting audio','source_sha256':SHA,'encoder':version,'fixtures':{}}
 for name,input_args in specs.items():
  path=out/name;cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-fflags','+bitexact',*input_args,'-vn','-sn','-dn','-map_metadata','-1','-c:a','aac','-b:a','64k','-ar','16000','-ac','1','-flags:a','+bitexact','-movflags','+faststart',str(path)];run(cmd)
  probe=json.loads(run(['ffprobe','-v','error','-show_entries','stream=codec_name,sample_rate,channels,duration:format=duration','-of','json',str(path)]));stream=probe['streams']
  if len(stream)!=1 or stream[0]['codec_name']!='aac' or stream[0]['sample_rate']!='16000' or stream[0]['channels']!=1:raise SystemExit('Unexpected fixture format')
  m['fixtures'][name]={'sha256':digest(path),'bytes':path.stat().st_size,'probe':probe,'recipe':input_args[0] if name=='silence.m4a' else 'exact WAV; repeated four times' if name.startswith('long') else 'exact WAV'}
 bad=out/'malformed.m4a';bad.write_bytes(b'MeetMeKit synthetic deliberately malformed AAC fixture\n');m['fixtures'][bad.name]={'sha256':digest(bad),'bytes':bad.stat().st_size,'expected':'reject container; not a native audio result'}
 (out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
