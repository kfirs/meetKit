from pathlib import Path
import re
import unittest
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/"app/src/main/java/com/inpersonmeetkit/app"
def read(n):return (P/(n+".java")).read_text()
class Scope(unittest.TestCase):
    def test_default_null_and_lifecycle(self):
        s=read("MainActivity")
        self.assertIn("new ProductHebrewSetupPanel(this,ProductHebrewTrustRegistry.setup(this))",s)
        self.assertIn("hebrewSetupPanel.detach()",s)
        self.assertIn("productLocalProofProvider(){return ProductHebrewTrustRegistry.capture();}",read("CaptureService"))
        p=read("ProductHebrewSetupPanel")
        self.assertIn("factory==null",p);self.assertIn("new SynchronousQueue<>()",p)
        self.assertIn('setPositiveButton("Verify and save"',p)
        self.assertIn("operation.cancel()",p)
        self.assertIn("!attached||owner.isDestroyed()",p)
        self.assertNotIn("startService(",p)
    def test_exact_pin_parity_and_no_download(self):
        s=read("ProductHebrewDistribution")
        py=(ROOT/"tools/offline_hebrew_pack.py").read_text()
        rows=re.findall(r'new Pin\("([^"]+)",(\d+),"([0-9a-f]{64})"\)',s)
        self.assertEqual(len(rows),10)
        for path,size,sha in rows:
            if path=="assets/NOTICES.txt":
                import hashlib
                raw=(ROOT/"tools/offline-hebrew-NOTICES.txt").read_bytes()
                self.assertEqual((int(size),sha),(len(raw),hashlib.sha256(raw).hexdigest()))
            else:
                name=path.rsplit("/",1)[-1] if path.startswith("lib/") else path
                self.assertIn(f'"{name}": pin({size}, "{sha}")',py)
        self.assertIn("verifyPinnedAssets",s)
        self.assertNotIn("java.net",s)
    def test_receipt_and_exclusion(self):
        h=read("AndroidProductHebrewSetupHost")
        self.assertIn("LocalAudioProcessingGate.begin(context,true)",h)
        self.assertIn("LocalAudioProcessingGate.claimPublication(context,setupLease)",h)
        self.assertIn("LocalAudioProcessingGate.release(setupLease,true)",h)
        self.assertIn("firstProvisioningApproved",h)
        self.assertIn("AndroidSelectedTranscriptDirectorySync.sync",h)
        self.assertIn("lease=pack.leaseExisting(",h)
        pack=read("LocalHebrewModelPack")
        self.assertIn("FileChannel.open(path,StandardOpenOption.READ,StandardOpenOption.WRITE,LinkOption.NOFOLLOW_LINKS)",pack)
        self.assertIn("originalWitness(String meeting){return null;}",h)
        s=read("ProductHebrewSetup")
        self.assertIn("existing.pack.packInstallId",s)
        self.assertLess(s.index("verified.claimCommit()"),s.index("a.completeSetup(ticket)"))
        self.assertIn("h.clearStaged()",s)
        self.assertIn("existing.same(a.snapshot())",s)