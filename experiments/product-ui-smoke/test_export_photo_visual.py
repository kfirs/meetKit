import io,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"android/tests"))
from PIL import Image,ImageOps
from local_media_fixture import synthetic_photo
from product_photo_visual_evidence import PhotoVisualEvidence
from export_photo_visual import export
from test_photo_only import fixture

class ExportTest(unittest.TestCase):
    def test_exact_two_images_and_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);source=p/"photo-visual-png";log=p/"smoke.log";dest=p/"meetmekit-synthetic-photos"
            ev=PhotoVisualEvidence(source,720,1280);rows=[]
            for orientation in (6,8):
                file=p/"fixture.jpg";synthetic_photo(file,orientation)
                with Image.open(file) as im:photo=ImageOps.exif_transpose(im)
                screen=Image.new("RGB",(720,1280));screen.paste(photo,(240,400));buf=io.BytesIO();screen.save(buf,"PNG")
                rows.append(ev.take(orientation,boundary=lambda:None,own_window=lambda:True,checkpoint=lambda:(120,400,600,720),screenshot=buf.getvalue))
            ev.finish()
            raw=fixture()
            log.write_text(raw)
            with self.assertRaises(AssertionError):export(source,log,dest)
            self.assertFalse(dest.exists())
            for row in rows:raw=raw.replace("PRODUCT_UI_PHOTO_VISUAL:"+str(row["orientation"])+":"+"c"*64,"PRODUCT_UI_PHOTO_VISUAL:"+str(row["orientation"])+":"+row["sha256"])
            log.write_text(raw)
            export(source,log,dest)
            self.assertEqual(set(x.name for x in dest.iterdir()),{"photo6.png","photo8.png"})
            for name in ("photo6.png","photo8.png"):self.assertEqual((source/name).read_bytes(),(dest/name).read_bytes())
            with self.assertRaises(AssertionError):export(source,log,dest)
if __name__=="__main__":unittest.main()
