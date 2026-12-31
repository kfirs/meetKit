"""Source/ordering guard only; actual geometry and rendered visual review remain device gates."""
import unittest,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'app/src/main/java/com/inpersonmeetkit/app'
S=(P/'MainActivity.java').read_text();ORB=(P/'LivingCaptureOrb.java').read_text()
class NativeErgonomics(unittest.TestCase):
    def test_primary_action_order_and_consent(self):
        body=S.split('setupPanel=section()',1)[1].split('layout=capturePanel;captureActions',1)[0]
        self.assertLess(body.index('consentNotice=compactLabel("Tap only if everyone agrees to recording and photos."'),body.index('start.setText("Agree & start meeting")'))
        self.assertIn('start.setOnClickListener(this::startMeeting)',body)
        self.assertLess(body.index('uploadDisclosure=compactLabel('),body.index('share=new Switch'))
        self.assertLess(body.index('share=new Switch'),body.index('uploadChoiceSummary=compactLabel('))
        self.assertLess(body.index('uploadChoiceSummary=compactLabel('),body.index('start.setText('))
        self.assertLess(body.index('share=new Switch'),body.index('meetingInfoToggle=button('))
        self.assertLess(body.index('meetingInfoToggle=button('),body.index('preferenceSummary='))
        self.assertIn('share.setChecked(false);share.setEnabled(false)',body)
        self.assertIn('getString(R.string.upload_destination,uploadOriginLabel(verifiedOrigin))',S)
        self.assertIn('meetingInfoDetails.setVisibility(View.GONE)',body)
        self.assertIn('share.setOnCheckedChangeListener',body)
        self.assertIn('share.isChecked()&&uploadVerified?R.string.upload_selected',S)
        self.assertIn('b.setMinHeight(dp(60))',S)
        self.assertIn('share.setSaveEnabled(false)',body)
    def test_single_page_and_evidence_order(self):
        self.assertIn('hasPrevious||hasNext?View.VISIBLE:View.GONE',S)
        self.assertIn('pageControls(previousPage,nextPage,historyPage>0,to<data.size())',S)
        self.assertIn('pageControls(selectedPrev,selectedNext,selectedPage>0,to<m.rows.size())',S)
        body=S.split('selectedHeading=heading(',1)[1].split('agentsPanel=panel()',1)[0]
        self.assertLess(body.index('selectedRows=new LinearLayout'),body.index('selectedRefresh=button'))
        self.assertIn('Labels do not verify media bytes',body)
        self.assertIn('m.transferExplanation()+"\\n"+m.agentExplanation()',S)
        self.assertIn('meta+(r.text.isEmpty()?"":"\\n"+r.text)',S)
    def test_orb_uses_confirmed_state_not_ui_intention(self):
        self.assertIn('String observedOwner=CaptureService.notificationMeeting;',S)
        self.assertIn('CaptureService.running&&"recording".equals(rs)&&MeetingStore.validId(rid)&&rid.equals(CaptureService.microphoneMeeting)&&rid.equals(observedOwner)',S)
        self.assertIn('CaptureService.running&&"paused".equals(rs)&&MeetingStore.validId(rid)&&rid.equals(observedOwner)&&!MeetingStore.validId(CaptureService.microphoneMeeting)',S)
        self.assertIn('String chips=!uncertain&&(exactLive||exactPause)?revidence:""',S)
        self.assertIn('CaptureService.inputUnconfirmed||!CaptureService.failure.isEmpty()',S)
        self.assertIn('operation.get()||CaptureService.busy||CaptureService.launchPending',S)
        self.assertIn('captureForeground=false;cameraForegroundEpoch++;captureOrb.stop()',S)
        self.assertIn('visible=false;dismissPreferenceChoice();captureOrb.stop()',S)
        self.assertIn('captureOrb.stop();command("pause",actualMic)',S)
        self.assertIn('captureOrb.stop();command("finish")',S)
        self.assertIn('ValueAnimator.areAnimatorsEnabled()',ORB)
        self.assertIn('isAttachedToWindow()&&isShown()&&getWindowVisibility()==VISIBLE&&hasWindowFocus()',ORB)
        self.assertIn('onDetachedFromWindow(){pulse.cancel()',ORB)
        self.assertIn('onWindowFocusChanged(boolean focused)',ORB)
        self.assertNotIn('CaptureService',ORB)
    def test_actual_timer_and_footer(self):
        self.assertIn('elapsedCaption=compactLabel("Meeting elapsed (includes breaks)")',S)
        self.assertIn('persistedStart=m.optString("started_at")',S)
        self.assertIn('elapsedDisplay.observe(rid,rstart,System.currentTimeMillis(),SystemClock.elapsedRealtime()',S)
        self.assertIn('!uncertain&&(exactLive||exactPause)',S)
        self.assertIn('evidence.length()<=1000',S)
        self.assertIn('captureFooter.setVisibility(mustCapture?View.VISIBLE:View.GONE)',S)
        self.assertIn('shell.addView(captureFooter,new LinearLayout.LayoutParams(-1,-2))',S)
        self.assertIn('progress.setMinimumHeight(dp(activity,48))',(P/'LocalPlaybackPanel.java').read_text())
        self.assertIn('root.addView(progress,new LinearLayout.LayoutParams(-1,dp(activity,48)))',(P/'LocalPlaybackPanel.java').read_text())
    def test_nav_and_semantic_ids(self):
        self.assertIn('agentsNav=navButton("Settings",',S)
        self.assertIn('new LinearLayout.LayoutParams(0,-1,1);lp.setMargins',S)
        self.assertIn('navigation.setBaselineAligned(false)',S)
        ids={n.attrib['name'] for n in ET.parse(ROOT/'app/src/main/res/values/product_ui_ids.xml').getroot()}
        for i in ('settings_agent_add','settings_agent_remove','capture_preference_summary','settings_language_availability'):
            self.assertIn(i,ids);self.assertIn('"'+i+'"',S)
if __name__=='__main__':unittest.main()
