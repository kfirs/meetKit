"""Synthetic artificial ELF/ZIP tests; no real binary, data, model or recording."""
import hashlib, importlib.util, io, struct, unittest, warnings, zipfile
from pathlib import Path
spec=importlib.util.spec_from_file_location("pack",Path(__file__).resolve().parents[1]/"tools/offline_hebrew_pack.py")
P=importlib.util.module_from_spec(spec);spec.loader.exec_module(P)
def pin(b):return len(b),hashlib.sha256(b).hexdigest()
def elf(align=16384,machine=183):
    b=bytearray(120);b[:6]=b"\x7fELF\x02\x01"
    struct.pack_into("<HHI",b,16,3,machine,1)
    struct.pack_into("<Q",b,32,64)
    struct.pack_into("<HHH",b,52,64,56,1)
    struct.pack_into("<IIQQQQQQ",b,64,1,5,0,0,0,len(b),len(b),align)
    return bytes(b)
A={"assets/models/fixture":pin(b"model")}
N={"libfixture.so":pin(elf())}
def apk(bundle=False,compressed=False,unaligned=False,wrong=False,extra=None):
    pre="base/" if bundle else "";out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr(pre+"assets/models/fixture",b"bad" if wrong else b"model")
        z.writestr(pre+"assets/NOTICES.txt",P.NOTICE.read_bytes())
        n=pre+"lib/arm64-v8a/libfixture.so";i=zipfile.ZipInfo(n)
        i.compress_type=zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED
        if not bundle and not unaligned:
            pad=-(out.tell()+30+len(n.encode())+4)%P.ALIGN
            i.extra=struct.pack("<HH",0xcafe,pad)+bytes(pad)
        z.writestr(i,elf())
        if extra:z.writestr(extra,b"extra")
    out.seek(0);return out
class Checks(unittest.TestCase):
    def test_elf(self):
        self.assertEqual(P.elf_arm64(elf()),1)
        for b in (elf(4096),elf(machine=62),b"bad",elf()[:-1],elf(24576)):
            with self.assertRaises(ValueError):P.elf_arm64(b)
    def test_apk(self):
        r=P.verify_package(apk(),False,A,N)
        self.assertEqual(next(iter(r["native"].values()))["zip_offset"]%P.ALIGN,0)
        for opts in ({"compressed":True},{"unaligned":True},{"wrong":True},{"extra":"assets/audio/file.wav"},{"extra":"lib/x86_64/extra.so"}):
            with self.assertRaises(ValueError):P.verify_package(apk(**opts),False,A,N)
    def test_bundle(self):
        self.assertEqual(P.verify_package(apk(bundle=True),True,A,N)["alignment"],"REQUIRES_BUNDLETOOL_AND_GENERATED_APK")
        with self.assertRaises(ValueError):P.verify_package(apk(bundle=True,extra="other/assets/audio.wav"),True,A,N)
    def test_aar(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            z.writestr("classes.jar",b"fake classes");z.writestr("jni/arm64-v8a/libfixture.so",elf())
        raw=out.getvalue()
        self.assertEqual(P.verify_aar(io.BytesIO(raw),pin(raw),pin(b"fake classes")[1],N)["libfixture.so"],1)
        with self.assertRaises(ValueError):P.verify_aar(io.BytesIO(raw+b"x"),pin(raw),pin(b"fake classes")[1],N)
    def test_duplicate_and_unsafe(self):
        for names in (["a","a"],["../a"],["/a"]):
            out=io.BytesIO()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",UserWarning)
                with zipfile.ZipFile(out,"w") as z:
                    for n in names:z.writestr(n,b"")
            with zipfile.ZipFile(out) as z,self.assertRaises(ValueError):P.members(z)
        # Write a neutral name then mutate both ZIP headers. On Windows
        # ZipInfo writer normalizes backslashes before serializing names.
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:z.writestr("a/b",b"")
        raw=out.getvalue().replace(b"a/b",b"a\\b")
        with zipfile.ZipFile(io.BytesIO(raw)) as z,self.assertRaises(ValueError):P.members(z)
    def test_exact_notice_pin(self):
        from unittest.mock import patch
        original=P.NOTICE.read_bytes()
        class ChangedNotice:
            def read_bytes(self):return original.replace(b"\n",b"\r\n")
        candidate=apk()
        with patch.object(P,"NOTICE",ChangedNotice()),self.assertRaises(ValueError):
            P.verify_package(candidate,False,A,N)
    def test_archive_nul_alias_and_file_as_parent(self):
        # Mutate both local and central raw names; ZipInfo.filename truncates NUL.
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            z.writestr("base/assets/models/fixtureXX",b"model")
            z.writestr("base/assets/NOTICES.txt",P.NOTICE.read_bytes())
            z.writestr("base/lib/arm64-v8a/libfixture.so",elf())
        raw=out.getvalue().replace(b"base/assets/models/fixtureXX",b"base/assets/models/fixture\x00X")
        with self.assertRaises(ValueError):P.verify_package(io.BytesIO(raw),True,A,N)
        for entry in ("base/assets/models/fixture/","base/assets/models/fixture/child",
                      "base/assets/models/fixture//","base/assets/models"):
            with self.assertRaises(ValueError):P.verify_package(apk(bundle=True,extra=entry),True,A,N)
        # Existing explicit directory entry is valid, false mode not.
        valid=apk(bundle=True,extra="base/assets/models/")
        # helper writes nonempty directory data, must be rejected
        with self.assertRaises(ValueError):P.verify_package(valid,True,A,N)
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            zi=zipfile.ZipInfo("fifo");zi.create_system=3;zi.external_attr=0o010644<<16;z.writestr(zi,b"x")
        with zipfile.ZipFile(out) as z,self.assertRaises(ValueError):P.members(z)
    def test_preparse_directory_limits(self):
        raw=bytearray(apk().getvalue());end=raw.rfind(b"PK\x05\x06")
        for offset,fmt,v in ((8,"<H",9000),(10,"<H",9000),(12,"<I",9*1024*1024),(16,"<I",0),(4,"<H",1)):
            broken=raw[:];struct.pack_into(fmt,broken,end+offset,v)
            with self.assertRaises(ValueError):P.verify_package(io.BytesIO(broken),False,A,N)
        with self.assertRaises(ValueError):P.verify_package(io.BytesIO(raw+b"x"),False,A,N)
    def test_bounded_name_and_depth(self):
        for n in ("x"*1025,"/".join(["x"]*33)):
            with self.assertRaises(ValueError):P.verify_package(apk(bundle=True,extra=n),True,A,N)
    def test_real_pins(self):
        self.assertEqual(sum(v[0] for k,v in P.ASSETS.items() if k.startswith("assets/models/")),72316960)
        self.assertEqual(len(P.ASSETS),11)
if __name__=="__main__":unittest.main()
