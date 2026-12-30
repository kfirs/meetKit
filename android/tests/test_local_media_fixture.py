import hashlib,io,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageOps
from local_media_fixture import *

class FixtureTest(unittest.TestCase):
    def test_fixture_and_orientation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"fixture";manifest=generate(folder)
            self.assertEqual(manifest["meeting_id"],MEETING_ID);self.assertFalse(manifest["automatic_upload"])
            self.assertEqual(len(manifest["items"]),3)
            for item in manifest["items"]:
                raw=(folder/item["filename"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),item["sha256"]);self.assertEqual(len(raw),item["size_bytes"])
            with self.assertRaises(FileExistsError):generate(folder)
            for orientation,item in ((6,PHOTO6_ID),(8,PHOTO8_ID)):
                path=folder/(item+".jpg");before=path.read_bytes()
                with Image.open(path) as raw:
                    # Independent Pillow EXIF transpose is the oracle positive fixture.
                    corrected=ImageOps.exif_transpose(raw)
                    self.assertEqual(corrected.size,(240,320))
                    screen=Image.new("RGB",(720,1280),(20,20,20))
                    screen.paste(corrected,(240,400));buf=io.BytesIO();screen.save(buf,"PNG")
                    self.assertTrue(photo_orientation_oracle(buf.getvalue(),(120,400,600,720),orientation))
                    with self.assertRaises(AssertionError):photo_orientation_oracle(buf.getvalue(),(120,400,600,720),8 if orientation==6 else 6)
                    screen=Image.new("RGB",(720,1280));screen.paste(raw,(200,440));buf=io.BytesIO();screen.save(buf,"PNG")
                    with self.assertRaises(AssertionError):photo_orientation_oracle(buf.getvalue(),(120,400,600,720),orientation)
                self.assertEqual(path.read_bytes(),before)
    def test_real_generated_fixture_passes_actual_preflight(self):
        import contextlib
        from product_settings_smoke import verify_local_fixture
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"media-fixture";manifest=generate(folder)
            with contextlib.redirect_stdout(io.StringIO()):
                prepared=verify_local_fixture(folder,MEETING_ID,TITLE,AUDIO_ID,PHOTO6_ID,PHOTO8_ID)
            self.assertEqual(len(prepared),4)
            for role,name,data,digest in prepared:
                self.assertEqual(data,(folder/name).read_bytes())
                self.assertEqual(digest,hashlib.sha256(data).hexdigest())
    def test_audio_oracles(self):
        val=lambda n:f"Position 0:{n:02d} · Duration 0:24"
        self.assertTrue(progress_proof(val(1),val(4),3))
        self.assertTrue(paused_proof(val(4),val(4),3))
        self.assertTrue(seek_proof(val(4),val(13),12))
        for bad in ("Position Unknown · Duration Unknown","Position 0:30 · Duration 0:24","Position 0:02 · Duration 0:09"):
            with self.assertRaises(AssertionError):player_time(bad)
        with self.assertRaises(AssertionError):progress_proof(val(4),val(4),3)
        with self.assertRaises(AssertionError):paused_proof(val(4),val(5),3)
        with self.assertRaises(AssertionError):seek_proof(val(4),val(4),12)

if __name__=="__main__":unittest.main()
