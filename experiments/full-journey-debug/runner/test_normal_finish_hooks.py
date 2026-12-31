import subprocess
import unittest
from normal_finish_hooks import no_grpc, Hold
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
if __name__=="__main__":unittest.main()
