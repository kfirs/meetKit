import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
APP=ROOT/'app/src/main/java/com/inpersonmeetkit/app'
def read(n): return (APP/(n+'.java')).read_text()

class ProductHebrewExecutionSource(unittest.TestCase):
    def test_not_registered_and_no_qualification_broadening(self):
        source=read('ProductHebrewExecution')
        main=read('MainActivity')
        self.assertNotIn('ProductHebrewExecution',main)
        self.assertNotIn('ProductHebrewExecution',read('CaptureService'))
        self.assertNotIn('journeytest',source.replace('journeytest authority','').replace('journeytest sidecars',''))
        self.assertNotIn('UploadJob',source)
        self.assertNotIn('AgentTranscriptHandoff',source)
        self.assertIn('ProductLocalCaptureProof.readVerified',source)
        self.assertIn('ProductHebrewSetup.receipt',source)
        self.assertIn('a.beginLocal(packet.witness(),r.action,r.reopen())',source)
    def test_strict_current_publication_and_worker_reuse(self):
        source=read('ProductHebrewExecution')
        self.assertIn('owner.compareAndSet(null,ticket)',source)
        self.assertIn('owner.compareAndSet(ticket,healthy?null:POISONED)',source)
        self.assertNotIn('!POISONED.get()',source)
        self.assertIn('LegacyTranscriptWorkerSpike.run',source)
        self.assertIn('LegacyTranscriptWorkerSpike.reopen',source)
        self.assertIn('capture.fast()',source)
        self.assertIn('Thread.currentThread()==caller&&open.get()&&entered.compareAndSet(false,true)',source)
        self.assertIn('outcome==issued.get()',source)
        self.assertIn('need(r.claim()&&p.claimVerifiedFence());c.claim()',source)
        self.assertIn('h.syncResultDirectory(record)',source)
        self.assertIn('packet.witnessSha,create',source)
        self.assertIn('exact.verifiedClosedAudioSet&&!exact.cameraSourceRetained',source)
    def test_existing_decoder_native_and_capture_gate(self):
        native=read('AndroidProductHebrewRuntime')
        self.assertIn('AndroidPinnedHebrewAsr.openInstalled(files,stop,current::check)',native)
        self.assertIn('healthy=false',native)
        descriptor=read('LegacyAudioSealPlatform')
        self.assertIn('exact.identity.equals(check(f,in,exact.bytes))',descriptor)
        gate=read('AndroidProductHebrewCaptureLease')
        self.assertIn('LocalAudioProcessingGate.begin(app,true)',gate)
        self.assertIn('LocalAudioProcessingGate.claimPublication(app,lease)',gate)

if __name__=='__main__': unittest.main()
