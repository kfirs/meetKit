package com.inpersonmeetkit.app;

public final class FoundationPolicyTest {
    private static int checks=0;
    private static void check(boolean x,String name){checks++;if(!x)throw new AssertionError(name);}
    public static void main(String[] a){
        check(FoundationPolicy.canBegin("start","starting",false,false,false,true),"visible consented start");
        check(!FoundationPolicy.canBegin("start","starting",false,false,false,false),"no consent");
        check(!FoundationPolicy.canBegin("start","starting",true,true,false,true),"duplicate start");
        check(!FoundationPolicy.canBegin("start","interrupted",false,false,false,true),"no interrupted auto restart");
        check(!FoundationPolicy.canBegin("resume","interrupted",true,true,false,true),"no interrupted resume");
        check(FoundationPolicy.canBegin("resume","paused",true,true,false,true),"resume same active session");
        check(!FoundationPolicy.canBegin("resume","paused",true,false,false,true),"wrong session");
        check(!FoundationPolicy.canBegin("resume","paused",true,true,true,true),"duplicate recorder");
        String activeMic="6ad17cf3-ef8f-43c5-98ed-02469ab7c89d";
        check(FoundationPolicy.pauseAvailable(activeMic,activeMic),"live microphone Pause ignores camera/UI readiness");
        check(!FoundationPolicy.pauseAvailable(activeMic,""),"no active microphone");
        check(!FoundationPolicy.pauseAvailable(activeMic,"6ad17cf3-ef8f-43c5-98ed-02469ab7c89e"),"no cross-meeting pause");
        check(FoundationPolicy.canPause("recording",true,true),"same live capture can always pause");
        check(!FoundationPolicy.canPause("paused",true,false),"already paused");
        check(!FoundationPolicy.canPause("recording",false,true),"wrong meeting pause denied");
        check(FoundationPolicy.abandoned("recording",false,false),"stale active capture");
        check(FoundationPolicy.abandoned("pausing",false,false),"crash during seal");
        check(FoundationPolicy.abandoned("starting",false,false),"crash before recorder");
        check(!FoundationPolicy.abandoned("starting",false,true),"live owner's pending start");
        check(!FoundationPolicy.abandoned("recording",true,false),"live service in background");
        check(!FoundationPolicy.abandoned("finished",false,false),"sealed terminal");
        check(!FoundationPolicy.abandoned("interrupted",false,false),"already local");
        check(FoundationPolicy.uploadEligible("finished",true,false,false,"pending"),"consented sealed upload");
        check(!FoundationPolicy.uploadEligible("finished",false,false,false,"pending"),"local-only");
        check(!FoundationPolicy.uploadEligible("finished",true,true,false,"pending"),"recovered meeting never auto uploads");
        check(!FoundationPolicy.uploadEligible("finished",true,false,true,"pending"),"raw segment never auto uploads");
        check(!FoundationPolicy.uploadEligible("recording",true,false,false,"pending"),"no premature upload");
        check(!FoundationPolicy.uploadEligible("finished",true,false,false,"uploaded"),"completed no re-send");
        check(!FoundationPolicy.uploadEligible("finished",true,false,false,"blocked (HTTP 403)"),"explicit retry required");
        check(FoundationPolicy.waitForSeal("finishing",true,true),"pre-armed job waits");
        check(!FoundationPolicy.waitForSeal("finishing",false,true),"abandoned finishing not resumed");
        check(!FoundationPolicy.waitForSeal("finishing",true,false),"unrelated active meeting");
        check(FoundationPolicy.acceptedServerState("queued"),"server queued");
        check(FoundationPolicy.acceptedServerState("ready"),"server ready");
        check(!FoundationPolicy.acceptedServerState("uploading"),"not a complete receipt");
        check(!FoundationPolicy.acceptedServerState("deleted"),"do not treat deleted as accepted");
        check(FoundationPolicy.nextJobId(56703,56703)==56704,"legacy identifier reserved");
        check(FoundationPolicy.nextJobId(10000,56703)==10000,"separate sequential IDs");
        try{FoundationPolicy.nextJobId(Integer.MAX_VALUE,56703);throw new AssertionError("overflow");}catch(IllegalArgumentException expected){checks++;}
        String id="6ad17cf3-ef8f-43c5-98ed-02469ab7c89d";
        check(FoundationPolicy.validAsset(id+".m4a"),"audio asset");
        check(FoundationPolicy.validAsset(id+".jpg"),"photo asset");
        check(!FoundationPolicy.validAsset(id+".mp3"),"unknown format");
        check(!FoundationPolicy.validAsset("../"+id+".jpg"),"traversal");
        check(!FoundationPolicy.validAsset(null),"null asset");
        check(!FoundationPolicy.validAsset("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"+".m4a"),"non-UUID name");
        System.out.println("FoundationPolicy: "+checks+" checks passed.");
    }
}
