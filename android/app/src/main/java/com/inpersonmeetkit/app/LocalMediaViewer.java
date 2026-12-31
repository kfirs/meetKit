package com.inpersonmeetkit.app;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import java.io.File;
import java.io.IOException;

/** Worker-only, bounded private JPEG display. Caller must validate selected file ownership. */
final class LocalMediaViewer {
    private LocalMediaViewer(){}
    static Bitmap decodePhoto(File file)throws IOException{
        if(file==null||!file.isFile()||java.nio.file.Files.isSymbolicLink(file.toPath())||
                file.length()<=0||file.length()>CanonicalPhotoStaging.MAX_BYTES)throw new IOException("Photo unavailable");
        try{return decodeBounded(file);}catch(OutOfMemoryError memory){throw new IOException("Photo decode memory unavailable");}
    }
    private static Bitmap decodeBounded(File file)throws IOException{
        final long size=file.length();
        BitmapFactory.Options b=new BitmapFactory.Options();b.inJustDecodeBounds=true;
        BitmapFactory.decodeFile(file.getAbsolutePath(),b);
        if(!"image/jpeg".equals(b.outMimeType))throw new IOException("Invalid photo");
        BoundedPhotoJpeg.dimensions(b.outWidth,b.outHeight);
        final int sample;
        try{sample=LocalMediaPresentation.photoSample(b.outWidth,b.outHeight);}catch(IllegalArgumentException e){throw new IOException("Invalid photo dimensions");}
        ExifInterface info=new ExifInterface(file.getAbsolutePath()); // read only; never saveAttributes
        int orientation=info.getAttributeInt(ExifInterface.TAG_ORIENTATION,ExifInterface.ORIENTATION_NORMAL);
        BitmapFactory.Options opts=new BitmapFactory.Options();opts.inSampleSize=sample;opts.inPreferredConfig=Bitmap.Config.ARGB_8888;
        Bitmap raw=BitmapFactory.decodeFile(file.getAbsolutePath(),opts);
        if(raw==null)throw new IOException("Photo unavailable");
        try{
            if(file.length()!=size||raw.getWidth()>1024||raw.getHeight()>1024||raw.getAllocationByteCount()>4L*1024*1024)throw new IOException("Photo changed or too large");
            if(orientation<2||orientation>8){Bitmap out=raw;raw=null;return out;}
            Matrix m=new Matrix();m.setValues(LocalMediaPresentation.orientationMatrix(orientation));
            Bitmap out=Bitmap.createBitmap(raw,0,0,raw.getWidth(),raw.getHeight(),m,false);
            if(out==raw)raw=null;
            return out;
        }finally{if(raw!=null)raw.recycle();}
    }
}
