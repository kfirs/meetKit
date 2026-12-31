import subprocess
import unittest
from normal_finish_hooks import no_grpc, no_adb_mapping, Hold
class Tests(unittest.TestCase):
    def result(self,rc=0,stdout=b"",stderr=b""):
        return lambda *a,**k:subprocess.CompletedProcess(a,rc,stdout,stderr)
    def test_absent(self):no_grpc(self.result())
    def test_failed_query(self):
        with self.assertRaisesRegex(Hold,'GRPC_QUERY_FAILED'):no_grpc(self.result(2))
    def test_stderr(self):
        with self.assertRaisesRegex(Hold,'GRPC_QUERY_FAILED'):no_grpc(self.result(stderr=b'warning'))
    def test_present(self):
        with self.assertRaisesRegex(Hold,'GRPC_UNEXPECTED'):no_grpc(self.result(stdout=b'LISTEN'))
    def test_timeout(self):
        def run(*a,**k):raise subprocess.TimeoutExpired("ss",5)
        with self.assertRaisesRegex(Hold,'GRPC_QUERY_FAILED'):no_grpc(run)
class Mapping(unittest.TestCase):
    def result(self,rc=0,stdout=b"",stderr=b""):
        return lambda *a,**k:subprocess.CompletedProcess(a,rc,stdout,stderr)
    def test_successful_exact_empty_shapes(self):
        for mode in ("forward","reverse"):
            for raw in (b"",b"\n"):
                self.assertTrue(no_adb_mapping(mode,self.result(stdout=raw)))
    def test_all_other_bytes_rejected(self):
        for mode in ("forward","reverse"):
            for raw in (b" ",b"\r\n",b"\n\n",b"\x00",b"emulator-5554 tcp:1234 tcp:4321\n\n",b"\nforeign"):
                with self.subTest(mode=mode,raw=raw),self.assertRaisesRegex(Hold,mode.upper()+"_MAPPING_PRESENT"):
                    no_adb_mapping(mode,self.result(stdout=raw))
    def test_failure_and_stderr_rejected(self):
        for mode in ("forward","reverse"):
            for rc,stderr in ((1,b""),(0,b"warning"),(1,b"error")):
                with self.assertRaisesRegex(Hold,mode.upper()+"_QUERY_FAILED"):
                    no_adb_mapping(mode,self.result(rc, b"\n",stderr))
    def test_exact_read_only_argv_and_timeout(self):
        def run(args,**kw):
            self.assertEqual(args,["adb","-s","emulator-5554","forward","--list"])
            self.assertEqual(kw,dict(stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=5,check=False))
            raise subprocess.TimeoutExpired("adb",5)
        with self.assertRaisesRegex(Hold,"ADB_FORWARD_QUERY_FAILED"):
            no_adb_mapping("forward",run)
    def test_other_mode_rejected(self):
        with self.assertRaisesRegex(Hold,"ADB_MAPPING_MODE"):
            no_adb_mapping("other",lambda *a,**k: self.fail("must not run"))
if __name__=="__main__":unittest.main()
