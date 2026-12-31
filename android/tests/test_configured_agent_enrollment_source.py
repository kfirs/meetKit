"""Unregistered enrollment client source boundaries only."""
from pathlib import Path
import unittest
R=Path(__file__).resolve().parents[1]/'app/src/main'
S=R/'java/com/inpersonmeetkit/app'
class EnrollmentScope(unittest.TestCase):
    def test_no_normal_package_registration_or_credential_store(self):
        source=(S/'MainActivity.java').read_text()
        for name in ('ConfiguredAgentEnrollment','ConfiguredAgentTransport'):
            self.assertNotIn(name,source)
        self.assertIn('send.setEnabled(false)',source)
        self.assertNotIn('selected-transcript-enrollment',(R/'AndroidManifest.xml').read_text())
        client=(S/'ConfiguredAgentEnrollment.java').read_text()
        for forbidden in ('SharedPreferences','getFilesDir','Secrets.','HttpURLConnection','startActivity','startService','agent_available'):
            self.assertNotIn(forbidden,client)
    def test_exact_fresh_status_bounded_credentials_and_explicit_decisions(self):
        client=(S/'ConfiguredAgentEnrollment.java').read_text()
        self.assertIn('need(explicitOwnerApproval);',client)
        self.assertIn('"pending_owner".equals(reviewed.state)',client)
        self.assertIn('need(ownerApprovedExactSlot',client)
        self.assertIn('ConfiguredAgentPairingStatus.verify(recipient,observed',client)
        self.assertIn('p.expiresAt==accepted.expires&&p.current(recipient,now())',client)
        self.assertIn('&&current(c));',client)
        self.assertEqual(client.count('BoundedAgentCall.execute(fence,TIMEOUT'),2)
        self.assertIn('if(bytes!=null)Arrays.fill(bytes,(byte)0)',client)
        self.assertIn('void retire(){fence.revoke();}',client)
        self.assertIn('owner();return t;',client)
        self.assertIn('token=bearer();cancel.check();owner();cancel.check();',client)
        self.assertIn('t=bearer();cancel.check();owner();cancel.check();',client)
if __name__=='__main__':unittest.main()
