package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Looper;
import android.os.Build;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import java.util.function.IntConsumer;
import java.util.Locale;
import java.util.HashMap;
import java.util.Map;

/** Main-thread presentation only. Existing playback worker retains actual player and selection ownership. */
final class LocalPlaybackPanel {
    private final Activity activity;
    private final Map<String,Integer> resources=new HashMap<>();
    private final LinearLayout root;
    private final TextView status,time;
    private final Button play,pause,stop;
    private final SeekBar progress;
    private LocalMediaPresentation.Playback state=new LocalMediaPresentation.Playback(false,false,-1,-1,false,false);
    private boolean dragging,closed;
    LocalPlaybackPanel(Activity activity,boolean verified,Runnable onPlay,Runnable onPause,Runnable onStop,IntConsumer onSeek){
        this.activity=activity;root=new LinearLayout(activity);root.setOrientation(LinearLayout.VERTICAL);int pad=dp(activity,16);root.setPadding(pad,pad,pad,pad);
        TextView info=new TextView(activity);info.setText(str(verified?"playback_saved_audio":"playback_partial_audio"));root.addView(info);
        status=new TextView(activity);root.addView(status);
        time=new TextView(activity);root.addView(time);
        progress=new SeekBar(activity);progress.setMinimumHeight(dp(activity,48));if(Build.VERSION.SDK_INT>=29)progress.setMinHeight(dp(activity,48));progress.setContentDescription(str("playback_position_label"));
        // Keep native SeekBar range/actions. Read current state when queried, rather than
        // announcing each player tick or replacing the control with custom accessibility actions.
        progress.setAccessibilityDelegate(new View.AccessibilityDelegate(){
            @Override public void onInitializeAccessibilityNodeInfo(View host,AccessibilityNodeInfo info){
                super.onInitializeAccessibilityNodeInfo(host,info);
                String description=spokenState();
                if(Build.VERSION.SDK_INT>=30)info.setStateDescription(description);
                else info.setContentDescription(str("playback_seek_legacy",str("playback_position_label"),description));
            }
        });root.addView(progress,new LinearLayout.LayoutParams(-1,dp(activity,48)));
        play=button(activity,str("playback_play_label"),()->{if(!closed&&state.ready&&!state.playing)onPlay.run();});
        pause=button(activity,str("playback_pause_label"),()->{if(!closed&&state.playing)onPause.run();});
        stop=button(activity,str("playback_stop_label"),()->{if(!closed){close();onStop.run();}});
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
        state=next;status.setText(str(next.failed?"playback_failed":!next.ready?"playback_preparing":next.playing?"playback_playing":"playback_ready_paused"));
        time.setText(str("playback_time_label",displayTime(next.positionMs),displayTime(next.durationMs)));play.setEnabled(next.ready&&!next.playing);pause.setEnabled(next.playing);stop.setEnabled(true);
        progress.setEnabled(next.seekable);
        if(!next.seekable)dragging=false;
        if(!dragging){
            progress.setMax(next.durationMs>0?next.durationMs:1);
            progress.setProgress(next.durationMs>0&&next.positionMs>=0?next.positionMs:0);
        }
    }
    // Manual builder currently compiles before generated R.java; use the same package-scoped
    // resource contract as the existing view IDs. Resource linking is checked independently.
    private int resource(String name,String type){String key=type+":"+name;Integer known=resources.get(key);if(known!=null)return known;int id=activity.getResources().getIdentifier(name,type,activity.getPackageName());if(id==0)throw new IllegalStateException("Missing playback resource: "+name);resources.put(key,id);return id;}
    private String str(String name,Object...args){return activity.getString(resource(name,"string"),args);}
    private String quantity(String name,int n){return activity.getResources().getQuantityString(resource(name,"plurals"),n,n);}
    private String displayTime(int ms){
        if(ms<0)return str("playback_unknown");
        int seconds=ms/1000,hours=seconds/3600,minutes=(seconds/60)%60;
        Locale locale=activity.getResources().getConfiguration().getLocales().get(0);
        return hours==0?String.format(locale,"%d:%02d",minutes,seconds%60):String.format(locale,"%d:%02d:%02d",hours,minutes,seconds%60);
    }
    private String spokenTime(int ms){
        if(ms<0)return str("playback_unknown");
        int seconds=ms/1000,hours=seconds/3600,minutes=(seconds/60)%60;
        String rest=quantity("playback_seconds",seconds%60);
        if(hours>0||minutes>0)rest=str("playback_duration_join",quantity("playback_minutes",minutes),rest);
        return hours>0?str("playback_duration_join",quantity("playback_hours",hours),rest):rest;
    }
    private String spokenState(){
        boolean available=!closed&&state.seekable;
        // While a native gesture selects a destination, report the actual slider value;
        // no optimistic change to stored playback state or seek callback ownership.
        int position=available&&state.canSeek(progress.getProgress())?progress.getProgress():state.positionMs;
        return str(available?"playback_seek_spoken":"playback_seek_unavailable",spokenTime(position),spokenTime(state.durationMs));
    }
    void close(){
        closed=true;dragging=false;play.setEnabled(false);pause.setEnabled(false);stop.setEnabled(false);progress.setEnabled(false);progress.setOnSeekBarChangeListener(null);
    }
}
