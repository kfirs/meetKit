"""Host-only receipt tests; no Android, credentials, or network."""
import unittest
from journey_receipt import EXPECTED,OUTER,collect,verified
class JourneyReceipt(unittest.TestCase):
    def test_order_exact(self):
        good='\n'.join(EXPECTED);self.assertTrue(verified(good));self.assertTrue(verified('unrelated private text\n'+good))
        for bad in (EXPECTED[:-1],EXPECTED[1:],EXPECTED+(EXPECTED[-1],),EXPECTED[:4]+(EXPECTED[5],EXPECTED[4])+EXPECTED[6:],EXPECTED+('JOURNEYTEST_STAGE:HOLD',),EXPECTED+('JOURNEYTEST_STAGE:AGENT_SCOPED_RETURN:UNKNOWN',)):
            self.assertFalse(verified('\n'.join(bad)))
    def test_only_finite_output(self):
        _,bad,public=collect('secret token alpha\nJOURNEYTEST_STAGE:SECRET=alpha\n'+EXPECTED[0]+'\nJOURNEYTEST_STAGE:HOLD');self.assertTrue(bad);self.assertEqual(public,(EXPECTED[0],'JOURNEYTEST_STAGE:HOLD'))
        self.assertTrue(verified('\n'.join(tuple(sorted(OUTER))+EXPECTED)))
        self.assertFalse(verified('\n'.join(tuple(OUTER)*2+EXPECTED)))
if __name__=='__main__':unittest.main()
