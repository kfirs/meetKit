package com.inpersonmeetkit.app;

/** Separate compiled-in, opt-in geometry strategy. No recorder/model
 * registration, no VAD, no sample removal, no agent authority. */
final class ParakeetEnergyWindowStrategy implements ParakeetMeetingWindows.WindowStrategy {
    public String version(){return ParakeetPauseCandidate.VERSION;}
    public ParakeetMeetingWindows.Cut choose(float[] candidate,ParakeetOfflineWindow.Fence fence)throws Exception{
        ParakeetPauseCandidate.Cut cut=ParakeetPauseCandidate.choose(candidate,fence);
        return new ParakeetMeetingWindows.Cut(cut.nextStart,cut.end,cut.energyCandidate);
    }
}
