package com.inpersonmeetkit.app;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
import java.util.List;

/** Non-exported one-ticket provider. Never grants access to canonical media. */
public final class CanonicalPhotoProvider extends ContentProvider {
    private static Uri current;
    private static File stage;
    static synchronized void register(Uri exact,File f)throws IOException{
        if(current!=null||!CanonicalPhotoStaging.safe(f)||!f.isFile()||f.length()!=0)throw new IOException("camera_grant_unavailable");
        current=exact;stage=f;
    }
    static synchronized void clear(Uri exact){if(exact.equals(current)){current=null;stage=null;}}
    private static synchronized File file(Uri uri)throws FileNotFoundException{
        try{if(current==null||!current.equals(uri)||!CanonicalPhotoStaging.safe(stage)||!stage.isFile())throw new IOException();return stage;}
        catch(Exception e){throw new FileNotFoundException();}
    }
    @Override public boolean onCreate(){return true;}
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!("w".equals(mode)||"wt".equals(mode)||"rw".equals(mode)||"rwt".equals(mode)||"r".equals(mode)))throw new FileNotFoundException();
        synchronized(CanonicalPhotoProvider.class){return ParcelFileDescriptor.open(file(uri),ParcelFileDescriptor.parseMode(mode));}
    }
    @Override public String getType(Uri uri){return "image/jpeg";}
    @Override public Cursor query(Uri uri,String[] projection,String selection,String[] args,String order){
        try{File f=file(uri);String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;
            MatrixCursor cur=new MatrixCursor(cols);Object[] vals=new Object[cols.length];for(int i=0;i<cols.length;i++)vals[i]=cols[i].equals(OpenableColumns.DISPLAY_NAME)?"meeting-photo.jpg":cols[i].equals(OpenableColumns.SIZE)?f.length():null;cur.addRow(vals);return cur;
        }catch(Exception e){return null;}
    }
    @Override public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    @Override public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
    @Override public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
}
