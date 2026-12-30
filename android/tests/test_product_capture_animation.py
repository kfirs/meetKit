"""Synthetic host tests only; no device or data acquisition."""
import hashlib,struct,tempfile,unittest,zlib
from pathlib import Path
from product_capture_animation import *
from product_visual_evidence import PNG

def chunk(k,p):
    return struct.pack(">I",len(p))+k+p+struct.pack(">I",zlib.crc32(k+p)&0xffffffff)
def frame(radius=132,center=0):
    x,y=360,352
    buf=bytearray(FRAME_BYTES)
    for yy in range(176,528):
        for xx in range(184,536):
            ds=(xx-x)**2+(yy-y)**2
            i=(yy*WIDTH+xx)*3
            if (radius-3)**2<ds<(radius+3)**2:buf[i:i+3]=b"\xff\xaf\x70"
            elif ds<36**2:buf[i:i+3]=bytes((center,center,center))
    return bytes(buf)
def png(raw,metadata=False):
    stride=WIDTH*3
    h=struct.pack(">IIBBBBB",WIDTH,HEIGHT,8,2,0,0,0)
    return PNG+chunk(b"IHDR",h)+(chunk(b"tEXt",b"test\x00metadata") if metadata else b"")+chunk(b"IDAT",zlib.compress(b"".join(b"\0"+raw[i:i+stride] for i in range(0,len(raw),stride))))+chunk(b"IEND",b"")
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a=frame();cls.b=frame(140);cls.c=frame(132,200);cls.p=png(cls.a,True);cls.q=png(cls.b);cls.r=png(cls.c)
        cls.bounds=(184,176,536,528)
    def test_ring_changes(self):
        changed,total=ring_delta(self.a,self.b,self.bounds);self.assertGreater(changed*1000,total*3)
    def test_exact_v5_ring_geometry(self):
        a,b=frame(120),frame(128);bounds=(200,192,520,512)
        changed,total=ring_delta(a,b,bounds,320);self.assertGreater(changed*1000,total*3)
        with self.assertRaises(VisualHold):ring_delta(a,b,bounds)
    def test_exact_v53_adaptive_ring_geometry(self):
        a,b=frame(140),frame(152);bounds=(168,160,552,544)
        changed,total=ring_delta(a,b,bounds,384);self.assertGreater(changed*1000,total*3)
        with self.assertRaises(VisualHold):ring_delta(a,b,bounds,320)
    def test_center_only(self):
        self.assertEqual(ring_delta(self.a,self.c,self.bounds)[0],0)
    def test_bounds(self):
        with self.assertRaises(VisualHold):ring_delta(self.a,self.b,(184,176,535,528))
    def test_sanitize(self):
        self.assertNotIn(b"metadata",sanitized_png(self.p,WIDTH,HEIGHT))
    def test_decode(self):
        self.assertEqual(rgb(sanitized_png(self.p,WIDTH,HEIGHT)),self.a)
    def test_receipt_only_exact_six(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/"animation-png";e=Evidence(folder)
            for phase,pair in (("recording",(self.p,self.q)),("paused",(self.p,self.r)),("finished",(self.q,self.r))):
                it=iter(pair);e.take(phase,boundary=lambda:True,checkpoint=lambda:self.bounds if phase!="finished" else "FINISHED",own_window=lambda:True,screenshot=lambda:next(it),sleep=lambda _:None)
            self.assertEqual(tuple(n for n,_ in e.finish()),NAMES)
            (folder/"extra.png").touch()
            with self.assertRaises(VisualHold):validate(folder)
    def test_fake_motion_refuses(self):
        with tempfile.TemporaryDirectory() as d:
            e=Evidence(Path(d)/"animation-png")
            with self.assertRaises(VisualHold):e.take("recording",boundary=lambda:True,checkpoint=lambda:self.bounds,own_window=lambda:True,screenshot=lambda:self.p,sleep=lambda _:None)
            self.assertEqual(list(e.path.iterdir()),[])
    def test_changed_checkpoint_refuses(self):
        with tempfile.TemporaryDirectory() as d:
            e=Evidence(Path(d)/"animation-png");it=iter((self.bounds,(184,178,536,530)))
            with self.assertRaises(VisualHold):e.take("recording",boundary=lambda:True,checkpoint=lambda:next(it),own_window=lambda:True,screenshot=lambda:self.p,sleep=lambda _:None)
            self.assertEqual(list(e.path.iterdir()),[])
    def test_transient_overlay_rejected_before_and_after_each_frame(self):
        for n in range(4):
            with self.subTest(failed_check=n),tempfile.TemporaryDirectory() as d:
                e=Evidence(Path(d)/"animation-png");checks=iter(i!=n for i in range(4))
                with self.assertRaises(VisualHold):
                    e.take("recording",boundary=lambda:True,checkpoint=lambda:self.bounds,own_window=lambda:next(checks),screenshot=lambda:self.p,sleep=lambda _:None)
                self.assertEqual(list(e.path.iterdir()),[])
if __name__=="__main__":unittest.main(verbosity=2)
