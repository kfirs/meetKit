package com.inpersonmeetkit.app;

/** Main-thread-only token for posted history focus/scroll work, independent of media authority. */
final class HistoryFocusEpoch {
    private long epoch;
    void advance(){epoch++;}
    long snapshot(){return epoch;}
    boolean current(long ticket){return epoch==ticket;}
}
