"""No-network unit tests, also run with python -O."""
import hashlib,io,pathlib,tempfile,unittest
from unittest import mock
import acquire
import importlib.util
spec=importlib.util.spec_from_file_location("verify_assets",pathlib.Path(__file__).with_name("verify-assets.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
def sha(b):return hashlib.sha256(b).hexdigest()

class AssetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.temp.name)/"assets";self.root.mkdir()
        self.stage=pathlib.Path(self.temp.name)/"stage";self.stage.mkdir()
        (self.root/"fixtures").mkdir();(self.root/"fixtures/sample.wav").write_bytes(b"fixture")
        (self.root/"manifest.json").write_bytes(b"manifest")
        self.expected={"fixtures/sample.wav":(sha(b"fixture"),7),"manifest.json":(sha(b"manifest"),None)}
    def tearDown(self):self.temp.cleanup()
    def test_whitelist_staged_exact(self):
        v.stage_exact(self.root,self.stage,self.expected)
        self.assertEqual((self.stage/"fixtures/sample.wav").read_bytes(),b"fixture")
        v.verify_tree(self.stage,self.expected)
    def test_extra_recording_refused_before_copy(self):
        (self.root/"fixtures/private-recording.wav").write_bytes(b"not synthetic")
        with self.assertRaises(ValueError):v.stage_exact(self.root,self.stage,self.expected)
        self.assertFalse(any(self.stage.iterdir()))
    def test_partial_refused(self):
        (self.root/"fixtures/sample.wav.partial").write_bytes(b"partial")
        with self.assertRaises(ValueError):v.verify_tree(self.root,self.expected)
    def test_symlink_refused_even_exact_bytes(self):
        p=self.root/"fixtures/sample.wav";p.unlink();target=self.root.parent/"outside.wav";target.write_bytes(b"fixture");p.symlink_to(target)
        with self.assertRaises(ValueError):v.verify_tree(self.root,self.expected)
    def test_static_hash_mismatch(self):
        (self.root/"manifest.json").write_bytes(b"different")
        with self.assertRaises(ValueError):v.verify_tree(self.root,self.expected)
    def test_nonempty_stage_refused(self):
        (self.stage/"unapproved").touch()
        with self.assertRaises(ValueError):v.stage_exact(self.root,self.stage,self.expected)

class AcquireTests(unittest.TestCase):
    def test_mismatch_explicit_exception_no_rename(self):
        with tempfile.TemporaryDirectory() as d:
            dest=pathlib.Path(d)/"artifact";dest.write_bytes(b"prior unverified")
            with mock.patch.object(acquire.urllib.request,"urlopen",return_value=io.BytesIO(b"incorrect")):
                with self.assertRaises(ValueError):acquire.get((dest,"https://invalid.test","sha256",sha(b"correct")))
            self.assertEqual(dest.read_bytes(),b"prior unverified")
            self.assertEqual(list(pathlib.Path(d).iterdir()),[dest])
    def test_unpinned_refused_before_network(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(acquire.urllib.request,"urlopen") as net:
                with self.assertRaises(ValueError):acquire.get((pathlib.Path(d)/"artifact","https://invalid.test","sha256",None))
                net.assert_not_called()
    def test_pinned_correct_bytes_promoted(self):
        with tempfile.TemporaryDirectory() as d:
            dest=pathlib.Path(d)/"artifact"
            with mock.patch.object(acquire.urllib.request,"urlopen",return_value=io.BytesIO(b"correct")):acquire.get((dest,"https://invalid.test","sha256",sha(b"correct")))
            self.assertEqual(dest.read_bytes(),b"correct")
if __name__=="__main__":unittest.main()
