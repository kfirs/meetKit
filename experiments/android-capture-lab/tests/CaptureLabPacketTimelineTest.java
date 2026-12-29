package com.inpersonmeetkit.app;
import java.io.IOException;

public final class CaptureLabPacketTimelineTest {
    private static int checks;
    interface Action {void run()throws Exception;}
    static void yes(boolean b){if(!b)throw new AssertionError();checks++;}
    static void reject(Action a)throws Exception{
        try{a.run();throw new AssertionError("invalid packet accepted");}
        catch(IOException expected){yes("invalid_aac_packet".equals(expected.getMessage()));}
    }
    static CaptureLabPacketTimeline valid()throws Exception{return new CaptureLabPacketTimeline(16000,12_000_000);}
    public static void main(String[] args)throws Exception{
        CaptureLabPacketTimeline t=valid();
        // Pinned 12-second synthetic MP4: ffprobe shows 189 packets,
        // first 21 bytes at -64ms (1024-sample encoder delay), then
        // 188 packets at 0 through 11.968s. Preserve raw deltas.
        yes(t.packet(21,4096,0,-64000)==0);
        for(int i=0;i<188;i++)yes(t.packet(4,4096,0,i*64000L)==(i+1)*64000L);
        yes(t.lastRaw()==11_968_000);
        yes(t.outputTimeAllowed(0));yes(t.outputTimeAllowed(12_032_000));
        yes(!t.outputTimeAllowed(-1));yes(!t.outputTimeAllowed(Long.MAX_VALUE));
        yes(!valid().outputTimeAllowed(0));
        yes(t.end(-1,-1,-1)==12_032_000);
        reject(()->t.packet(4,4096,0,12_032_000));
        reject(()->t.end(-1,-1,-1));
        CaptureLabPacketTimeline non=valid();
        yes(non.packet(4,16,0,0)==0);
        yes(non.packet(4,16,0,64000)==64000);
        yes(non.end(-1,-1,-1)==64000);
        CaptureLabPacketTimeline near=valid();
        yes(near.packet(4,16,0,-1)==0);
        yes(near.packet(4,16,0,0)==1);
        yes(near.end(-1,-1,-1)==1);
        CaptureLabPacketTimeline max=valid();
        yes(max.packet(4,16,0,-192000)==0);
        yes(max.packet(4,16,0,-128000)==64000);
        yes(max.packet(4,16,0,-64000)==128000);
        yes(max.packet(4,16,0,0)==192000);
        reject(()->valid().packet(4,16,0,-192001));
        reject(()->valid().packet(4,16,0,Long.MIN_VALUE));
        reject(()->valid().packet(4,16,0,Long.MAX_VALUE));
        reject(()->valid().packet(4,16,0,12_500_001));
        reject(()->valid().packet(0,16,0,0));
        reject(()->valid().packet(17,16,0,0));
        reject(()->valid().packet(262145,262145,0,0));
        reject(()->valid().packet(4,16,1,0));
        reject(()->valid().packet(4,16,-1,0));
        reject(()->valid().end(-1,-1,-1));
        reject(()->valid().end(-2,-1,-1));
        CaptureLabPacketTimeline early=valid();early.packet(4,16,0,-64000);
        reject(()->early.end(-1,-1,-1));
        reject(()->early.packet(4,16,0,-64000));
        reject(()->early.packet(4,16,0,-65000));
        CaptureLabPacketTimeline reverse=valid();reverse.packet(4,16,0,0);
        reject(()->reverse.packet(4,16,0,-1));
        reject(()->reverse.packet(4,16,0,0));
        reject(()->reverse.packet(4,16,0,500001));
        reject(()->reverse.end(-1,0,-1));
        reject(()->reverse.end(-1,-1,0));
        reject(()->reverse.end(-2,-1,-1));
        reject(()->new CaptureLabPacketTimeline(0,12_000_000));
        reject(()->new CaptureLabPacketTimeline(16000,Long.MAX_VALUE));
        System.out.println("AAC packet timeline: "+checks+" checks passed");
    }
}
