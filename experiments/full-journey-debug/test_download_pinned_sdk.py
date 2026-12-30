import hashlib,pathlib,tempfile,unittest
from download_pinned_sdk import *

class SDKTest(unittest.TestCase):
    def scenario(self,events,expected,waits=(),count=None):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);(p/'tools').mkdir();matches=[];slept=[];calls=[]
            a=Artifact('FIRST','https://example.invalid/a','tools/first',hashlib.sha1(b'valid').hexdigest());b=Artifact('SECOND','https://example.invalid/b','second',a.digest)
            def get(artifact,body,headers):
                calls.append(artifact.name);status,h,content=events.pop(0);body.write_bytes(content);headers.write_bytes(h);return status
            got=acquire_all(p,(a,b),get=get,sleep=slept.append,now=lambda:1000,mark=matches.append)
            self.assertEqual(matches,expected);self.assertEqual(slept,list(waits));self.assertEqual(got,expected[-1]=='JOURNEYTEST_SDK_PIN:SECOND:PASS')
            if count is not None:self.assertEqual(calls,count)
            self.assertEqual((p/'tools/first').exists(),'JOURNEYTEST_SDK_PIN:FIRST:PASS' in matches)
    def test_pin_exact(self):
        self.assertEqual([x.name for x in PINNED],['PLATFORM','BUILDTOOLS','ECJ','EMULATOR','PLATFORM_TOOLS','SYSTEM_IMAGE']);self.assertTrue(all(x.url.startswith('https://dl.google.com/') or x.url.startswith('https://repo.maven.apache.org/') for x in PINNED));self.assertTrue(all(re.fullmatch('[0-9a-f]{40}',x.digest) for x in PINNED))
    def test_serial_success(self):self.scenario([(200,b'',b'valid'),(200,b'',b'valid')],['JOURNEYTEST_SDK_PIN:FIRST:PASS','JOURNEYTEST_SDK_PIN:SECOND:PASS'],count=['FIRST','SECOND'])
    def test_one_retry(self):self.scenario([(429,b'HTTP/2 429\r\nRetry-After: 2\r\n\r\n',b'limit'),(200,b'',b'valid'),(200,b'',b'valid')],['JOURNEYTEST_SDK_PIN:FIRST:RATE_LIMIT_WAIT','JOURNEYTEST_SDK_PIN:FIRST:PASS','JOURNEYTEST_SDK_PIN:SECOND:PASS'],[2],['FIRST','FIRST','SECOND'])
    def test_429_persists_stops(self):self.scenario([(429,b'HTTP/2 429\r\n\r\n',b''),(429,b'',b'')],['JOURNEYTEST_SDK_PIN:FIRST:RATE_LIMIT_WAIT','JOURNEYTEST_SDK_PIN:FIRST:HOLD_RATE_LIMIT_PERSISTS'],[8],['FIRST','FIRST'])
    def test_invalid_checksum_stops(self):self.scenario([(200,b'',b'wrong')],['JOURNEYTEST_SDK_PIN:FIRST:HOLD_CHECKSUM'],count=['FIRST'])
    def test_http_error(self):self.scenario([(403,b'',b'')],['JOURNEYTEST_SDK_PIN:FIRST:HOLD_HTTP_STATUS'],count=['FIRST'])
    def test_over_bound_stops(self):self.scenario([(429,b'HTTP/2 429\r\nRetry-After: 900\r\n\r\n',b'')],['JOURNEYTEST_SDK_PIN:FIRST:HOLD_RETRY_AFTER_LIMIT'],count=['FIRST'])
    def test_redirect_final_headers(self):self.assertEqual(final_retry_after(b'HTTP/1.1 301 Moved\r\nRetry-After: 999\r\n\r\nHTTP/2 429\r\nRetry-After: 3\r\n\r\n'),'3')
    def test_date_header(self):self.assertEqual(retry_seconds('Thu, 01 Jan 1970 00:16:45 GMT',1000),5)
    def test_ambiguous_header(self):
        with self.assertRaises(Hold):final_retry_after(b'HTTP/2 429\r\nRetry-After: 1\r\nRetry-After: 2\r\n\r\n')
    def test_transport_failure(self):
        with tempfile.TemporaryDirectory() as d:
            def get(*_):raise Hold('TRANSPORT')
            marks=[];a=Artifact('FIRST','https://example.invalid','first','0'*40);self.assertFalse(acquire_all(d,(a,),get=get,mark=marks.append));self.assertEqual(marks,['JOURNEYTEST_SDK_PIN:FIRST:HOLD_TRANSPORT'])
if __name__=='__main__':unittest.main()
