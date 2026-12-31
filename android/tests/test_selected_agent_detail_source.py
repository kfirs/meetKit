from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
class SelectedAgentDetailSource(unittest.TestCase):
    def test_default_unavailable_and_explicit_current_segment(self):
        m=(ROOT/"MainActivity.java").read_text()
        self.assertIn("trustedSelectedAgentFactory(){return null;}",m)
        self.assertIn('identify(send,"agent_unavailable");send.setEnabled(false)',m)
        self.assertIn("if(agentDetailFactory==null||result==null",m)
        self.assertIn("currentAgentSource==result&&currentSelection(mid,generation)&&captureForeground",m)
        self.assertIn("openSelectedRead(getApplicationContext(),mid,sourceVersion,Collections.singletonList(segment),request)",m)
        self.assertIn("scope=SelectedAgentDetailSession.open(ticket,source,factory)",m)
        self.assertIn("agentDetailContainer.addView(agentPanel",m)
        self.assertNotIn("PairingFixtureBinding",m)
    def test_exact_source_and_pairing_proof_worker_separate_ui(self):
        s=(ROOT/"SelectedAgentDetailSession.java").read_text()
        self.assertIn("ticket.matches(p)&&source.current(p)&&ticket.current()",s)
        self.assertIn("permit.current()&&same(c,permit.slot().connection)",s)
        self.assertIn("factory.open(new SelectionKey(p,ticket),ticket)",s)
        self.assertIn("source.current(projection)&&permit.current()&&same(recipient,permit.slot().connection)&&host.workerCurrent",s)
        self.assertIn("source.fast(projection)&&source.recipientCurrent(recipient)&&host.recipient()==recipient&&host.fastCurrent",s)
        self.assertIn("source.withCurrent(projection",s)
        panel=(ROOT/"AgentInsightPanel.java").read_text()
        self.assertIn("publication.publish(selection,connection,publicationAuthority,gate",panel)
        self.assertIn("authority.current(selection,connection)",panel)
    def test_detail_lifecycle_and_playback_retirement(self):
        m=(ROOT/"MainActivity.java").read_text()
        self.assertIn("if(connectionPanel!=null)connectionPanel.detach();retireSelectedAgent();super.onPause()",m)
        self.assertIn("private void cancelTranscript(){\n        retireSelectedAgent();",m)
        self.assertIn("private void openSelectedMedia(String mid,LegacySelectedMeeting.Row row){\n        retireSelectedAgent();",m)
        self.assertIn("retireSelectedAgent();\n        if(!LocalAudioProcessingGate.cancelBeforeCapture())",m)
        self.assertIn("LocalChangeBus.CAPTURE|LocalChangeBus.JOURNAL|LocalChangeBus.CONFIG",m)
        self.assertIn("agentTicket.retire();agentTicket=null",m)
        self.assertIn("old!=null)disposeAgentSession(old)",m)
        self.assertIn("session.closeWorker()",m)
        self.assertIn("prepared.retire();}finally{handler.post",m)
        save=m.split("void onSaveInstanceState",1)[-1].split("private final Runnable tick",1)[0]
        for private in ("agentTicket","agentSource","agentSession","agentReadRequest","agentSegmentDialog"):self.assertNotIn(private,save)
if __name__=="__main__":unittest.main()
