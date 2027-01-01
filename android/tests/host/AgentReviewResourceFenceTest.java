package com.inpersonmeetkit.app;
/** Actual process-wide reservation semantics across old/new Activity owners. */
public final class AgentReviewResourceFenceTest {
    static int n;static void yes(boolean b){n++;if(!b)throw new AssertionError("review_fence_"+n);}
    public static void main(String[] args){
        AgentReviewResourceFence shared=new AgentReviewResourceFence();
        // Old Activity starts opening; new/recreated Activity must hold media
        // and cannot begin a second review before worker return.
        AgentReviewResourceFence.Token old=shared.reserve();yes(old!=null&&shared.outstanding()&&!shared.held());
        yes(shared.reserve()==null&&shared.outstanding());
        // Stale old completion closes its exact acquired resources successfully.
        yes(shared.verifiedDrain(old)&&!shared.outstanding());
        AgentReviewResourceFence.Token current=shared.reserve();yes(current!=null&&current!=old&&shared.outstanding());
        yes(!shared.verifiedDrain(old)&&shared.outstanding());shared.unknown(old);yes(!shared.held());
        // Recreated Activity cannot use media during pending close.
        yes(shared.reserve()==null&&shared.outstanding());
        shared.unknown(current);yes(shared.held()&&shared.outstanding()&&shared.reserve()==null);
        yes(!shared.verifiedDrain(current)&&shared.held()&&shared.outstanding());
        // Explicit no-attempt denial/verified drain can release only its token.
        AgentReviewResourceFence healthy=new AgentReviewResourceFence();AgentReviewResourceFence.Token denied=healthy.reserve();
        yes(healthy.verifiedDrain(denied)&&healthy.reserve()!=null);
        System.out.println("AGENT_REVIEW_RESOURCE_FENCE checks="+n);
    }
}
