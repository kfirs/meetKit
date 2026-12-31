"""Source assertions for the compact consented Start. No device or external route."""
from pathlib import Path
import re,unittest

R=Path(__file__).resolve().parents[1];P=R/'app/src/main/java/com/inpersonmeetkit/app'
S=(P/'MainActivity.java').read_text();M=(P/'MeetingStore.java').read_text();C=(P/'CaptureService.java').read_text();H=(P/'MeetingStartSetup.java').read_text()
B=S.split('setupPanel=section()',1)[1].split('layout=capturePanel;captureActions=',1)[0]
START=S.split('private void startMeeting(View confirmedStart)',1)[1].split('private void saveConfig()',1)[0]
class CompactStart(unittest.TestCase):
    def test_single_deliberate_consent_event(self):
        self.assertEqual(S.count('this::startMeeting'),1)
        self.assertEqual(len(re.findall(r'\bstartMeeting\s*\(',S)),1)
        self.assertIn('Tap only if everyone agrees to recording and photos.',B)
        self.assertIn('Agree & start meeting',B)
        self.assertIn('Confirms everyone agrees to recording and photos.',B)
        self.assertNotIn('consent=new CheckBox',S);self.assertNotIn('consent.setChecked',S)
        self.assertIn('start.setEnabled(false)',B)
        self.assertIn('confirmedStart!=start||!visible||!captureForeground||tab!=0||!start.isEnabled()||!start.isShown()',START)
        self.assertIn('put("consent",true)',M);self.assertIn('m.optBoolean("consent")',C)
    def test_permissions_do_not_replay_consent(self):
        cb=S.split('onRequestPermissionsResult',1)[1].split('private void command(',1)[0]
        self.assertIn('Tap Agree & start meeting again when everyone agrees.',cb)
        self.assertNotIn('startMeeting(',cb);self.assertNotIn('MeetingStore.create',cb);self.assertNotIn('command(',cb)
        self.assertLess(START.index('requestPermissions('),START.index('LegacyStartGesture.Tap originalTap'))
        self.assertLess(START.index('new LegacyStartGesture.Tap'),START.index('MeetingStore.create'))
        self.assertIn('originalTap.fresh(SystemClock.elapsedRealtime())',START)
        self.assertIn('originalTap.revoke()',START);self.assertIn('if(pendingStartTap!=null)pendingStartTap.revoke()',S)
    def test_relaunch_has_no_remembered_consent_or_upload_authority(self):
        create=S.split('public void onCreate(Bundle b)',1)[1].split('protected void onStart()',1)[0]
        state=S.split('protected void onSaveInstanceState(Bundle b)',1)[1].split('private final Runnable tick=',1)[0]
        launch=S.split('protected void onStart()',1)[1].split('protected void onResume()',1)[0]
        self.assertNotIn('MeetingStore.create',create);self.assertNotIn('command("start"',create)
        self.assertNotIn('startMeeting(',create);self.assertNotIn('setChecked(true)',B)
        self.assertNotIn('consent',state.lower());self.assertNotIn('token',state.lower());self.assertNotIn('upload',state.lower())
        self.assertIn('invalidateUploadConsent()',launch);self.assertNotIn('startMeeting(',launch)
        invalid=S.split('private void invalidateUploadConsent()',1)[1].split('private void refreshUploadConsent(',1)[0]
        self.assertIn('uploadVerified=false;share.setChecked(false);consentedOrigin="";consentedKey="";share.setEnabled(false)',invalid)
        summary=S.split('private void showUploadChoice()',1)[1].split('private void invalidateUploadConsent()',1)[0]
        self.assertIn('getString(R.string.upload_destination,uploadOriginLabel(verifiedOrigin))',summary)
        for forbidden in ('verifiedKey','consentedKey','token.getText','endpoint.getText','Secrets.get'):
            self.assertNotIn(forbidden,summary)
        self.assertIn('LivingProductState.uploadMatches(origin,key,config.getString("origin",""),config.getString("key",""),endpoint.getText().toString(),!token.getText().toString().isEmpty())',S)
    def test_title_local_validated_before_permission_or_persistence(self):
        self.assertIn('MeetingStartSetup.defaultTitle(System.currentTimeMillis(),java.time.ZoneId.systemDefault())',S)
        self.assertIn('titleNeedsNewDefault=false;title.setText(newMeetingTitle())',B)
        self.assertNotIn('meetingTitleDraft',S);self.assertNotIn('b.putString("title',S);self.assertNotIn('b.putBoolean("titleNeedsNewDefault',S)
        self.assertIn('titleNeedsNewDefault=true',START)
        self.assertIn('setupStartEligible&&titleNeedsNewDefault',S)
        self.assertLess(START.index('MeetingStartSetup.normalizedTitle'),START.index('requestPermissions('))
        self.assertIn('if(meetingTitle==null){refreshStartTitle();return;}',START)
        self.assertIn('start.setEnabled(setupStartEligible&&valid&&visible&&captureForeground&&shownEpoch==LocalChanges.BUS.epoch())',S)
        self.assertIn('shownEpoch=-1;pollForSafety=true;setupStartEligible=false;start.setEnabled(false)',S)
        self.assertIn('MeetingStore.create(this,meetingTitle,origin,key,auto)',START)
        self.assertNotIn('getIntent()',B);self.assertNotIn('agent',H.lower().split('final class',1)[1])
    def test_upload_explicit_and_collapsible_info_is_display_only(self):
        self.assertIn('share=new Switch(this)',B);self.assertIn('share.setSaveEnabled(false);share.setChecked(false);share.setEnabled(false)',B)
        self.assertIn('getString(R.string.upload_destination,uploadOriginLabel(verifiedOrigin))',S)
        self.assertIn('checked&&uploadVerified?verifiedOrigin:""',B);self.assertIn('checked&&uploadVerified?verifiedKey:""',B)
        self.assertIn('if(auto&&(!uploadVerified||!approvedOrigin.equals(verifiedOrigin)||!approvedKey.equals(verifiedKey)))',START)
        self.assertIn('LivingProductState.uploadMatches(approvedOrigin,approvedKey,origin,key,enteredOrigin,tokenEntered)',START)
        self.assertIn('share.setChecked(false);command("start"',START)
        helper=S.split('private void toggleMeetingInfo()',1)[1].split('private void showUploadChoice()',1)[0]
        self.assertIn('meetingInfoDetails.setVisibility',helper);self.assertNotIn('share.',helper);self.assertNotIn('MeetingStore',helper)
        self.assertIn('share.setMinimumHeight(dp(48))',B);self.assertIn('styleButton(start);recordAction(start)',B)
        self.assertIn('new LinearLayout.LayoutParams(-1,-2)',B);self.assertIn('start.setSingleLine(false)',B);self.assertIn('share.setSingleLine(false)',B)
if __name__=='__main__':unittest.main()
