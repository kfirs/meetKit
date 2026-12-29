package com.inpersonmeetkit.app;

import android.content.Context;
import android.graphics.*;
import android.os.SystemClock;
import android.view.View;

/** Decorative native drawing only; all meaningful labels/controls are native siblings. */
final class LivingMeetingDemoGraphics {
    private LivingMeetingDemoGraphics(){}
    static final class WaveRing extends View {
        private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float[] cos=new float[84],sin=new float[84],base=new float[84];
        private final int[] tone=new int[84];
        private final Shader halo=new RadialGradient(162,162,151,new int[]{0xff271c31,0xff2a2137,0xff442733,0x002b1e33},new float[]{0f,.45f,.72f,1f},Shader.TileMode.CLAMP);
        private final Shader outline=new SweepGradient(162,162,new int[]{0xffed9b79,0xffd6a4eb,0xfff8ba84,0xffed9b79},null);
        private boolean moving,paused;
        WaveRing(Context c){super(c);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
            for(int i=0;i<84;i++){double a=i*Math.PI*2/84;cos[i]=(float)Math.cos(a);sin[i]=(float)Math.sin(a);
                base[i]=(float)(13+15*(.5+.5*Math.sin(i*.39))*Math.abs(Math.cos(i*.12))+10*Math.abs(Math.sin(i*.89)));
                float t=(cos[i]+1)/2;tone[i]=Color.rgb(Math.round(255-39*t),Math.round(154+14*t),Math.round(86+158*t));}
        }
        void configure(boolean move,boolean isPaused){moving=move;paused=isPaused;invalidate();}
        @Override protected void onDraw(Canvas canvas){super.onDraw(canvas);float scale=Math.min(getWidth(),getHeight())/324f;canvas.save();canvas.translate((getWidth()-324f*scale)/2,(getHeight()-324f*scale)/2);canvas.scale(scale,scale);
            paint.setStyle(Paint.Style.FILL);paint.setShader(halo);paint.setAlpha(paused?120:255);canvas.drawCircle(162,162,151,paint);
            paint.setShader(null);paint.setColor(0xff191421);paint.setAlpha(255);canvas.drawCircle(162,162,99,paint);
            paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(1.3f);paint.setShader(outline);paint.setAlpha(paused?70:180);canvas.drawCircle(162,162,146,paint);
            paint.setShader(null);paint.setColor(0xff65516e);paint.setAlpha(200);canvas.drawCircle(162,162,99,paint);
            paint.setStrokeCap(Paint.Cap.ROUND);paint.setStrokeWidth(2.8f);
            double phase=moving?SystemClock.elapsedRealtime()/410d:0;
            for(int i=0;i<84;i++){float length=base[i]*(paused?.45f:moving?(float)(.88+.19*Math.sin(phase+i*.37)):1f);
                paint.setColor(tone[i]);paint.setAlpha(paused?95:230);
                canvas.drawLine(162+104*cos[i],162+104*sin[i],162+(104+length)*cos[i],162+(104+length)*sin[i],paint);}
            paint.setAlpha(255);paint.setStyle(Paint.Style.FILL);canvas.restore();
            if(moving&&isShown())postInvalidateDelayed(34);
        }
        @Override protected void onDetachedFromWindow(){moving=false;super.onDetachedFromWindow();}
    }
    static final class Whiteboard extends View {
        private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);private final Typeface handwriting=Typeface.create("sans-serif",Typeface.BOLD);
        Whiteboard(Context c){super(c);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);}
        @Override protected void onDraw(Canvas canvas){super.onDraw(canvas);float sx=getWidth()/500f,sy=getHeight()/252f;canvas.save();canvas.scale(sx,sy);
            p.setStyle(Paint.Style.FILL);p.setColor(0xffe7dfcb);canvas.drawRoundRect(2,2,498,250,18,18,p);
            p.setColor(0xfffcf6e6);canvas.drawRoundRect(11,11,489,240,14,14,p);
            p.setColor(0xff303e43);p.setTypeface(handwriting);p.setTextSize(25);canvas.drawText("PRODUCT FLOW",30,46,p);
            p.setColor(0xff5b796f);p.setTextSize(14);canvas.drawText("fictional workshop • sample image",30,66,p);
            boardCard(canvas,29,95,156,164,0xfff1c697,"SIGN-UP");boardCard(canvas,188,95,314,164,0xffdbb9ee,"ONBOARD");boardCard(canvas,347,95,473,164,0xffbddfc8,"ACTIVATE");
            p.setColor(0xff4e5654);p.setStrokeWidth(3);canvas.drawLine(158,130,186,130,p);canvas.drawLine(178,122,186,130,p);canvas.drawLine(178,138,186,130,p);canvas.drawLine(316,130,345,130,p);canvas.drawLine(337,122,345,130,p);canvas.drawLine(337,138,345,130,p);
            p.setColor(0xff7c4f42);p.setTextSize(19);canvas.drawText("Test the middle step first.",35,205,p);
            p.setColor(0xffc37353);p.setStrokeWidth(3);canvas.drawLine(204,213,355,213,p);canvas.restore();
        }
        private void boardCard(Canvas c,float x,float y,float r,float b,int color,String label){p.setColor(color);c.drawRoundRect(x,y,r,b,12,12,p);p.setColor(0xff303e43);p.setTextSize(15);p.setTypeface(handwriting);p.setTextAlign(Paint.Align.CENTER);c.drawText(label,(x+r)/2,(y+b)/2+5,p);p.setTextAlign(Paint.Align.LEFT);}
    }
    static final class Bridge extends View {
        private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);private final Path left=new Path(),right=new Path();
        Bridge(Context c){super(c);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);}
        @Override protected void onSizeChanged(int w,int h,int ow,int oh){left.reset();right.reset();left.moveTo(w*.22f,0);left.cubicTo(w*.22f,h*.6f,w*.5f,h*.35f,w*.5f,h);right.moveTo(w*.78f,0);right.cubicTo(w*.78f,h*.6f,w*.5f,h*.35f,w*.5f,h);p.setShader(new LinearGradient(0,0,w,h,new int[]{0xffffae70,0xffdca8f6},null,Shader.TileMode.CLAMP));}
        @Override protected void onDraw(Canvas c){p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(2*getResources().getDisplayMetrics().density);c.drawPath(left,p);c.drawPath(right,p);}
    }
}
