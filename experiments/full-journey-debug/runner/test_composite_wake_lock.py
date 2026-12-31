import unittest
from composite_wake_lock import no_seal_lock,Hold
def dump(rows,count=None):
    return "Power Manager State:\nother\nWake Locks: size="+str(len(rows) if count is None else count)+"\n"+"".join(" "+r+"\n" for r in rows)+"\nSuspend Blockers: size=1\n blocker\n"
class Test(unittest.TestCase):
    def test_absence(self):
        self.assertTrue(no_seal_lock(dump([]),10123))
        self.assertTrue(no_seal_lock(dump(["PARTIAL_WAKE_LOCK  'AudioMix' ACQ=-1s (uid=1000 pid=4321)","SCREEN_BRIGHT_WAKE_LOCK  'Other' ON_AFTER_RELEASE (uid=1001)"]),10123))
    def test_actual_seal_tag_block(self):
        for uid,reason in [(10123,"WAKE_LOCK_SEAL_HELD"),(10124,"WAKE_LOCK_SEAL_FOREIGN")]:
            with self.assertRaisesRegex(Hold,reason):no_seal_lock(dump([f"PARTIAL_WAKE_LOCK  'MeetMeKit:seal' ACQ=-2s (uid={uid} pid=4321)"]),10123)
    def test_malformed_count_and_row(self):
        for raw in [dump([],1),dump(["broken"]),dump([])+"Wake Locks: size=0\n","Power Manager State:"]:
            with self.assertRaises(Hold):no_seal_lock(raw,10123)
if __name__=="__main__":unittest.main()
