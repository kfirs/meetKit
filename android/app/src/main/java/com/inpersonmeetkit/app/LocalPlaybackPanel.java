package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Looper;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import java.util.function.IntConsumer;

/** Main-thread presentation only. Existing playback worker retains actual player and selection ownership. */
final class LocalPlaybackPanel {
    private final LinearLayout root;
    private final TextView status,time;
    private final Button play,pause,stop;
    private final SeekBar progress;
    private LocalMediaPresentation.Playback state=new LocalMediaPresentation.Playback(false,false,-1,-1,false,false);
    private boolean dragging,closed;
    LocalPlaybackPanel(Activity activity,boolean verified,Runnable onPlay,Runnable onPause,Runnable onStop,IntConsumer onSeek){
        root=new LinearLayout(activity);root.setOrientation(LinearLayout.VERTICAL);int pad=dp(activity,16);root.setPadding(pad,pad,pad,pad);
        TextView info=new TextView(activity);info.setText(verified?"Saved local audio":"Unverified partial audio. Some audio may be missing or unavailable.");root.addView(info);
        status=new TextView(activity);root.addView(status);
        time=new TextView(activity);root.addView(time);
        progress=new SeekBar(activity);progress.setMinHeight(dp(activity,48));progress.setMinimumHeight(dp(activity,48));progress.setContentDescription("Playback position");root.addView(progress,new LinearLayout.LayoutParams(-1,dp(activity,48)));
        play=button(activity,"Play",()->{if(!closed&&state.ready&&!state.playing)onPlay.run();});
        pause=button(activity,"Pause",()->{if(!closed&&state.playing)onPause.run();});
        stop=button(activity,"Stop",()->{if(!closed){close();onStop.run();}});
        progress.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener(){
            public void onStartTrackingTouch(SeekBar bar){dragging=!closed&&state.seekable;}
            public void onProgressChanged(SeekBar bar,int value,boolean fromUser){
                if(fromUser&&!dragging&&!closed&&state.canSeek(value))onSeek.accept(value);
            }
            public void onStopTrackingTouch(SeekBar bar){
                boolean requested=dragging;dragging=false;
                if(requested&&!closed&&state.canSeek(bar.getProgress()))onSeek.accept(bar.getProgress());
            }
        });
        identify(activity,status,"playback_status");identify(activity,time,"playback_time");identify(activity,progress,"playback_seek");identify(activity,play,"playback_play");identify(activity,pause,"playback_pause");identify(activity,stop,"playback_stop");
        render(state);
    }
    private void identify(Activity a,View v,String name){int id=a.getResources().getIdentifier(name,"id",a.getPackageName());if(id!=0)v.setId(id);}
    private int dp(Activity a,int n){return Math.round(n*a.getResources().getDisplayMetrics().density);}
    private Button button(Activity a,String label,Runnable click){
        Button b=new Button(a);b.setText(label);b.setAllCaps(false);b.setMinHeight(dp(a,48));b.setOnClickListener(v->click.run());root.addView(b);return b;
    }
    View view(){return root;}
    void render(LocalMediaPresentation.Playback next){
        if(Looper.myLooper()!=Looper.getMainLooper())throw new IllegalStateException("UI thread required");
        if(closed)return;
        state=next;status.setText(next.failed?"Unable to play this local audio. Original file retained.":!next.ready?"Preparing audio…":next.playing?"Playing":"Ready or paused");
        time.setText(next.timeLabel());play.setEnabled(next.ready&&!next.playing);pause.setEnabled(next.playing);stop.setEnabled(true);
        progress.setEnabled(next.seekable);
        if(!next.seekable)dragging=false;
        if(!dragging){
            progress.setMax(next.durationMs>0?next.durationMs:1);
            progress.setProgress(next.durationMs>0&&next.positionMs>=0?next.positionMs:0);
        }
    }
    void close(){
        closed=true;dragging=false;play.setEnabled(false);pause.setEnabled(false);stop.setEnabled(false);progress.setEnabled(false);progress.setOnSeekBarChangeListener(null);
    }
}
