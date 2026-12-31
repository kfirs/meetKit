"""No registration or implicit transfer; exact metadata-only state machine."""
from pathlib import Path
import unittest
S=Path(__file__).resolve().parents[1]/'app/src/main/java/com/inpersonmeetkit/app'
class SettingsPhase(unittest.TestCase):
    def test_no_normal_ui_registration(self):
        a=(S/'MainActivity.java').read_text()
        for name in ('PairingSettingsController','PairingSettingsClientAdapter','ConfiguredAgentEnrollment','ConfiguredAgentTransport'):
            self.assertNotIn(name,a)
        self.assertIn('send.setEnabled(false)',a)
    def test_durable_intent_before_explicit_remote_actions(self):
        c=(S/'PairingSettingsController.java').read_text()
        for marker,remote in [('Phase.BEGIN_UNCERTAIN,null,false,false','remote.begin(term)'),('Phase.CONFIRM_UNCERTAIN,e.slot,true,false','remote.confirm(e.slot)'),('Phase.CANCEL_UNCERTAIN,e.slot,e.localConfirmIntent,false','remote.cancelProposal(e.term)')]:
            self.assertLess(c.index(marker,c.index('void begin(')),c.index(remote))
        self.assertIn('journal.compareAndSet(old==null?0:old.revision,n)',c)
        self.assertIn('expected.phase==Phase.CANCEL_UNCERTAIN',c)
        self.assertIn('e.slot==null?remote.lookup(e.term):remote.status(e.slot)',c)
        a=(S/'PairingSettingsClientAdapter.java').read_text()
        self.assertLess(a.index('client.boundTo(origin,expected)'),a.index('operation.invoke(client)'))
        self.assertIn('finally{client.retire();}',a)
    def test_metadata_codec_and_fresh_send_boundary(self):
        c=(S/'PairingSettingsController.java').read_text()
        encode=c.split('static byte[] encode(',1)[1].split('private static long integer',1)[0]
        for bad in ('token','credential','transcript','label','secret','Bundle'):
            self.assertNotIn(bad,encode)
        self.assertIn('validate(e,expected,origin,now)',c)
        self.assertIn('java.util.Arrays.equals(raw,encode(e))',c)
        self.assertIn('confirmedSlotForFreshCheck()',c)
        self.assertIn('observed>=old.observedAt',c)
        self.assertIn('slot.validatedAt',c)
        self.assertIn('e.revision==revision&&phase(e)==Phase.ACTIVE',c)
        self.assertIn('A downstream selected-send',c)
if __name__=='__main__':unittest.main()
