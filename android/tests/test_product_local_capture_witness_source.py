from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
def read(n):return (P/(n+".java")).read_text()
class Scope(unittest.TestCase):
    def test_no_provider_or_external_route(self):
        c=read("CaptureService")
        self.assertIn("productLocalProofProvider(){return ProductHebrewTrustRegistry.capture();}",c)
        self.assertIn("!LegacyAudioSealPlatform.qualified(this)",c)
        self.assertNotIn("ProductLocalCaptureProof",read("MainActivity"))
        self.assertIn('debuggable&&"com.inpersonmeetkit.app.journeytest".equals(packageName)',read("LocalFlowQualification"))
        self.assertNotIn("java.net",read("ProductLocalCaptureProof"))
    def test_native_order(self):
        c=read("CaptureService")
        self.assertLess(c.index("ProductLocalCaptureProof.beginIfAvailable"),c.index("begin(gesture)"))
        self.assertLess(c.index('end("Microphone stopped; saving meeting")'),c.index("audioCompletion.prepare"))
        self.assertLess(c.index("MeetingStore.finish(this,id,audioSeal,sealGuard,productAudioProof)"),c.index("productAudioProof.publishAfterFinish"))
        self.assertIn("productAudioProof.invalidate()",c)
        p=read("ProductLocalCaptureProof")
        self.assertIn("BEGIN_BUDGET_MS=150, NATIVE_RESERVE_MS=2500",p)
        self.assertIn("new SynchronousQueue<>()",p)
        self.assertIn("fence.cancel();if(work!=null)work.cancel(true)",p)
        self.assertIn('!"start".equals(g.action)',p)
    def test_original_writer_and_transaction(self):
        w=read("LegacyAudioCompletionWriter");self.assertIn("p.issued==exactReceipt",w)
        self.assertIn("p.issued=null",w)
        s=read("MeetingStore")
        self.assertLess(s.index('put("state","finished").put("delivery",j.getBoolean'),s.index("product.captureFinished(audioSeal,j,completion)"))
        a=read("LocalHebrewPilotSqliteCore")
        self.assertIn("fence.current()&&fence.claim()",a)
        self.assertIn("need(w!=null&&w.writerProduced)",a)
        self.assertIn("checkOriginalEvent(h,w.original)",a)
        self.assertIn("VERSION=2",read("LocalHebrewPilotSqliteSchema"))
        self.assertIn("pilot_finish_no_update",read("LocalHebrewPilotSqliteSchema"))
