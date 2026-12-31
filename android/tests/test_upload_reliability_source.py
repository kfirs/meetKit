from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "app/src/main/java/com/inpersonmeetkit/app"

class UploadReliabilitySourceTest(unittest.TestCase):
    def test_cap_before_generation_and_keystore_no_read_creation(self):
        job = (ROOT/"UploadJob.java").read_text()
        self.assertLess(job.index("s.getAllPendingJobs().size()"),job.index("if(jobId==-1){jobId=FoundationPolicy"))
        self.assertLess(job.index("s.getAllPendingJobs().size()"),job.index("fence(id).replace(attempt"))
        self.assertIn("existing==null&&!UploadIntegrity.maySchedule",job)
        sec = (ROOT/"Secrets.java").read_text()
        self.assertIn("static synchronized javax.crypto.SecretKey key(boolean create)",sec)
        self.assertLess(sec.index("if(!create)throw"),sec.index("g.generateKey()"))
        self.assertIn("ci.init(Cipher.DECRYPT_MODE,key(false)",sec)
        self.assertIn("ci.init(Cipher.ENCRYPT_MODE,key(true)",sec)
        self.assertNotIn("deleteEntry(",sec)
    def test_upload_stays_fenced_and_checks_exact_chunk_before_write(self):
        job = (ROOT/"UploadJob.java").read_text()
        self.assertLess(job.index("if(!eligible(m))"),job.index('request(run,base+"/v1/meetings"'))
        self.assertLess(job.index("UploadIntegrity.open"),job.index('request(run,base+"/v1/meetings/"+id+"/items/"'))
        self.assertLess(job.index('request(run,base+"/v1/meetings/"+id+"/items/"'),job.index("run.commit(()->MeetingStore.markItemAccepted"))
        self.assertIn('c.setRequestProperty("X-Content-SHA256",media.sha)',job)
        self.assertIn('c.setRequestProperty("Idempotency-Key",itemKey)',job)
        self.assertIn('media.copy(out,run::check)',job)
        helper=(ROOT/"UploadIntegrity.java").read_text()
        self.assertLess(helper.index("!MessageDigest.isEqual(chunkHashes.get(index),observed)"),helper.index("out.write(b,0,filled)"))
        self.assertIn("in.getChannel().position(0)",helper)

if __name__ == "__main__":
    unittest.main()
