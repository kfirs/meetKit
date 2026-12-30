"""Hooks consumed by exact reviewed journeytest runner copy only.
No import/constructor side effects; strict outer capture guard remains required.
"""
import pathlib, re, subprocess, tempfile, time, hashlib, json, os
from journeytest_after_capture import PACKAGE,ACTIVITY,JourneyExtension,Hold,need,uid,sha
from journeytest_native_adapter import AndroidUi,Pairer
from pinned_virtual_speech import SpeechInjection,load_pcm,private_token,verify_exact_listener,verify_grpc_argv,PORT,PROTO_SHA
from positive_speech_receipt import validate_recorded_speech
EXPECTED_LITERALS=('דנה','שישי','לא לפרסם','שלישי','ארבעים ושניים','מאיה','הגיבוי','מסד הנתונים')

class Hooks:
    def __init__(self,*,repo,serial,emulator_pid,netns,host_boundary,assert_offline,adb,sh,dump,focus,scroll,assert_op,notice,wait_status,history,tap,manifest_raw,verify_original_audio,stage):
        self.repo=pathlib.Path(repo).resolve();self.serial=serial;self.pid=emulator_pid;self.netns=netns;self.host_boundary=host_boundary;self.assert_offline=assert_offline;self.adb=adb;self.sh=sh;self.assert_op=assert_op;self.notice=notice;self.wait_status=wait_status;self.history=history;self.tap=tap;self.manifest_raw=manifest_raw;self.verify_original_audio=verify_original_audio;self.stage=stage
        need(serial=='emulator-5554' and type(emulator_pid) is int and emulator_pid>1 and re.fullmatch('[A-Za-z0-9_-]+',netns),'HOOK_SCOPE')
        self._root=pathlib.Path(tempfile.mkdtemp(prefix='meetmekit-journeytest-private-',dir=os.environ['TMPDIR']));need(self._root.stat().st_mode&0o077==0,'HOOK_PRIVATE_DIR');self._pair_root=self._root/'fixture';self._pair_root.mkdir(mode=0o700)
        self.ui=AndroidUi(boundary=self.assert_offline,adb=adb,sh=sh,dump=dump,focus=focus,scroll=scroll,cold_reopen=self._cold_reopen,original_audio=verify_original_audio,meeting_title='Synthetic product capture A');self.ext=JourneyExtension(self.ui,self.stage)
        self.injection=None;self.pair=None
    def boundary(self):
        need(self.host_boundary() is True,'HOOK_HOST_BOUNDARY');self.assert_offline()
    def install_model(self):self.boundary();self.ext.install_model();self.boundary()
    def _verified_grpc(self):
        need(self.host_boundary() is True,'HOOK_HOST_BOUNDARY')
        proc=pathlib.Path('/proc')/str(self.pid);withargs=(proc/'cmdline').read_bytes().decode('utf-8','strict').rstrip('\x00').split('\x00');verify_grpc_argv(withargs);endpoint=verify_exact_listener(self.pid)
        proto=pathlib.Path(os.environ['ANDROID_HOME'])/'emulator/lib/emulator_controller.proto';need(proto.is_file() and hashlib.sha256(proto.read_bytes()).hexdigest()==PROTO_SHA,'GRPC_PROTO_HASH')
        need(self.host_boundary() is True,'HOOK_HOST_BOUNDARY');return endpoint
    def start_speech(self):
        need(self.injection is None,'INJECTION_DUPLICATE');self.boundary();endpoint=self._verified_grpc();import grpc
        info=pathlib.Path(os.environ['ANDROID_USER_HOME'])/'avd/running'/f'pid_{self.pid}_info.ini';need(info.parent.parent.parent.stat().st_mode&0o077==0,'GRPC_HOME_SCOPE');token=private_token(info,self.pid)
        pcm=load_pcm(self.repo/'experiments/product-transcription-smoke/assets/aac/short.m4a');self.injection=SpeechInjection(grpc,token,self._verified_grpc,pcm,endpoint);self.injection.start();self.stage('GRPC_AUTH_MIC_OFF')
    def actual_first_segment(self,positive_recorder):
        need(self.injection is not None,'INJECTION_MISSING');self.boundary();self.injection.capture_confirmed(positive_recorder);self.injection.await_complete();self.stage('SYNTHETIC_INJECTION_COMPLETE');self.injection.close();self.boundary()
    def validate_first_audio(self,recorded_tmp,expected_sha):
        need(self.injection is not None,'INJECTION_MISSING');self.boundary();r=validate_recorded_speech(pathlib.Path(recorded_tmp).resolve(),expected_sha,self.injection.pcm);self.stage('RECORDED_POSITIVE_AUDIO');return r
    def _write_pair(self,data):
        self.boundary();need(type(data) is bytes and 0<len(data)<=4096,'PAIR_BOUND');p='no_backup/journeytest-pairing-v1.json'
        cmd=f"run-as {PACKAGE} sh -c 'umask 077; set -C; cat > {p}'"
        try:r=subprocess.run(['adb','-s',self.serial,'exec-in',cmd],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10,check=True)
        except (OSError,subprocess.SubprocessError):raise Hold('PAIR_WRITE') from None
        need(not r.stdout.strip() and self.ui.private_read(p,4096)==data,'PAIR_WRITEBACK');self.boundary()
    def _reverse_inventory(self):
        self.boundary();return self.adb('reverse','--list',timeout=5).decode('ascii','strict').strip().splitlines()
    def _reverse(self,port):
        need(type(port) is int and 1024<=port<=65535 and not self._reverse_inventory(),'REVERSE_FRESH');target='tcp:'+str(port)
        need(not self.adb('reverse',target,target,timeout=5).strip(),'REVERSE_RESPONSE')
        lines=self._reverse_inventory();need(len(lines)==1 and lines[0].split() in [['host-0',target,target],[self.serial,target,target]],'REVERSE_BINDING')
    def _remove_reverse(self,port):
        target='tcp:'+str(port);lines=self._reverse_inventory();need(len(lines)==1 and lines[0].split() in [['host-0',target,target],[self.serial,target,target]],'REVERSE_BINDING')
        self.adb('reverse','--remove',target,timeout=5);need(not self._reverse_inventory(),'REVERSE_TEARDOWN')
    def _cold_reopen(self,meeting):
        self.boundary();need(uid(meeting),'COLD_MEETING');old=self.sh('pidof',PACKAGE,timeout=5).strip();need(re.fullmatch('[0-9]+',old),'COLD_OLD_PID');self.sh('am','force-stop',PACKAGE,timeout=5);self.assert_op(False)
        empty=self.sh('sh','-c',f'pidof {PACKAGE} || true',timeout=5).strip();need(not empty,'COLD_OLD_PID_ALIVE');self.sh('am','start','-W','-n',PACKAGE+'/'+ACTIVITY,timeout=20);self.wait_status('Microphone not observed');new=self.sh('pidof',PACKAGE,timeout=5).strip();need(re.fullmatch('[0-9]+',new) and new!=old,'COLD_NEW_PID');self.history();self.boundary()
    def finished_journey(self,meeting):
        self.boundary();self.assert_op(False);self.notice(False);self.pair=Pairer(self._pair_root,self.repo/'experiments/active-agent-fixture/local_agent_fixture.py',self.ui,self._write_pair,self._reverse,self._remove_reverse,self.boundary)
        return self.ext.run(meeting,self.manifest_raw(meeting),EXPECTED_LITERALS,self.pair)
    def close(self):
        # Never emit raw role token or raw source; exact outer runner tears down
        # the dedicated temporary namespace and deletes its own workspace.
        if self.pair is not None:self.pair.close()
        if self.injection is not None:self.injection.close()
