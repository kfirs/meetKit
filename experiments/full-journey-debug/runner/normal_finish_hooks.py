"""Adapter for previously-qualified core stock virtual-silence capture runner.

No speech RPC, no pairing, no network service, no provider, no writes to app data.
Only exact test package private reads and existing app visible model-install action.
Outer source pins and kernel/guest boundaries must be verified before construction.
"""
import hashlib
import pathlib
import re
import subprocess
from normal_finish_oracle import (Hold, need, inspect, cold_identical, INSTALL, OWNER,
                                  PREF, WITNESS_DIR, MAX_AUDIO, is_uuid, installation)

PACKAGE = "com.inpersonmeetkit.app.journeytest"

def no_grpc(runner=subprocess.run):
    try:
        result=runner(["ss","-H","-ltnp","sport = :8554"],stdout=subprocess.PIPE,
                      stderr=subprocess.PIPE,timeout=5,check=False)
    except (OSError,subprocess.SubprocessError):
        raise Hold("GRPC_QUERY_FAILED") from None
    need(result.returncode == 0 and result.stderr == b"", "GRPC_QUERY_FAILED")
    need(result.stdout == b"", "GRPC_UNEXPECTED")

def no_adb_mapping(mode,runner=subprocess.run):
    """Exact pinned Linux adb successful list query.
    adb_query_command prints an LF even for an empty reply. Do not strip
    whitespace or permit any additional byte or stderr.
    """
    need(mode in ("forward","reverse"),"ADB_MAPPING_MODE")
    prefix="ADB_"+mode.upper()+"_"
    try:
        result=runner(["adb","-s","emulator-5554",mode,"--list"],stdout=subprocess.PIPE,
                      stderr=subprocess.PIPE,timeout=5,check=False)
    except (OSError,subprocess.SubprocessError):
        raise Hold(prefix+"QUERY_FAILED") from None
    need(result.returncode==0 and result.stderr==b"","%sQUERY_FAILED"%prefix)
    need(type(result.stdout) is bytes and result.stdout in (b"",b"\n"),prefix+"MAPPING_PRESENT")
    return True

class Hooks:
    def __init__(self, *, host_boundary, assert_offline, assert_op, assert_prestart, notice, adb, sh, ui, stage):
        self.host_boundary=host_boundary; self.assert_offline=assert_offline
        self.assert_op=assert_op; self.assert_prestart=assert_prestart; self.notice=notice; self.adb=adb; self.sh=sh
        self.ui=ui; self.stage=stage
        self.install_before=None; self.owner_kind=None; self.frames={}; self.first=None; self.after_capture=False
    def boundary(self):
        need(self.host_boundary() is True,"HOST_BOUNDARY");no_grpc()
        self.assert_offline()
        for mode in ("forward","reverse"):
            no_adb_mapping(mode)
        return True
    def terminal(self):
        self.boundary()
        if self.after_capture:self.assert_op(False)
        else:need(self.assert_prestart() is True,"PRESTART_NOT_DENIED")
        self.notice(False);return True
    def allow_path(self,path,meeting=None):
        need(type(path) is str and len(path)<=300,"PRIVATE_PATH")
        fixed={INSTALL,OWNER,PREF}
        if meeting is not None:
            need(is_uuid(meeting),"MEETING_SCOPE")
            fixed.update({WITNESS_DIR+"/"+meeting+".json","files/meetings/"+meeting+"/meeting.json"})
            if path.startswith("files/meetings/"+meeting+"/"):
                leaf=path.rsplit("/",1)[-1]
                if leaf.endswith(".m4a") and is_uuid(leaf[:-4]) and path.count("/")==3:return
        need(path in fixed,"PRIVATE_PATH")
    def read(self,path,maxlen,meeting=None):
        self.allow_path(path,meeting)
        self.terminal()
        meta=self.sh("run-as",PACKAGE,"stat","-c","%F:%s",path,timeout=5).strip()
        match=re.fullmatch(r"regular file:([0-9]+)",meta)
        need(match and 0<int(match.group(1))<=maxlen,"PRIVATE_SIZE");size=match.group(1)
        data=self.adb("exec-out","run-as",PACKAGE,"head","-c",str(maxlen+1),path,timeout=20)
        observed=self.sh("run-as",PACKAGE,"sha256sum",path,timeout=5).strip().split()
        need(type(data) is bytes and len(data)==int(size) and len(observed)==2
             and observed==[hashlib.sha256(data).hexdigest(),path],"PRIVATE_READ_DIGEST")
        self.terminal();return data
    def inventory(self,path,meeting=None):
        fixed={"files","files/meetings","no_backup","shared_prefs",WITNESS_DIR,"."}
        if meeting is not None:
            need(is_uuid(meeting),"MEETING_SCOPE");fixed.add("files/meetings/"+meeting)
        need(path in fixed,"PRIVATE_PATH");self.terminal()
        names=self.sh("run-as",PACKAGE,"ls","-1A",path,timeout=5).splitlines()
        need(len(names)<=32 and all(re.fullmatch("[a-zA-Z0-9_.-]{1,128}",x) for x in names)
             and len(set(names))==len(names),"PRIVATE_INVENTORY")
        self.terminal();return names
    def install_model(self):
        self.terminal()
        self.ui.open_settings();self.stage("D1_MODEL_SETTINGS")
        self.ui.open_install();self.stage("D1_MODEL_BUTTON")
        self.ui.confirm_install();self.stage("D1_MODEL_CONSENT")
        self.ui.wait_verified();self.stage("D1_MODEL_VERIFIED")
        self.install_before=self.read(INSTALL,36);installation(self.install_before)
        need("legacy-audio-proof-v1" not in self.inventory("no_backup"),"PREEXISTING_WITNESS")
        roots=self.inventory(".")
        if "files" not in roots:self.owner_kind="legacy_preference"
        else:
            entries=self.inventory("files")
            need(not {"canonical-meetings-v1","canonical-media-v1","capture-owner-v1.json.bak","capture-owner-v1.json.new"}.intersection(entries),"OWNER_PREEXISTING")
            if "capture-owner-v1.json" in entries:
                # This fresh normal-recorder route does not provision canonical
                # ownership. Existing owner means fixture not truly fresh.
                raise Hold("OWNER_PREEXISTING")
            if "meetings" in entries:need(self.inventory("files/meetings")==[],"MEETING_PREEXISTING")
            self.owner_kind="legacy_preference"
        self.ui.return_capture();self.stage("D1_MODEL_CAPTURE");self.terminal();self.stage("D1_MODEL_INSTALLATION")
    def native_audio_frames(self, item, sample_count):
        need(is_uuid(item.get("id")) and item["id"] not in self.frames
             and type(item.get("sha256")) is str and re.fullmatch("[0-9a-f]{64}",item["sha256"])
             and type(item.get("size_bytes")) is int and 0<item["size_bytes"]<=MAX_AUDIO
             and type(sample_count) is int and 0<sample_count<=180*44100,"DECODE_SCOPE")
        self.frames[item["id"]]=(item["sha256"],item["size_bytes"],sample_count)
    def inspect(self,meeting):
        return inspect(lambda p,n:self.read(p,n,meeting),
                       lambda p:self.inventory(p,meeting),self.terminal,meeting,
                       self.install_before,self.frames,self.owner_kind)
    def finished(self,meeting):
        need(self.first is None and self.after_capture is False,"D1_STAGE_ORDER")
        self.after_capture=True;self.first=self.inspect(meeting);self.stage("D1_WRITER_PROVENANCE")
    def cold(self,meeting):
        need(self.first is not None and cold_identical(self.first,self.inspect(meeting)),"D1_STAGE_ORDER")
        self.stage("D1_COLD_PROVENANCE")
