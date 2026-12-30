package com.inpersonmeetkit.app;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;

/** Small decorative vector icons, never media-derived or interactive. */
final class MeetingGlyph extends Drawable {
    private final String kind;private final int pixels,color;private final Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
    MeetingGlyph(String kind,int pixels,int color){this.kind=kind;this.pixels=pixels;this.color=color;}
    @Override public int getIntrinsicWidth(){return pixels;}@Override public int getIntrinsicHeight(){return pixels;}
    @Override public void draw(Canvas canvas){Rect b=getBounds();if(b.isEmpty())return;int save=canvas.save();canvas.translate(b.left,b.top);canvas.scale(b.width()/24f,b.height()/24f);p.setColor(color);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(1.6f);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);
        switch(kind){
            case "capture":canvas.drawCircle(12,12,9,p);p.setStyle(Paint.Style.FILL);canvas.drawCircle(12,12,4,p);break;
            case "meetings":case "note":canvas.drawRoundRect(4,3,20,21,3,3,p);canvas.drawLine(8,8,16,8,p);canvas.drawLine(8,12,16,12,p);canvas.drawLine(8,16,14,16,p);break;
            case "settings":canvas.drawCircle(12,12,5,p);canvas.drawCircle(12,12,9,p);for(int i=0;i<8;i++){double a=i*Math.PI/4;canvas.drawLine(12+(float)Math.cos(a)*9,12+(float)Math.sin(a)*9,12+(float)Math.cos(a)*11,12+(float)Math.sin(a)*11,p);}break;
            case "photo":canvas.drawRoundRect(3,5,21,20,3,3,p);canvas.drawCircle(12,12,4,p);canvas.drawLine(7,5,9,3,p);canvas.drawLine(9,3,15,3,p);canvas.drawLine(15,3,17,5,p);break;
            case "audio":for(int i=0;i<5;i++){float h=(i==0||i==4)?3:i==2?8:6;canvas.drawLine(4+4*i,12-h,4+4*i,12+h,p);}break;
            case "highlight":canvas.drawCircle(12,12,8,p);canvas.drawLine(12,6,12,18,p);canvas.drawLine(6,12,18,12,p);break;
            default:canvas.drawCircle(12,12,7,p);
        }canvas.restoreToCount(save);}
    @Override public void setAlpha(int a){p.setAlpha(a);invalidateSelf();}@Override public void setColorFilter(ColorFilter f){p.setColorFilter(f);invalidateSelf();}@Override public int getOpacity(){return PixelFormat.TRANSLUCENT;}
}
