"""Independent actual recorded AAC waveform versus pinned artificial input.
Test-only; no arbitrary path, media export, microphone, text, or raw logging.
"""
import array, hashlib, math, pathlib, subprocess, sys
from pinned_virtual_speech import RATE,load_pcm,Hold,need

def envelope(pcm,rate):
    need(len(pcm)%2==0 and 2*rate<=len(pcm)<=90*rate*2,'PCM_RECEIPT_BOUND')
    frames=array.array('h');frames.frombytes(pcm)
    if sys.byteorder!='little':frames.byteswap()
    step=rate//10;out=[]
    for i in range(0,len(frames)-step+1,step):
        vals=frames[i:i+step];out.append(math.sqrt(sum(x*x for x in vals)/step))
    return out

def correlate(ref,actual):
    need(len(ref)>=140 and len(actual)>=len(ref),'SPEECH_DURATION_RECEIPT')
    # Accept leading/trailing recorder silence, not synthetic output substitution.
    ref_mean=sum(ref)/len(ref);x=[v-ref_mean for v in ref];xx=sum(v*v for v in x)
    need(xx>0,'SYNTHETIC_REFERENCE_ENERGY');best=-1.0
    for k in range(len(actual)-len(ref)+1):
        part=actual[k:k+len(ref)];mean=sum(part)/len(part);y=[v-mean for v in part];yy=sum(v*v for v in y)
        if yy<=0:continue
        best=max(best,sum(a*b for a,b in zip(x,y))/math.sqrt(xx*yy))
    return best

def validate_recorded_speech(recorded_path,expected_sha,reference_pcm,decoder='/usr/bin/ffmpeg'):
    p=pathlib.Path(recorded_path);need(p.resolve()==p and p.is_file() and p.stat().st_size<=4*1024*1024,'RECORDED_RECEIPT_SCOPE')
    need(hashlib.sha256(p.read_bytes()).hexdigest()==expected_sha,'RECORDED_DIGEST')
    try:raw=subprocess.run([decoder,'-v','error','-nostdin','-i',str(p),'-f','s16le','-ac','1','-ar','16000','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=True).stdout
    except (OSError,subprocess.SubprocessError):raise Hold('RECORDED_DECODE') from None
    ref=envelope(reference_pcm,RATE);actual=envelope(raw,16000);score=correlate(ref,actual)
    active=sum(1 for rms in actual if rms>=100)
    # Predeclared conservative positive-speech receipt; not acoustic quality.
    need(active>=40 and score>=0.60,'RECORDED_SPEECH_WAVEFORM_HOLD')
    return {'active_deciseconds':active,'envelope_correlation_ppm':int(score*1000000)}
