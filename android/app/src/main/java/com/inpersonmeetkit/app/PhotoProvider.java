package com.inpersonmeetkit.app;
import android.content.*;import android.database.*;import android.net.Uri;import android.os.ParcelFileDescriptor;import android.provider.OpenableColumns;import java.io.*;
public class PhotoProvider extends ContentProvider {
    @Override public boolean onCreate(){return true;}
    private File file(Uri uri)throws FileNotFoundException{
        try{java.util.List<String> p=uri.getPathSegments();if(p.size()!=2||!MeetingStore.validId(p.get(0))||!MeetingStore.validId(p.get(1))||!p.get(0).equals(MeetingStore.active(getContext()))||!MeetingStore.photoOpen(getContext(),p.get(0),p.get(1)))throw new Exception();
            File f=MeetingStore.asset(getContext(),p.get(0),p.get(1)+".jpg");if(!f.exists())throw new Exception();return f;
        }catch(Exception e){throw new FileNotFoundException();}
    }
    @Override public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!mode.equals("w")&&!mode.equals("rw")&&!mode.equals("wt")&&!mode.equals("rwt")&&!mode.equals("r"))throw new FileNotFoundException();
        return ParcelFileDescriptor.open(file(uri),ParcelFileDescriptor.parseMode(mode));
    }
    @Override public String getType(Uri uri){return "image/jpeg";}
    @Override public Cursor query(Uri uri,String[] projection,String selection,String[] args,String order){
        try{File f=file(uri);String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;MatrixCursor cur=new MatrixCursor(cols);Object[] vals=new Object[cols.length];for(int i=0;i<cols.length;i++)vals[i]=cols[i].equals(OpenableColumns.DISPLAY_NAME)?f.getName():cols[i].equals(OpenableColumns.SIZE)?f.length():null;cur.addRow(vals);return cur;}catch(Exception e){return null;}
    }
    @Override public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    @Override public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
    @Override public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
}
