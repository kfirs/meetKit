package com.inpersonmeetkit.app;
public final class LocalFlowQualificationTest {
    public static void main(String[] args){
        if(!LocalFlowQualification.admitted("com.inpersonmeetkit.app.journeytest",true)
           ||LocalFlowQualification.admitted("com.inpersonmeetkit.app.journeytest",false)
           ||LocalFlowQualification.admitted("com.inpersonmeetkit.app",true)
           ||LocalFlowQualification.admitted("com.inpersonmeetkit.app.journeytest.other",true)
           ||LocalFlowQualification.admitted(null,true))throw new AssertionError("qualification");
        System.out.println("LOCAL_FLOW_QUALIFICATION checks=5");
    }
}
