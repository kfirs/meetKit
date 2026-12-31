from pathlib import Path
import unittest
P=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
def read(n):return (P/(n+".java")).read_text()
class Scope(unittest.TestCase):
    def test_default_no_trust_and_exact_signer(self):
        r=read("ProductHebrewTrustRegistry")
        self.assertIn("qualifiedBuildPins(){return null;}",r)
        self.assertIn("if(pins==null)return;",r);self.assertIn("FENCE.current(factoryView)",r)
        self.assertIn("if(qualifiedBuildPins()==null)return null;",r)
        i=read("AndroidProductHebrewIdentity")
        self.assertIn("GET_SIGNING_CERTIFICATES",i);self.assertIn("getApkContentsSigners()",i)
        self.assertNotIn("getSigningCertificateHistory",i);self.assertIn("!info.signingInfo.hasMultipleSigners()",i)
        self.assertIn("splitSourceDirs==null||info.splitSourceDirs.length==0",i)
        self.assertIn("O_NOFOLLOW",i);self.assertIn("O_EXCL",i);self.assertIn("Os.fsync(fd)",i)
    def test_monotone_owner_and_explicit_gesture(self):
        p=read("ProductHebrewTrustIssuance")
        self.assertIn("durable.observed==durable.retired",p)
        self.assertIn("Math.addExact(durable.observed,1)",p)
        self.assertIn("durable.held&&durable.pending==0",p)
        self.assertIn("consent.adoptGesture()",p)
        self.assertIn("exact.fresh(now)",p)
        self.assertIn("default boolean authorizeOriginalGesture(LegacyStartGesture exact)throws Exception{return false;}",read("ProductLocalCaptureProof"))
        h=read("AndroidProductHebrewTrust")
        self.assertIn("requireVirginAuthorityStorage",h)
        self.assertIn("packLock.tryLock()",h)
        self.assertIn("ProductHebrewTrustIssuance.coldActive",h)
        self.assertNotIn("new ProductHebrewTrustIssuance.Tap(now)",h)
    def test_retirement_and_scope(self):
        h=read("AndroidProductHebrewTrust");r=read("ProductHebrewTrustRegistry")
        self.assertIn("retired=true;gestures.retire()",h)
        self.assertIn("noUnresolvedRetirement",h)
        self.assertIn("persistRetirementIntent",r)
        self.assertIn("FENCE.beginRetirement(a)",r);self.assertIn("FENCE.completeRetirement(pending,known)",r)
        self.assertIn("launch.resultCurrent()",read("ProductHebrewSetupPanel"))
        self.assertIn("journalEpoch()",read("LocalChangeBus"))
        self.assertIn("ProductHebrewTrustRegistry.capture()",read("CaptureService"))
        self.assertIn("ProductHebrewTrustRegistry.setup(this)",read("MainActivity"))
        self.assertNotIn("java.net",h)

    def test_api29_guards_precede_sensitive_work(self):
        guard='if(Build.VERSION.SDK_INT<29)throw new IOException("product_hebrew_api_unavailable");'
        i=read("AndroidProductHebrewIdentity")
        for method in ("fileStamp(StructStat s)", "signers(Context c)", "verify(Context context,", "ownerPath(Context context)", "createOwner(Installed installed,", "readOwner(Installed installed)", "markRetirement(Installed installed,"):
            start=i.index("{",i.index(method))+1
            self.assertTrue(i[start:].lstrip().startswith(guard),method)
        self.assertIn("if(Build.VERSION.SDK_INT<29)return false;",i)
        h=read("AndroidProductHebrewTrust")
        for method in ("explicit(Context context,", "modelStamp(File file)", "public void warmCapturePack()"):
            start=h.index("{",h.index(method))+1
            self.assertTrue(h[start:].lstrip().startswith(guard),method)
        self.assertIn("if(pins==null)return null;\n        "+guard,h)
        s=read("AndroidProductHebrewSetupHost")
        for method in ("AndroidProductHebrewSetupHost(Context c,", "Distribution(Context context,", "stamp()throws"):
            start=s.index("{",s.index(method))+1
            self.assertTrue(s[start:].lstrip().startswith(guard),method)
        for source in (i,h,s):
            self.assertNotIn('SuppressLint("NewApi")',source)
