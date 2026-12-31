package com.inpersonmeetkit.app;

import android.app.Activity;
import android.os.Bundle;
import android.os.Build;
import android.view.View;
import android.view.WindowInsets;
import android.widget.*;
import android.graphics.Insets;

/** Permissionless demo only. Actual panel bytes stay identical to reviewed #46.
 * Never accepts Intent extras, media, credentials, or real input other than a locally typed alias.
 */
public final class SpeakerFixtureActivity extends Activity {
    private SpeakerReviewPanel panel;
    private volatile boolean resumed;
    private volatile SpeakerReviewSelection.Scope exact;
    private long generation;
    private boolean attachedThisResume;
    @Override public void onCreate(Bundle ignored){
        super.onCreate(ignored);
        ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);scroll.setSaveEnabled(false);
        LinearLayout content=new LinearLayout(this);content.setOrientation(LinearLayout.VERTICAL);content.setSaveEnabled(false);
        content.setBackgroundColor(0xff211622);int margin=Math.round(16*getResources().getDisplayMetrics().density);
        content.setPadding(margin,margin,margin,margin);scroll.addView(content,new ScrollView.LayoutParams(-1,-2));
        TextView banner=new TextView(this);banner.setText("SYNTHETIC SPEAKER DEMO\nNo audio recording or saved meetings. Examples are entirely fictional. Use a fictional name; names reset when leaving this screen.");
        banner.setTextColor(0xffffc184);banner.setTextSize(16);banner.setSaveEnabled(false);content.addView(banner,new LinearLayout.LayoutParams(-1,-2));
        panel=new SpeakerReviewPanel(this,new SpeakerReviewSelection.Binding(){
            @Override public boolean current(SpeakerReviewSelection.Scope s){return resumed&&exact==s;}
            @Override public SpeakerTimelineSidecar.Timeline openExisting(SpeakerReviewSelection.Scope s)throws Exception{
                return SpeakerFixtureData.create(()->{if(!current(s))throw new IllegalStateException("fixture_retired");});
            }
        });
        content.addView(panel,new LinearLayout.LayoutParams(-1,-2));setContentView(scroll);
        if(Build.VERSION.SDK_INT>=30)scroll.setOnApplyWindowInsetsListener((v,w)->{
            Insets i=w.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
            v.setPadding(i.left,i.top,i.right,i.bottom);return w;
        });
    }
    @Override public void onResume(){super.onResume();resumed=true;attachedThisResume=false;exact=SpeakerFixtureData.scope(++generation);panel.post(this::attachVisible);}
    @Override public void onWindowFocusChanged(boolean focused){super.onWindowFocusChanged(focused);if(focused)attachVisible();}
    private void attachVisible(){
        if(!resumed||attachedThisResume||panel==null||!panel.isAttachedToWindow()||!panel.isShown()||exact==null)return;
        final SpeakerReviewSelection.Scope scope=exact;attachedThisResume=true;
        panel.attach(scope,()->resumed&&exact==scope&&!isFinishing()&&!isDestroyed()&&panel.isShown());
    }
    @Override public void onPause(){resumed=false;exact=null;if(panel!=null)panel.detach();super.onPause();}
    @Override public void onDestroy(){resumed=false;exact=null;if(panel!=null)panel.detach();super.onDestroy();}
}
