package com.inpersonmeetkit.app;

import java.nio.charset.StandardCharsets;
import java.util.Collections;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
import static com.inpersonmeetkit.app.LegacyTranscriptWorkerSpike.*;

/** Synthetic-only authority namespace. Never used by the production recorder,
 * D1 normal-Finish provenance or actual account/recipient authorization. */
final class FixtureJourneySelection {
    static final V7SyntheticFixture.Scenario FIXTURE=V7SyntheticFixture.Scenario.SHORT;
    static final String SOURCE_DOMAIN="meetmekit.synthetic-product-journey.source.v1", VERSION_DOMAIN="meetmekit.synthetic-product-journey.selected.v1";
    final SelectedTranscriptProjection projected;
    final AgentTranscriptHandoff.Selection wire;
    final String provenance;
    final FixtureProductJournal journal;
    private static String digest(String text)throws Exception{return hash(text.getBytes(StandardCharsets.UTF_8));}
    FixtureJourneySelection(Result current,FixtureProductJournal journal)throws Exception{
        need(journal!=null,"fixture_journal_required");this.journal=journal;
        need(current!=null&&current.installation.equals(V7SyntheticFixture.OWNER)&&FIXTURE.meeting.equals(current.meeting)&&current.ordered.size()==1,"fixture_only_scope");
        V7SyntheticFixture.Part fixed=FIXTURE.parts[0];Segment segment=current.ordered.get(0);
        need(fixed.id.equals(segment.id)&&segment.sourceFrames==fixed.frames&&segment.rate==16000&&segment.channels==1&&segment.frames==fixed.frames,"fixture_frames");
        need(current.sourceDigest.equals(digest(FIXTURE.raw())),"fixture_manifest_mismatch");
        projected=SelectedTranscriptProjection.fromCurrent(current,current.key,Collections.singletonList(fixed.id));
        provenance=digest(SOURCE_DOMAIN+"\n"+journal.binding+"\n"+V7SyntheticFixture.OWNER+"\n"+FIXTURE.meeting+"\n"+fixed.sha+"\n"+fixed.bytes+"\n"+fixed.frames+"\n"+current.sourceDigest+"\n");
        // Distinct domain even though the same reviewed resolver/worker and
        // explicit-selection logic are used. Never emit a product seal/version.
        String fixtureSeal=digest(SOURCE_DOMAIN+"\n"+provenance+"\n"+projected.seal+"\n");
        String fixtureVersion=digest(VERSION_DOMAIN+"\n"+fixtureSeal+"\n"+projected.version+"\n");
        wire=new AgentTranscriptHandoff.Selection(journal.meeting,fixtureSeal,fixtureVersion,"he",projected.text);
    }
    boolean same(FixtureJourneySelection other){return other!=null&&journal.same(other.journal)&&provenance.equals(other.provenance)&&projected.same(other.projected)&&wire.seal.equals(other.wire.seal)&&wire.version.equals(other.wire.version)&&wire.text.equals(other.wire.text);}
}
