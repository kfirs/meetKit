"""Strict test-only adapter for exact official emulator build 17302827.
No commands to enable physical mic, no alternate gRPC RPCs/endpoints, no device
launch or provisioning. Outer disposable runner proves namespace and exact PID.
"""
import hashlib, os, pathlib, re, socket, stat, subprocess, threading, time
PORT=8554
PROTO_SHA='49c279d81bc4fe8087e82b3345a4355095f28a678248f77345123c8dff7a97dc'
AAC_SHA='97243abbb19ea7ea29a044575aecde12347133a47c66e1f21bc61c86151177f7'
RATE=44100; CHUNK=RATE//50*2
PREFIX='/android.emulation.control.EmulatorController/'
class Hold(Exception):pass

def need(ok,code):
    if not ok:raise Hold(code)

def verify_grpc_argv(args):
    """Additional predicate after existing host-process safety verifier.
    Require default loopback listener with explicit token authorization.
    An explicit -grpc port requests wildcard binding and is forbidden.
    """
    need(type(args) is list and all(type(a) is str for a in args),'GRPC_ARGV')
    flags=[a for a in args if a.startswith('-grpc') or a.startswith('-gnss-grpc')]
    need(flags==['-grpc-use-token'],'GRPC_FLAGS')
    need(not any(a=='-port' or a=='-ports' or a.startswith('-port=') or a.startswith('-ports=') for a in args),'FIXED_PORT_OVERRIDE')
    need(not set(args)&{'-qemu','-audio','-audio-in','-audio-out','-audiodev','-allow-host-audio','-webcam'},'MEDIA_OVERRIDE')
    return True

LISTENER_PREFIX={5554:'CONSOLE',5555:'ADB',8554:'GRPC'}
LISTENER_SUFFIXES=('ABSENT','DUPLICATE','LOOPBACK','OWNER','READ')
LISTENER_CODES=frozenset(prefix+'_LISTENER_'+suffix for prefix in LISTENER_PREFIX.values() for suffix in LISTENER_SUFFIXES)

# Exact emulator 17302827 source 380d155cdad3474398a59ebbef25122b5eddcfa5,
# android/android-emu/android/console.cpp: android_console_start opens both
# socket_loopback4_server and socket_loopback6_server independently.
# Same exact pinned source android/android-emu/android/emulation/AdbHostListener.cpp
# uses createTcpLoopbackServer with kIPv4AndOptionalIPv6 (or IPv6 only).
_DUAL_LOOPBACK_OWNED=re.compile(r'users:\(\("[A-Za-z0-9_.-]{1,64}",pid=([1-9][0-9]*),fd=[0-9]+\)\)')

def dual_listener_observation(raw,pid,port):
    """Return finite redacted receipt, hold code (or None), selected address(es).
    No diagnostic contains addresses, PIDs, process names, or raw socket text.
    """
    need(type(port) is int and port in (5554,5555),'GRPC_LISTENER_READ')
    label=LISTENER_PREFIX[port]
    ipv4,ipv6=f'127.0.0.1:{port}',f'[::1]:{port}'
    if type(raw) is not str or len(raw)>65536 or type(pid) is not int or pid<=1:
        return f'HOST_{label}_LISTENERS:V4_0:V6_0:OTHER_0:OWNER_INVALID',label+'_LISTENER_READ',None
    rows=[x.strip() for x in raw.splitlines() if x.strip()]
    addresses=[];owners=[];other=0
    for row in rows:
        columns=row.split(maxsplit=5)
        if len(columns)!=6 or columns[0]!='LISTEN' or not all(re.fullmatch(r'[0-9]+',x) for x in columns[1:3]) or (columns[3],columns[4]) not in {(ipv4,'0.0.0.0:*'),(ipv6,'[::]:*')}:
            other+=1
        else:
            addresses.append(columns[3])
        owner=_DUAL_LOOPBACK_OWNED.fullmatch(columns[5]) if len(columns)==6 else None
        owners.append('MATCH' if owner and owner.group(1)==str(pid) else 'FOREIGN' if owner else 'INVALID')
    v4=addresses.count(ipv4);v6=addresses.count(ipv6)
    owner='NONE' if not rows else 'INVALID' if 'INVALID' in owners else 'FOREIGN' if 'FOREIGN' in owners else 'MATCH'
    count=lambda n:str(n) if n<=2 else 'MANY'
    receipt=f'HOST_{label}_LISTENERS:V4_{count(v4)}:V6_{count(v6)}:OTHER_{count(other)}:OWNER_{owner}'
    code=(label+'_LISTENER_ABSENT' if not rows else
          label+'_LISTENER_DUPLICATE' if len(rows)>2 or v4>1 or v6>1 else
          label+'_LISTENER_LOOPBACK' if other else
          label+'_LISTENER_OWNER' if owner!='MATCH' else None)
    return receipt,code,None if code else ','.join(sorted(addresses))

def verify_fixed_listener(raw,pid,port):
    """Console and ADB permit one exact owned literal listener per family.
    gRPC still requires a singleton.
    A bounded finite reason, never raw socket output, is returned on HOLD.
    """
    need(type(port) is int and port in LISTENER_PREFIX,'GRPC_LISTENER_READ')
    prefix=LISTENER_PREFIX[port]+'_LISTENER_'
    if port in (5554,5555):
        _,code,selected=dual_listener_observation(raw,pid,port)
        need(code is None,code)
        return selected
    need(type(raw) is str and len(raw)<=65536 and type(pid) is int and pid>1,prefix+'READ')
    rows=[x.strip() for x in raw.splitlines() if x.strip()]
    need(bool(rows),prefix+'ABSENT')
    need(len(rows)==1,prefix+'DUPLICATE')
    line=rows[0];columns=line.split()
    need(len(columns)>=6 and columns[0]=='LISTEN' and columns[3] in {'127.0.0.1:'+str(port),'[::1]:'+str(port)},prefix+'LOOPBACK')
    need(re.findall(r'pid=([0-9]+)',line)==[str(pid)],prefix+'OWNER')
    return columns[3]

def verify_listener_receipt(raw,pid):
    return verify_fixed_listener(raw,pid,PORT)

def verify_exact_listener(pid):
    try:raw=subprocess.check_output(['ss','-H','-ltnp','sport = :8554'],text=True,stderr=subprocess.PIPE,timeout=5)
    except (OSError,subprocess.SubprocessError):raise Hold('GRPC_LISTENER_READ') from None
    return verify_listener_receipt(raw,pid)

def varint(n):
    need(type(n) is int and 0<=n<2**64,'PROTO_UINT');out=bytearray()
    while n>=128:out.append((n&127)|128);n>>=7
    out.append(n);return bytes(out)
def length_field(field,data):return varint(field*8+2)+varint(len(data))+data
# Exact descriptor AudioFormat {samplingRate=1,channels=2 [Mono=0],
# format=3 [S16=1],mode=4 [blocking=0]}; AudioPacket {format=1,audio=3}.
FORMAT=varint(8)+varint(RATE)+varint(24)+varint(1)
def packet(data,first=False):
    need(type(data) is bytes and 0<len(data)<=CHUNK and len(data)%2==0,'PCM_CHUNK')
    return (length_field(1,FORMAT) if first else b'')+length_field(3,data)

def verify_state(raw):
    # Exact MicrophoneState bool realAudioEnabled field #1 default false.
    need(raw in (b'',b'\x08\x00'),'PHYSICAL_MIC_UNCONFIRMED')

def private_token(info_path,pid):
    p=pathlib.Path(info_path);need(p.name==f'pid_{pid}_info.ini' and p.parent.name=='running' and p.resolve()==p and p.is_file(),'GRPC_DISCOVERY_PATH')
    st=p.stat();need(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_size<=16384,'GRPC_DISCOVERY_SCOPE')
    # File may be readable to same disposable runner, but parent isolated home
    # must be private. Caller checks parent permissions before startup.
    txt=p.read_bytes().decode('utf-8','strict');tokens=re.findall(r'(?m)^grpc\.token=([A-Za-z0-9_.+/=-]{16,512})$',txt)
    ports=re.findall(r'(?m)^grpc\.port=([0-9]+)$',txt)
    need(len(tokens)==1 and ports==[str(PORT)],'GRPC_DISCOVERY_IDENTITY');return tokens[0]

def load_pcm(fixture,decoder='/usr/bin/ffmpeg'):
    path=pathlib.Path(fixture);need(path.name=='short.m4a' and path.resolve()==path and path.is_file() and path.stat().st_size==105413,'SYNTHETIC_FIXTURE_SCOPE')
    need(hashlib.sha256(path.read_bytes()).hexdigest()==AAC_SHA,'SYNTHETIC_FIXTURE_HASH')
    # Exact checked-in synthetic speech only; no arbitrary audio path/URI.
    try:out=subprocess.run([decoder,'-v','error','-nostdin','-i',str(path),'-f','s16le','-ac','1','-ar',str(RATE),'pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,check=True).stdout
    except (OSError,subprocess.SubprocessError):raise Hold('FIXTURE_DECODE') from None
    need(14*RATE*2<=len(out)<=18*RATE*2 and len(out)%2==0 and any(out),'FIXTURE_PCM');return out

class SpeechInjection:
    """Authenticate only to authorized disposable loopback endpoint. Caller passes
    exact existing host-boundary and actual recorder-positive observation callbacks.
    Start first bounded silence packet before the visible recording gesture, signal
    positive capture only after ordinary recorder/AppOps/notice evidence. Do not
    fall back to physical input or fabricate a seal if registration fails.
    """
    def __init__(self,grpc,token,boundary,pcm,endpoint):
        need(endpoint in {'127.0.0.1:'+str(PORT),'[::1]:'+str(PORT)},'GRPC_LISTENER_LOOPBACK');self.endpoint=endpoint
        need(grpc.__version__=='1.76.0' and type(token) is str and len(token)>=16,'GRPC_CLIENT');self.grpc=grpc;self._token=token;self.boundary=boundary;self.pcm=pcm;self.active=threading.Event();self.stop=threading.Event();self.completed=threading.Event();self.error=None;self.total=0;self._thread=None
        need(14*RATE*2<=len(pcm)<=18*RATE*2 and len(pcm)%2==0,'FIXTURE_PCM')
    def _connect(self):
        self._assert_endpoint();return self.grpc.insecure_channel(self.endpoint,options=[('grpc.enable_retries',0)])
    def _assert_endpoint(self):
        need(self.boundary()==self.endpoint,'GRPC_LISTENER_CHANGED')
    def preflight(self):
        with self._connect() as c:
            call=c.unary_unary(PREFIX+'getMicrophoneState',request_serializer=lambda b:b,response_deserializer=lambda b:b)
            try:call(b'',timeout=3);raise Hold('GRPC_UNAUTHENTICATED_ACCEPTED')
            except self.grpc.RpcError as e:need(e.code() in {self.grpc.StatusCode.UNAUTHENTICATED,self.grpc.StatusCode.PERMISSION_DENIED},'GRPC_AUTH_UNKNOWN')
            try:verify_state(call(b'',timeout=3,metadata=(('authorization','Bearer '+self._token),)))
            except self.grpc.RpcError:raise Hold('GRPC_AUTH_OR_MIC') from None
        self._assert_endpoint()
    def start(self):
        self.preflight();need(self._thread is None,'GRPC_ALREADY_STARTED')
        def stream():
            yield packet(bytes(CHUNK),True)
            if not self.active.wait(25) or self.stop.is_set():raise Hold('CAPTURE_NOT_CONFIRMED')
            self._assert_endpoint()
            # Exact blocking mode, 20ms bounded packets; offset/bytes counted.
            for i in range(0,len(self.pcm),CHUNK):
                if self.stop.is_set():raise Hold('INJECTION_STOPPED')
                chunk=self.pcm[i:i+CHUNK];yield packet(chunk);self.total+=len(chunk)
        def run():
            try:
                with self._connect() as c:
                    call=c.stream_unary(PREFIX+'injectAudio',request_serializer=lambda b:b,response_deserializer=lambda b:b)
                    raw=call(stream(),timeout=60,metadata=(('authorization','Bearer '+self._token),));need(raw==b'' and self.total==len(self.pcm),'INJECTION_INCOMPLETE')
                self._assert_endpoint();self.error=None
            except (Hold,self.grpc.RpcError):self.error='INJECTION_HOLD'
            except Exception:self.error='INJECTION_UNKNOWN'
            finally:self.completed.set()
        self._thread=threading.Thread(target=run,name='synthetic-speech',daemon=True);self._thread.start()
    def capture_confirmed(self,positive_recorder):
        self._assert_endpoint();need(self._thread is not None and not self.completed.is_set() and positive_recorder() is True,'CAPTURE_NOT_CONFIRMED');self.active.set()
    def await_complete(self):
        need(self.completed.wait(45) and self.error is None and self.total==len(self.pcm),'INJECTION_HOLD');self._assert_endpoint()
    def close(self):
        self.stop.set();self.active.set();need(self._thread is None or self.completed.wait(65),'INJECTION_CLEANUP_HOLD');self._assert_endpoint()
