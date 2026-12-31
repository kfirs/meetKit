package com.inpersonmeetkit.app;

import java.util.*;
/** Fixed synthetic metadata only: no audio, model, file, account, or recipient. */
final class SpeakerFixtureData {
    static final String OWNER="11111111-1111-4111-8111-111111111111", INSTALL="22222222-2222-4222-8222-222222222222",
        MEETING="33333333-3333-4333-8333-333333333333", A="44444444-4444-4444-8444-444444444444",B="55555555-5555-4555-8555-555555555555";
    static String hash(char x){char[] c=new char[64];Arrays.fill(c,x);return new String(c);}
    static SpeakerReviewSelection.Scope scope(long generation){return new SpeakerReviewSelection.Scope(OWNER,INSTALL,MEETING,1,hash('a'),hash('b'),generation);}
    private static SpeakerTimelineSidecar.ModelProvenance model(String id,SpeakerTimelineSidecar.OutputContract output)throws Exception{
        return new SpeakerTimelineSidecar.ModelProvenance(id,"1",hash('1'),hash('2'),hash('3'),hash('4'),hash('c'),hash('d'),hash('e'),output);
    }
    static SpeakerTimelineSidecar.Timeline create(SpeakerAlignmentPolicy.Check gate)throws Exception{
        String first="Approve sample budget next deadline", second="Review sample tasks tomorrow";
        long frames=80000;
        SpeakerTimestampAdapter.Result a=SpeakerTimestampAdapter.capture(first,new String[]{"▁Approve","▁sample","▁budget","▁next","▁deadline"},new float[]{0,.8f,1.6f,2.4f,3.2f},frames);
        SpeakerTimestampAdapter.Result b=SpeakerTimestampAdapter.capture(second,new String[]{"▁Review","▁sample","▁tasks","▁tomorrow"},new float[]{0,.7f,1.4f,2.1f},frames);
        SpeakerTimelineSidecar.Expected e=new SpeakerTimelineSidecar.Expected(OWNER,INSTALL,MEETING,1,hash('a'),hash('b'),
            model("asr.fixture",SpeakerTimelineSidecar.OutputContract.TOKEN_START_V1),model("diar.fixture",SpeakerTimelineSidecar.OutputContract.DIARIZATION_SPAN_V1),hash('d'),Arrays.asList(
              new SpeakerTimelineSidecar.ExpectedSegment(A,first,frames),new SpeakerTimelineSidecar.ExpectedSegment(B,second,frames)));
        SpeakerTimelineSidecar.Section s1=new SpeakerTimelineSidecar.Section(A,a.words,Arrays.asList(
            new SpeakerAlignmentPolicy.Span(0,0,25600),new SpeakerAlignmentPolicy.Span(1,25600,64000),new SpeakerAlignmentPolicy.Span(0,38400,44800)));
        SpeakerTimelineSidecar.Section s2=new SpeakerTimelineSidecar.Section(B,b.words,Collections.singletonList(new SpeakerAlignmentPolicy.Span(0,0,44800)));
        return SpeakerTimelineSidecar.decode(e,SpeakerTimelineSidecar.encode(e,Arrays.asList(s1,s2),gate),gate);
    }
}
