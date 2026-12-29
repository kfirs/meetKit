package com.inpersonmeetkit.app;
import java.io.*;

/** Trusted Context base can have an OS alias; children still must be exact and not symlinks. */
final class LegacyCameraAdmission {
    private LegacyCameraAdmission(){}
    static File trustedMeetingRoot(File contextFiles)throws IOException {
        File base=contextFiles.getCanonicalFile();
        if(!base.isDirectory()||!CanonicalPhotoStaging.safe(base))throw new IOException("Camera storage unavailable");
        File root=new File(base,"meetings");
        if(!CanonicalPhotoStaging.safe(root)||!root.isDirectory())throw new IOException("Camera meeting storage unavailable");
        return root;
    }
    static File target(File root,String meeting,String photo)throws IOException{
        if(!FoundationPolicy.validId(meeting)||!FoundationPolicy.validId(photo)||!CanonicalPhotoStaging.safe(root))throw new IOException("Camera selection unavailable");
        File d=new File(root,meeting),f=new File(d,photo+".jpg");
        if(!CanonicalPhotoStaging.safe(d)||!d.isDirectory()||!CanonicalPhotoStaging.safe(f))throw new IOException("Camera target unavailable");
        return f;
    }
    static boolean eligible(String meeting,String generation,long epoch,String selected,String state,
                            String mic,String notice,String actualGeneration,long actualEpoch,
                            boolean foreground,boolean captureTab,boolean running,boolean busyOrUncertain,
                            boolean durableRequest,boolean pendingConflict){
        return FoundationPolicy.validId(meeting)&&FoundationPolicy.validId(generation)
            &&epoch==actualEpoch&&foreground&&captureTab&&running&&!busyOrUncertain&&durableRequest&&!pendingConflict
            &&meeting.equals(selected)&&"recording".equals(state)&&meeting.equals(mic)&&meeting.equals(notice)
            &&generation.equals(actualGeneration);
    }
}
