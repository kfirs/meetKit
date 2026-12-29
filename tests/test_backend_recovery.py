"""Local synthetic fault/race tests; no real models, accounts or remote delivery."""
import hashlib, io, json, os, subprocess, sys, tempfile, unittest, wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Event
from unittest.mock import patch
from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from PIL import Image

from backend import api
from backend.worker import process_one, notify_ready, RetryableBeforeSend
from backend.media import validate_media, InvalidMedia
from backend.storage import exclusive

def wav_bytes():
    buf=io.BytesIO()
    with wave.open(buf,"wb") as w:
        w.setparams((1,2,8000,0,"NONE",""))
        w.writeframes(b"\x01\x00"*8000)
    return buf.getvalue()

def png_bytes():
    buf=io.BytesIO()
    Image.new("RGB",(32,32),"orange").save(buf,"PNG")
    return buf.getvalue()

def sha(b): return hashlib.sha256(b).hexdigest()
def summary(_): return {"overview":"Synthetic", "actions":[], "decisions":[], "open_questions":[], "uncertainty":[]}
def speech(*_): return [{"start_seconds":0,"end_seconds":.5,"text":"fixture"}]
def ocr(*_): return "fixture"

class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.writer="synthetic-writer"
        self.reader="synthetic-reader"
        self.env=patch.dict(os.environ,{"MEETKIT_STORE":self.directory.name,
                        "MEETKIT_WRITER_SHA256":sha(self.writer.encode()),
                        "MEETKIT_DEFAULT_AGENT_SHA256":sha(self.reader.encode()),
                        "MEETKIT_READER_GRANTS":str(Path(self.directory.name)/"reader-grants.json"),
                        "MEETKIT_NOTIFY_EMAIL":""})
        self.env.start()
        self.client=TestClient(api.app)
        self.W={"Authorization":"Bearer "+self.writer}
        self.R={"Authorization":"Bearer "+self.reader}
    def tearDown(self):
        self.client.close();self.env.stop();self.directory.cleanup()
    def create(self,items):
        mid=uuid4(); now=datetime.now(timezone.utc)
        doc={"meeting_id":str(mid),"title":"Synthetic title","started_at":now.isoformat(),
             "ended_at":(now+timedelta(seconds=5)).isoformat(),"consent":True,
             "items":[{"id":str(iid),"kind":kind,"captured_at":now.isoformat(),"filename":"sample.bin",
                       "mime":mime,"sha256":sha(data),"size_bytes":len(data)} for iid,kind,mime,data in items]}
        self.assertEqual(self.client.post("/v1/meetings",headers=self.W,json=doc).status_code,201)
        return mid,doc
    def url(self,mid): return "/v1/meetings/"+str(mid)
    def upload(self,mid,item):
        iid,_,mime,data=item
        return self.client.put(self.url(mid)+"/items/"+str(iid),headers={**self.W,"Content-Type":mime},content=data)
    def complete(self,mid):
        return self.client.post(self.url(mid)+"/complete",headers=self.W)
    def single(self):
        item=(uuid4(),"audio","audio/wav",wav_bytes()); mid,_=self.create([item])
        self.assertEqual(self.upload(mid,item).status_code,200)
        self.assertEqual(self.complete(mid).status_code,200)
        return mid,item
    def ready(self):
        mid,_=self.single()
        self.assertTrue(process_one(mid,speech,ocr,summary))
        return mid
    def read_notification(self,mid): return json.loads((api.meeting(mid)/"notification.json").read_text())

    def test_correct_hash_does_not_make_nonmedia_valid(self):
        for kind,mime,data in [("photo","image/png",b"not a PNG"),
                               ("audio","audio/wav",png_bytes()),
                               ("photo","image/png",wav_bytes()),
                               ("photo","image/png",png_bytes()[:20]),
                               ("audio","audio/wav",wav_bytes()[:-10])]:
            with self.subTest(kind=kind,mime=mime):
                item=(uuid4(),kind,mime,data);mid,_=self.create([item])
                self.assertEqual(self.upload(mid,item).status_code,415)
                self.assertFalse(api.objpath(mid,item[0]).exists())
                self.assertEqual(self.complete(mid).status_code,409)

    def test_actual_mobile_aac_container_and_audio_mismatches(self):
        p=Path(self.directory.name)/"audio.m4a"
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i","sine=frequency=440:duration=0.3",
                        "-c:a","aac",str(p)],check=True,timeout=15)
        validate_media(p,"audio/mp4")
        with self.assertRaises(InvalidMedia): validate_media(p,"audio/wav")

    def test_all_declared_audio_families(self):
        specs=[("audio/mpeg","mp3",[]),("audio/wav","wav",[]),("audio/webm","webm",["-c:a","libopus"]),
               ("audio/aac","aac",["-c:a","aac"]),("audio/mp4a-latm","latm",["-c:a","aac","-f","latm"])]
        for mime,extension,opts in specs:
            with self.subTest(mime=mime):
                p=Path(self.directory.name)/("tone."+extension)
                subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i","sine=frequency=440:duration=0.3",
                                *opts,str(p)],check=True,timeout=15)
                validate_media(p,mime)
        p=Path(self.directory.name)/"tone.m4a"
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-f","lavfi","-i","sine=frequency=440:duration=0.3",
                        "-c:a","aac",str(p)],check=True,timeout=15)
        validate_media(p,"audio/x-m4a")

    def test_receipt_fast_path_and_legacy_recovery(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        self.assertEqual(self.upload(mid,item).status_code,200)
        # Verified objects require neither another hash nor media probe.
        with patch("backend.api.exact_blob",side_effect=AssertionError("unexpected rehash")),patch(
                "backend.api.verify_format",side_effect=AssertionError("unexpected probe")):
            self.assertTrue(self.upload(mid,item).json()["idempotent"])
            self.assertEqual(self.complete(mid).status_code,200)
            self.assertTrue(process_one(mid,speech,ocr,summary))
        mid,_=self.create([item]);p=api.objpath(mid,item[0]);p.parent.mkdir();p.write_bytes(item[3])
        self.assertFalse(api.receipt_path(mid,item[0]).exists())
        self.assertEqual(self.complete(mid).status_code,200)
        self.assertTrue(api.receipt_path(mid,item[0]).exists())

    def test_corrupt_object_cannot_complete(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        self.assertEqual(self.upload(mid,item).status_code,200)
        target=api.objpath(mid,item[0]);target.write_bytes(b"x"*len(item[3]))
        self.assertEqual(self.complete(mid).status_code,409)
        self.assertEqual(self.upload(mid,item).status_code,200)
        self.assertEqual(self.complete(mid).status_code,200)

    def test_duplicate_parallel_uploads(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: self.upload(mid,item),range(2)))
        self.assertEqual([r.status_code for r in results],[200,200])
        self.assertEqual(sorted(r.json()["idempotent"] for r in results),[False,True])
        self.assertEqual(self.complete(mid).status_code,200)

    def test_late_upload_cannot_resurrect_deleted_meeting(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,doc=self.create([item])
        started=Event(); release=Event(); original=api.verify_format
        def delayed(*args):
            started.set()
            if not release.wait(5): raise RuntimeError("test timed out")
            return original(*args)
        with ThreadPoolExecutor(max_workers=1) as pool,patch("backend.api.verify_format",delayed):
            f=pool.submit(self.upload,mid,item)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(self.client.delete(self.url(mid),headers=self.W).status_code,200)
            finally: release.set()
            self.assertEqual(f.result(5).status_code,410)
        self.assertFalse(api.meeting(mid).exists())
        self.assertEqual(self.client.post("/v1/meetings",headers=self.W,json=doc).status_code,410)
        self.assertEqual(list((Path(self.directory.name)/".uploads").iterdir()),[])

    def test_abandoned_staging_reclaimed_without_touching_active_inode(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        directory=api.staging_directory(mid);directory.mkdir(parents=True)
        abandoned=directory/"abandoned";abandoned.write_bytes(b"fixture")
        fd,tmp=api.staging_file(mid)
        try:
            self.assertFalse(abandoned.exists())
            self.assertTrue(Path(tmp).exists())
            second,other=api.staging_file(mid)
            try: self.assertTrue(Path(tmp).exists());self.assertTrue(Path(other).exists())
            finally: os.close(second)
        finally: os.close(fd)
        self.assertEqual(self.client.delete(self.url(mid),headers=self.W).status_code,200)
        self.assertFalse(directory.exists())

    def test_worker_lease_recovery_after_real_process_death(self):
        mid,_=self.single()
        script=("from backend.worker import process_one; from uuid import UUID; import os; "
                "process_one(UUID(os.environ['MID']),lambda *_:os._exit(17),lambda *_:'',lambda _:{});")
        run=subprocess.run([sys.executable,"-c",script],env={**os.environ,"MID":str(mid)},timeout=10)
        self.assertEqual(run.returncode,17)
        self.assertEqual(api.state(mid)["state"],"processing")
        self.assertTrue(process_one(mid,speech,ocr,summary))
        self.assertEqual(api.state(mid)["state"],"ready")
        self.assertEqual(api.state(mid)["attempts"],2)
        self.assertEqual(self.read_notification(mid)["state"],"pending")
        self.assertFalse(process_one(mid,speech,ocr,summary))
        self.assertEqual(self.client.get(self.url(mid)+"/report",headers=self.R).status_code,200)

    def test_recovery_attempt_limit(self):
        mid,_=self.single()
        api.atomic_json(api.meeting(mid)/"state.json",{"state":"processing","attempts":5})
        self.assertFalse(process_one(mid,speech,ocr,summary))
        self.assertEqual(api.state(mid)["state"],"processing_failed")
        self.assertEqual(self.client.delete(self.url(mid),headers=self.W).status_code,200)

    def test_processing_blocks_delete_but_not_other_meeting(self):
        mid,_=self.single();other,_=self.single();started=Event();release=Event()
        def blocked(*args):
            started.set()
            if not release.wait(5): raise RuntimeError("test timed out")
            return speech(*args)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(process_one,mid,blocked,ocr,summary)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(self.client.delete(self.url(mid),headers=self.W).status_code,409)
                self.assertFalse(process_one(mid,speech,ocr,summary))
                self.assertTrue(process_one(other,speech,ocr,summary))
            finally: release.set()
            self.assertTrue(future.result(5))
        self.assertEqual(self.client.delete(self.url(mid),headers=self.W).status_code,200)
        self.assertFalse(api.meeting(mid).exists())
        self.assertEqual(self.client.get(self.url(mid),headers=self.R).status_code,403)

    def test_stale_processing_can_be_deleted(self):
        mid,_=self.single()
        api.atomic_json(api.meeting(mid)/"state.json",{"state":"processing","claim":"old","attempts":1})
        self.assertEqual(self.client.delete(self.url(mid),headers=self.W).status_code,200)
        self.assertFalse(process_one(mid,speech,ocr,summary))

    def test_outbox_retry_success_and_ambiguous_delivery(self):
        mid=self.ready();payloads=[]
        def before_send(_,admit): raise RetryableBeforeSend()
        def accept(payload,admit): admit(); payloads.append(payload)
        self.assertFalse(notify_ready(mid,before_send,now=lambda:100))
        self.assertEqual(self.read_notification(mid)["state"],"retry_wait")
        self.assertFalse(notify_ready(mid,accept,now=lambda:101))
        self.assertTrue(notify_ready(mid,accept,now=lambda:103))
        self.assertFalse(notify_ready(mid,accept,now=lambda:105))
        self.assertEqual(len(payloads),1)
        self.assertEqual(set(payloads[0]),{"meeting_id","schema_version","event","event_id"})
        self.assertEqual(payloads[0]["event"],"meeting.ready")
        self.assertEqual(payloads[0]["meeting_id"],str(mid))
        self.assertEqual(self.client.get(self.url(mid),headers=self.R).json()["notification"]["state"],"sent")
        mid=self.ready()
        def ambiguous(_,admit): admit(); raise OSError("result unknown")
        self.assertFalse(notify_ready(mid,ambiguous))
        self.assertEqual(self.read_notification(mid)["state"],"uncertain")
        self.assertFalse(notify_ready(mid,accept))
        self.assertEqual(len(payloads),1)

    def test_interrupted_notification_no_automatic_duplicate(self):
        mid=self.ready()
        class Crash(BaseException): pass
        def crash(_,admit): admit(); raise Crash()
        with self.assertRaises(Crash): notify_ready(mid,crash)
        self.assertEqual(self.read_notification(mid)["state"],"sending")
        self.assertFalse(notify_ready(mid,lambda *_:self.fail("duplicate send")))
        self.assertEqual(self.read_notification(mid)["state"],"uncertain")

    def test_revoked_grant_prevents_notification_and_new_reads(self):
        mid=self.ready()
        with exclusive(api.root(),"grants"): api.atomic_json(api.grant_path(),{})
        self.assertFalse(notify_ready(mid,lambda *_:self.fail("unauthorized send")))
        self.assertEqual(self.client.get(self.url(mid),headers=self.R).status_code,403)

    def test_notification_route_cannot_be_retargeted_after_queue(self):
        mid=self.ready()
        with patch.dict(os.environ,{"MEETKIT_NOTIFY_EMAIL":"different@example.invalid"}):
            self.assertFalse(notify_ready(mid,lambda *_:self.fail("retargeted send")))
        self.assertEqual(self.read_notification(mid)["state"],"pending")

    def test_completion_crash_keeps_original_route_and_scope(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        self.assertEqual(self.upload(mid,item).status_code,200)
        original=api.atomic_json
        def crash_on_queue(path,data):
            if path==api.meeting(mid)/"state.json" and data.get("state")=="queued":
                raise RuntimeError("injected crash after grant commit")
            return original(path,data)
        with patch("backend.api.atomic_json",crash_on_queue):
            with self.assertRaises(RuntimeError): self.complete(mid)
        original_key=sha(self.reader.encode())
        state=api.state(mid)
        self.assertEqual(state["route_intent"]["agent_sha256"],original_key)
        self.assertEqual(state["route_intent"]["phase"],"granting")
        self.assertIn(str(mid),api.load_grants()[original_key])
        changed="other-agent";changed_key=sha(changed.encode())
        with patch.dict(os.environ,{"MEETKIT_DEFAULT_AGENT_SHA256":changed_key,"MEETKIT_NOTIFY_EMAIL":"other@example.invalid"}):
            self.assertEqual(self.complete(mid).status_code,200)
            self.assertEqual(api.state(mid)["route_binding"],state["route_intent"]["binding"])
            self.assertEqual(self.client.get(self.url(mid),headers={"Authorization":"Bearer "+changed}).status_code,403)
            self.assertEqual(self.client.get(self.url(mid),headers=self.R).status_code,200)
            self.assertNotIn(changed_key,api.load_grants())
            self.assertTrue(process_one(mid,speech,ocr,summary))
            self.assertFalse(notify_ready(mid,lambda *_:self.fail("retargeted")))
        self.assertEqual(self.read_notification(mid)["state"],"pending")

    def test_reserved_route_recovers_original_without_retarget(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        self.assertEqual(self.upload(mid,item).status_code,200)
        original=api.atomic_json
        def fail_before_granting(path,data):
            if path==api.meeting(mid)/"state.json" and data.get("route_intent",{}).get("phase")=="granting":
                raise RuntimeError("crash before admission")
            return original(path,data)
        with patch("backend.api.atomic_json",fail_before_granting):
            with self.assertRaises(RuntimeError): self.complete(mid)
        self.assertEqual(api.state(mid)["route_intent"]["phase"],"reserved")
        self.assertEqual(api.load_grants(),{})
        with patch.dict(os.environ,{"MEETKIT_DEFAULT_AGENT_SHA256":sha(b"new")}):
            self.assertEqual(self.complete(mid).status_code,200)
        self.assertEqual(api.load_grants(),{sha(self.reader.encode()):[str(mid)]})

    def test_ambiguous_or_legacy_grant_fails_closed(self):
        item=(uuid4(),"photo","image/png",png_bytes());mid,_=self.create([item])
        self.assertEqual(self.upload(mid,item).status_code,200)
        with exclusive(api.root(),"grants"):
            api.atomic_json(api.grant_path(),{sha(b"legacy"):[str(mid)]})
        self.assertEqual(self.complete(mid).status_code,409)
        self.assertNotIn("route_intent",api.state(mid))
        self.assertEqual(api.load_grants(),{sha(b"legacy"):[str(mid)]})
        mid,_=self.create([item]);self.assertEqual(self.upload(mid,item).status_code,200)
        with patch("backend.api.grant_intended_agent",side_effect=RuntimeError("crash during grant")):
            with self.assertRaises(RuntimeError): self.complete(mid)
        self.assertEqual(api.state(mid)["route_intent"]["phase"],"granting")
        self.assertEqual(self.complete(mid).status_code,409)
        self.assertNotIn(sha(self.reader.encode()),api.load_grants())

    def test_legacy_queued_media_revalidated_before_models(self):
        good=(uuid4(),"audio","audio/wav",wav_bytes())
        bad=(uuid4(),"photo","image/png",b"spoofed bytes, correct SHA")
        mid,doc=self.create([good,bad])
        for item in (good,bad):
            path=api.objpath(mid,item[0]);path.parent.mkdir(exist_ok=True);path.write_bytes(item[3])
        api.atomic_json(api.meeting(mid)/"state.json",{"state":"queued"})
        never=lambda *_:self.fail("unverified media reached model")
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            process_one(mid,never,never,never)
        self.assertEqual(api.state(mid)["state"],"processing_failed")
        self.assertFalse((api.meeting(mid)/"report.json").exists())
        self.assertFalse((api.meeting(mid)/"notification.json").exists())
        # Valid legacy queued objects get exactly one true-media receipt.
        mid,_=self.create([good])
        path=api.objpath(mid,good[0]);path.parent.mkdir();path.write_bytes(good[3])
        api.atomic_json(api.meeting(mid)/"state.json",{"state":"processing","claim":"old","attempts":1})
        self.assertTrue(process_one(mid,speech,ocr,summary))
        self.assertTrue(api.receipt_path(mid,good[0]).exists())
        self.assertEqual(api.state(mid)["state"],"ready")

    def test_corrupted_queued_receipt_blocks_models(self):
        mid,item=self.single()
        api.objpath(mid,item[0]).write_bytes(b"x"*len(item[3]))
        never=lambda *_:self.fail("corrupt media reached model")
        from fastapi import HTTPException
        with self.assertRaises(HTTPException): process_one(mid,never,never,never)
        self.assertEqual(api.state(mid)["state"],"processing_failed")
        self.assertFalse((api.meeting(mid)/"report.json").exists())

    def test_grant_revocation_after_smtp_login_blocks_submission(self):
        settings={"MEETKIT_NOTIFY_EMAIL":"recipient@example.invalid","MEETKIT_NOTIFY_FROM":"sender@example.invalid",
                  "MEETKIT_SMTP_HOST":"mail.example.invalid","MEETKIT_SMTP_USER":"fixture","MEETKIT_SMTP_PASSWORD":"fixture"}
        called=[]
        class FakeSMTP:
            def __init__(self,*args,**kwargs): called.append("connect")
            def login(self,*args):
                called.append("login")
                with exclusive(api.root(),"grants"): api.atomic_json(api.grant_path(),{})
            def send_message(self,msg): called.append("UNAUTHORIZED_SEND")
            def close(self): called.append("close")
        with patch.dict(os.environ,settings):
            mid=self.ready()
            with patch("backend.worker.smtplib.SMTP_SSL",FakeSMTP):
                self.assertFalse(notify_ready(mid))
        self.assertEqual(called,["connect","login","close"])
        self.assertEqual(self.read_notification(mid)["state"],"blocked")

    def test_submit_admission_rejects_route_change_and_retry_after_submit(self):
        mid=self.ready()
        def retarget(_,admit):
            with patch.dict(os.environ,{"MEETKIT_NOTIFY_EMAIL":"different@example.invalid"}): admit()
            self.fail("admit should block")
        self.assertFalse(notify_ready(mid,retarget))
        self.assertEqual(self.read_notification(mid)["state"],"blocked")
        mid=self.ready()
        def ambiguous(_,admit): admit(); raise RetryableBeforeSend()
        self.assertFalse(notify_ready(mid,ambiguous))
        self.assertEqual(self.read_notification(mid)["state"],"uncertain")
        self.assertFalse(notify_ready(mid,lambda *_:self.fail("duplicate")))

    def test_revocation_after_admission_is_in_flight_not_recalled(self):
        mid=self.ready();delivered=[]
        def admitted_then_revoked(payload,admit):
            admit()
            with exclusive(api.root(),"grants"): api.atomic_json(api.grant_path(),{})
            delivered.append(payload)
        self.assertTrue(notify_ready(mid,admitted_then_revoked))
        self.assertEqual(len(delivered),1)
        self.assertEqual(self.read_notification(mid)["state"],"sent")
        self.assertEqual(self.client.get(self.url(mid),headers=self.R).status_code,403)
        self.assertFalse(notify_ready(mid,lambda *_:self.fail("duplicate")))

    def test_preparing_crash_can_retry_but_admitted_crash_cannot(self):
        mid=self.ready()
        class Crash(BaseException): pass
        def early(_,admit): raise Crash()
        with self.assertRaises(Crash): notify_ready(mid,early)
        self.assertEqual(self.read_notification(mid)["state"],"preparing")
        delivered=[]
        def accept(payload,admit): admit(); delivered.append(payload)
        self.assertTrue(notify_ready(mid,accept))
        self.assertEqual(len(delivered),1)
        self.assertFalse(notify_ready(mid,accept))
        self.assertEqual(len(delivered),1)

    def test_unauthorized_reads_do_not_create_meeting_locks_and_range(self):
        mid=uuid4()
        self.assertEqual(self.client.get(self.url(mid),headers=self.R).status_code,403)
        self.assertFalse((api.root()/".locks"/(str(mid)+".meta.lock")).exists())
        mid,item=self.single()
        url=self.url(mid)+"/items/"+str(item[0])
        res=self.client.get(url,headers={**self.R,"Range":"bytes=0-9"})
        self.assertEqual(res.status_code,206)
        self.assertEqual(res.content,item[3][:10])

if __name__=="__main__": unittest.main()
