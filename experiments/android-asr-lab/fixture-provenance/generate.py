from pathlib import Path
import os, sys, json, wave, hashlib, subprocess, time, platform, importlib.metadata, resource
# Refuse Python networking after public downloads. No model fetching, inference only from local files.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
def audit(event,args):
    if event.startswith("socket."):
        raise RuntimeError("Network forbidden during fixture inference: "+event)
import ctypes, errno, socket

def deny_network():
 # Linux desktop benchmark only: inherited seccomp filter blocks new socket
 # and common network operations, while local file/process operations remain.
 lib=ctypes.CDLL("libseccomp.so.2")
 lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
 lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
 lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint];lib.seccomp_rule_add.restype=ctypes.c_int
 lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_load.restype=ctypes.c_int
 lib.seccomp_release.argtypes=[ctypes.c_void_p]
 ctx=lib.seccomp_init(0x7fff0000)
 if not ctx:raise RuntimeError("seccomp init failed")
 for name in (b"socket",b"socketpair",b"connect",b"accept",b"accept4",b"bind",b"listen",b"sendto",b"sendmsg",b"sendmmsg",b"recvfrom",b"recvmsg",b"recvmmsg"):
  nr=lib.seccomp_syscall_resolve_name(name)
  if nr<0 or lib.seccomp_rule_add(ctx,0x00050000 | errno.EPERM,nr,0)!=0:
   raise RuntimeError("seccomp rule failed")
 if lib.seccomp_load(ctx)!=0:raise RuntimeError("seccomp load failed")
 lib.seccomp_release(ctx)
 try:socket.socket(socket.AF_INET,socket.SOCK_STREAM)
 except PermissionError:pass
 else:raise RuntimeError("offline assertion failed")

deny_network()
sys.addaudithook(audit)
import numpy as np
import onnxruntime as ort
ort.disable_telemetry_events()
ort.set_seed(123)
from piper_tts.voice import PiperVoice
from piper_tts.config import SynthesisConfig
from piper_tts.phonemize_espeak import EspeakPhonemizer
from renikud_onnx import G2P
LINES={"english":[["en-us","Dana will review the deadline on Friday.",["dana","friday"]],["en-us","Do not deploy the service before Tuesday.",["do not deploy","tuesday"]],["en-us","The API budget is forty two dollars.",["api","forty two dollars"]],["en-us","Maya will check PostgreSQL and cache consistency.",["maya","postgresql","cache consistency"]]],"hebrew":[["he","דנה תבדוק את המסמך ביום שישי.",["דנה","יום שישי"]],["he","לא לפרסם את השירות לפני יום שלישי.",["לא לפרסם","יום שלישי"]],["he","התקציב הוא ארבעים ושניים שקלים.",["ארבעים ושניים שקלים"]],["he","מאיה תבדוק את הגיבוי ואת מסד הנתונים.",["מאיה","גיבוי","מסד הנתונים"]]],"mixed":[["he","דנה תבדוק את",["דנה"]],["en-us","PostgreSQL backup on Friday.",["postgresql","friday"]],["he","לא לפרסם את השירות",["לא לפרסם"]],["en-us","before the API review on Tuesday.",["api","tuesday"]],["he","התקציב הוא",["התקציב"]],["en-us","forty two dollars.",["forty two dollars"]],["he","מאיה תבדוק את",["מאיה"]],["en-us","cache consistency.",["cache consistency"]]]}
root=Path(__file__).resolve().parent
models=root/'models'
out=root/'fixtures-offline'
out.mkdir(exist_ok=True)
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(models/'he_IL-noa-medium.onnx')=='83b18c0b8fad6ac00fcea5c5bdf3c1fdbec182f9eadad9f97bc423ab4e22be7d'
assert sha(models/'model.onnx')=='8b881a3a8f00283d86c6d1feea44d37e09c1ea6609a4de7d820d937e7f3dbbca'
assert sha(models/'he_IL-noa-medium.onnx.json')=='109a7a2a0739061510f318d987e81c27ba81ca57c9303444298f712f71b1082c'
assert json.loads((models/'he_IL-noa-medium.onnx.json').read_text())['speaker_id_map']=={'noa':0,'ljspeech':1}
voice=PiperVoice.load(models/'he_IL-noa-medium.onnx')
g2p=G2P(models/'model.onnx')
en=EspeakPhonemizer()
def generate_pcm(lang, sentence):
    phonemes=[list(g2p.phonemize(sentence))] if lang=='he' else en.phonemize('en-us',sentence)
    assert phonemes and all(p for p in phonemes), sentence
    not_in_map=set().union(*map(set,phonemes))-set(voice.config.phoneme_id_map)
    assert not not_in_map, (sentence,not_in_map)
    # Bypass the outdated Hebrew rule-based G2P in the released runtime.
    # Same author-specified output IPA and Piper's ID conversion; English uses Piper's packaged English phonemizer.
    voice.phonemize=lambda _text:phonemes
    start=time.monotonic()
    pcm=b''.join(chunk.audio_int16_bytes for chunk in voice.synthesize(sentence,SynthesisConfig(speaker_id=0 if lang=='he' else 1)))
    assert len(pcm)>1000 and len(pcm)%2==0
    # ffmpeg resampling uses raw PCM stdin and stdout only. No external paths/protocols.
    ff=subprocess.run(['ffmpeg','-nostdin','-v','error','-f','s16le','-ar',str(voice.config.sample_rate),'-ac','1','-i','pipe:0','-f','s16le','-ar','16000','-ac','1','pipe:1'],input=pcm,capture_output=True,check=True,timeout=20)
    x=np.frombuffer(ff.stdout,dtype='<i2')
    assert .35<len(x)/16000<25.0 and np.max(np.abs(x.astype(float)))>1000
    return ff.stdout, [''.join(p) for p in phonemes],round(time.monotonic()-start,4)
def silence(s): return bytes(2*round(s*16000))
def wav(path,p):
    with wave.open(str(path),'wb') as w: w.setparams((1,2,16000,0,'NONE','not compressed')); w.writeframes(p)
receipts=[]
for name,lines in LINES.items():
    pcm=silence(.5); cues=[]
    for i,(lang,text,terms) in enumerate(lines):
        onset=len(pcm)//2
        sample,phonemes,elapsed=generate_pcm(lang,text)
        pcm+=sample; end=len(pcm)//2
        cue_name=f'{name}-{i+1:02d}.wav'
        wav(out/cue_name,sample)
        cues.append(dict(language=lang,text=text,terms=terms,onset=onset/16000,end=end/16000,start=onset/16000,start_ms=round(onset/16),end_ms=round(end/16),cue_wav=cue_name,cue_sha256=sha(out/cue_name),phonemes=phonemes,inference_s=elapsed))
        # Match original gap after Hebrew->English mixed cue; 1s otherwise.
        pcm+=silence(.35 if name=='mixed' and lang=='he' and i+1<len(lines) else 1)
    filename=name+'.wav'; wav(out/filename,pcm)
    receipts.append(dict(name=name,id=name,path='fixtures-offline/'+filename,file=filename,noise='none',duration=len(pcm)/32000,sha256=sha(out/filename),duration_s=len(pcm)/32000,sample_rate=16000,cues=cues,reference=' '.join(c['text'] for c in cues)))
    print(name, len(cues),len(pcm)/32000,sha(out/filename),flush=True)
provenance={'dataset':'piper-naturalish-sensitivity-only','synthetic':True,'source_training_limitation':'Noa model uses generated Chatterbox Knesset speech filtered through Whisper; this is sensitivity only, not independent real-world validation.','model_source':'https://huggingface.co/thewh1teagle/piper-he-noa','model_revision':'23f8e06909e9a1e562a50f99df63e3785451379a','model_sha256':sha(models/'he_IL-noa-medium.onnx'),'config_sha256':sha(models/'he_IL-noa-medium.onnx.json'),'model_license':'CC BY 4.0, thewh1teagle, https://creativecommons.org/licenses/by/4.0/','g2p_source':'https://huggingface.co/renikud/renikud','g2p_revision':'a59c632c8cbac0f8c63f298cad77ef3a3a2547c9','g2p_sha256':sha(models/'model.onnx'),'g2p_license':'CC BY 4.0, ReNikud authors, https://creativecommons.org/licenses/by/4.0/','runtime_license':'Piper GPL-3.0-or-later (local benchmark tool only), not app dependency','runtime_versions':{n:importlib.metadata.version(n) for n in ('piper-tts','renikud-onnx','onnxruntime','numpy')},'speakers':{'he':'Noa built-in 0','en-us':'LJSpeech built-in 1'},'generation':{'noise_defaults':'model config','onnx_seed':123,'postprocess':'local ffmpeg mono pcm 16k, same pauses and reference text as control','model_speaker_clone':False,'python_socket_audit_guard':True,'seccomp_socket_syscall_denial':True},'platform':platform.platform(),'python':platform.python_version(),'ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0],'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
(out/'manifest.json').write_text(json.dumps({'fixtures':{r['name']+'_clean':r for r in receipts}},ensure_ascii=False,indent=2))
(out/'provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2))
print('PASS',sum(len(x['cues']) for x in receipts),'cues',flush=True)
