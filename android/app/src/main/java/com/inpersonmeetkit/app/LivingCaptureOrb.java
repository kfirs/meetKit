package com.inpersonmeetkit.app;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.os.Build;
import android.view.View;

/** Pure decoration: no sample waveform, media access, timer or recorder authority. */
final class LivingCaptureOrb extends View {
    private static final int AMBER=0xffffb36e,LILAC=0xffd5aef5,DARK=0xff17131f,MUTED=0xff93809e;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF arc=new RectF();private SweepGradient ringGradient,liveGradient;private RadialGradient halo;
    private static final float[] COS=new float[64],SIN=new float[64];static{for(int i=0;i<64;i++){double angle=2*Math.PI*i/64;COS[i]=(float)Math.cos(angle);SIN[i]=(float)Math.sin(angle);}}
    private final ValueAnimator pulse=ValueAnimator.ofFloat(0f,1f);
    private String observed="";private boolean active,uncertain=true,foreground;
    private float motion;private boolean centreReserved;
    LivingCaptureOrb(Context context){
        super(context);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);setFocusable(false);setClickable(false);
        pulse.setDuration(1700);pulse.setRepeatCount(ValueAnimator.INFINITE);pulse.setRepeatMode(ValueAnimator.REVERSE);
        pulse.addUpdateListener(a->{motion=(float)a.getAnimatedValue();invalidate();});
    }
    void display(String status,boolean active,boolean uncertain,boolean foreground){
        String next=status==null?"":status;boolean changed=!observed.equals(next)||this.active!=active||this.uncertain!=uncertain||this.foreground!=foreground;
        this.observed=next;this.active=active;this.uncertain=uncertain;this.foreground=foreground;syncMotion();if(changed)invalidate();
    }
    void reserveCentre(boolean reserved){centreReserved=reserved;invalidate();}
    void stop(){foreground=false;syncMotion();invalidate();}
    private void syncMotion(){
        if(pulse==null)return;
        boolean enabled=Build.VERSION.SDK_INT<26||ValueAnimator.areAnimatorsEnabled();
        boolean animate=LivingCaptureOrbState.willPulse(observed,active,uncertain,foreground,enabled)&&isAttachedToWindow()&&isShown()&&getWindowVisibility()==VISIBLE&&hasWindowFocus();
        if(animate&&!pulse.isStarted())pulse.start();
        else if(!animate&&pulse.isStarted()){pulse.cancel();motion=0f;invalidate();}
    }
    @Override protected void onAttachedToWindow(){super.onAttachedToWindow();syncMotion();}
    @Override protected void onDetachedFromWindow(){pulse.cancel();motion=0f;super.onDetachedFromWindow();}
    @Override protected void onWindowVisibilityChanged(int visibility){super.onWindowVisibilityChanged(visibility);syncMotion();}
    @Override public void onWindowFocusChanged(boolean focused){super.onWindowFocusChanged(focused);syncMotion();}
    @Override protected void onSizeChanged(int w,int h,int oldw,int oldh){super.onSizeChanged(w,h,oldw,oldh);ringGradient=new SweepGradient(w/2f,h/2f,new int[]{AMBER,LILAC,AMBER},null);liveGradient=new SweepGradient(w/2f,h/2f,new int[]{0xffffbf79,0xffff814f,0xffd5aef5,0xffa778f4,0xffff86af,0xffffbf79},null);halo=new RadialGradient(w/2f,h/2f,Math.max(1f,Math.min(w,h)*.48f),new int[]{0xff21182c,0xff27172d,0xff14111c},new float[]{0f,.72f,1f},Shader.TileMode.CLAMP);}
    @Override protected void onDraw(Canvas c){
        float w=getWidth(),h=getHeight(),size=Math.min(w,h),cx=w/2f,cy=h/2f;if(size<=0)return;
        boolean real=LivingCaptureOrbState.willPulse(observed,active,uncertain,foreground,true),paused=!uncertain&&observed.startsWith("Paused · microphone off\n");
        paint.setShader(halo);paint.setStyle(Paint.Style.FILL);paint.setColor(0xff251b32);c.drawCircle(cx,cy,size*.48f,paint);paint.setShader(null);
        paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(size*(real&&centreReserved?.008f:.012f));paint.setColor(real&&centreReserved?0x8059445f:0xff59445f);c.drawCircle(cx,cy,size*.455f,paint);
        paint.setStrokeWidth(size*(centreReserved?.009f:.025f));paint.setShader(real&&centreReserved?liveGradient:ringGradient);if(centreReserved)paint.setAlpha(real?90:100);c.drawCircle(cx,cy,size*(.37f+(real?.025f*motion:0f)),paint);paint.setShader(null);paint.setAlpha(255);
        paint.setStrokeWidth(size*.009f);paint.setColor(0xff796182);c.drawCircle(cx,cy,size*.29f,paint);
        // Fixed decorative starburst lobes, never audio amplitude or a simulated waveform.
        // Live geometry is determined solely by index and the existing decorative pulse.
        if(centreReserved){
            paint.setStrokeCap(Paint.Cap.ROUND);
            if(real){
                paint.setShader(liveGradient);
                for(int layer=0;layer<3;layer++){
                    paint.setAlpha(layer==0?20+(int)(motion*16):layer==1?46+(int)(motion*28):245);
                    paint.setStrokeWidth(size*(layer==0?.044f:layer==1?.023f:.010f));
                    for(int i=0;i<COS.length;i++){
                        float inner=size*.289f,outer=size*LivingRingDecoration.outerFraction(i,motion);
                        c.drawLine(cx+COS[i]*inner,cy+SIN[i]*inner,cx+COS[i]*outer,cy+SIN[i]*outer,paint);
                    }
                }
                paint.setAlpha(255);
            }else{
                // Paused, uncertain and non-live phases have a neutral static pattern.
                paint.setColor(0xff8c789c);paint.setStrokeWidth(size*.009f);
                float inner=size*.31f,outer=size*.39f;
                for(int i=0;i<COS.length;i++)c.drawLine(cx+COS[i]*inner,cy+SIN[i]*inner,cx+COS[i]*outer,cy+SIN[i]*outer,paint);
            }
            paint.setShader(null);
        }
        paint.setStyle(Paint.Style.FILL);paint.setColor(DARK);c.drawCircle(cx,cy,size*.265f,paint);
        if(centreReserved)return;
        // Only confirmed actual recording has a warm live dot; paused/unknown/idle are static.
        paint.setColor(real?AMBER:paused?LILAC:uncertain?MUTED:LILAC);c.drawCircle(cx,cy-size*.035f,size*.12f,paint);
        paint.setColor(DARK);if(paused){c.drawRoundRect(cx-size*.055f,cy-size*.085f,cx-size*.017f,cy+size*.015f,size*.01f,size*.01f,paint);c.drawRoundRect(cx+size*.017f,cy-size*.085f,cx+size*.055f,cy+size*.015f,size*.01f,size*.01f,paint);}else{c.drawCircle(cx,cy-size*.035f,size*.065f,paint);}
        paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(size*.014f);paint.setColor(real?AMBER:0xff756180);arc.set(cx-size*.173f,cy-size*.173f,cx+size*.173f,cy+size*.173f);c.drawArc(arc,18f,144f,false,paint);paint.setStyle(Paint.Style.FILL);
    }
}
