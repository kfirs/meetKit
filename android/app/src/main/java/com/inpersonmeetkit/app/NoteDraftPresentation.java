package com.inpersonmeetkit.app;
/** UI completion fence only. A successful journal write is required before calling it. */
final class NoteDraftPresentation {
    private NoteDraftPresentation(){}
    static boolean matches(String owner,String active,String draftOwner,String submittedRaw,String currentRaw){
        return owner!=null&&!owner.isEmpty()&&owner.equals(active)&&owner.equals(draftOwner)&&submittedRaw!=null&&submittedRaw.equals(currentRaw);
    }
    static boolean mayCollapse(boolean exactCurrentRecording,boolean foreground,boolean captureTab){
        return exactCurrentRecording&&foreground&&captureTab;
    }
}
