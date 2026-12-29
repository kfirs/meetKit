import io,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageOps,PngImagePlugin
from local_media_fixture import synthetic_photo
from product_photo_visual_evidence import PhotoVisualEvidence,valid_photo_set
from product_visual_evidence import VisualHold

class PhotoVisual(unittest.TestCase):
    def test_two_exact_synthetic_full_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);folder=p/"photo-visual-png"
            evidence=PhotoVisualEvidence(folder,720,1280)
            def frame(o):
                jpg=p/"fixture.jpg";synthetic_photo(jpg,o)
                with Image.open(jpg) as source:
                    corrected=ImageOps.exif_transpose(source)
                    full=Image.new("RGB",(720,1280),(20,20,20));full.paste(corrected,(240,400))
                metadata=PngImagePlugin.PngInfo();metadata.add_text("comment","synthetic metadata must be removed")
                buf=io.BytesIO();full.save(buf,"PNG",pnginfo=metadata);return buf.getvalue()
            scope={"boundary":lambda:None,"own_window":lambda:True,"checkpoint":lambda:(120,400,600,720)}
            with self.assertRaises(VisualHold):evidence.take(8,**scope,screenshot=lambda:frame(8))
            with self.assertRaises(AssertionError):evidence.take(6,**scope,screenshot=lambda:frame(8))
            self.assertEqual(list(folder.iterdir()),[])
            seq=iter((True,False))
            with self.assertRaises(VisualHold):evidence.take(6,**dict(scope,own_window=lambda:next(seq)),screenshot=lambda:frame(6))
            self.assertEqual(list(folder.iterdir()),[])
            seq=iter(((120,400,600,720),(120,401,600,721)))
            with self.assertRaises(VisualHold):evidence.take(6,**dict(scope,checkpoint=lambda:next(seq)),screenshot=lambda:frame(6))
            self.assertEqual(list(folder.iterdir()),[])
            a=evidence.take(6,**scope,screenshot=lambda:frame(6))
            with self.assertRaises(VisualHold):evidence.finish()
            b=evidence.take(8,**scope,screenshot=lambda:frame(8))
            self.assertEqual(evidence.finish(),(a,b));self.assertEqual(valid_photo_set(folder,720,1280),(a,b))
            for file in folder.iterdir():
                with Image.open(file) as im:self.assertNotIn("comment",im.info)
            extra=folder/"other.png";extra.write_bytes(b"unexpected")
            with self.assertRaises(VisualHold):valid_photo_set(folder,720,1280)
if __name__=="__main__":unittest.main()
