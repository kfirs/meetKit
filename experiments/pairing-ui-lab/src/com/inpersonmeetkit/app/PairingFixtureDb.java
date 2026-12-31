package com.inpersonmeetkit.app;

import android.content.Context;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.io.*;
import java.util.Arrays;
import java.nio.file.*;

/** Test-only private one-row-per-bound-state transaction journal. No real
 * meeting paths, provider keys, app database or migration. */
final class PairingFixtureDb implements PairingFixtureBinding.Data {
    static final String PACKAGE="com.inpersonmeetkit.app.pairinglab";
    static final int ID=0x4d4d504c;
    static final String DDL="CREATE TABLE fixture_state (k TEXT PRIMARY KEY NOT NULL, payload BLOB NOT NULL CHECK(length(payload) BETWEEN 1 AND 131072))";
    private final Context app;private final Path path,dir;
    PairingFixtureDb(Context c)throws Exception{
        app=c.getApplicationContext();admit(app);
        dir=app.getNoBackupFilesDir().getCanonicalFile().toPath();path=dir.resolve("synthetic-pairing-lab-v1.sqlite");safe();
    }
    static void admit(Context app)throws IOException{
        if(!PACKAGE.equals(app.getPackageName())||(app.getApplicationInfo().flags&android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE)==0||
                android.os.Build.VERSION.SDK_INT<29)throw new IOException("fixture_identity");
        try{
            String[] permissions=app.getPackageManager().getPackageInfo(PACKAGE,android.content.pm.PackageManager.GET_PERMISSIONS).requestedPermissions;
            if(permissions!=null&&permissions.length!=0)throw new IOException("fixture_permissions");
        }catch(android.content.pm.PackageManager.NameNotFoundException e){throw new IOException("fixture_identity");}
    }
    private void safe()throws Exception{
        admit(app);if(!Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS))throw new IOException();
        for(Path p=dir;p!=null;p=p.getParent())if(Files.isSymbolicLink(p))throw new IOException();
        for(String suffix:new String[]{"","-journal","-shm","-wal"}){
            Path p=dir.resolve(path.getFileName()+suffix);if(Files.isSymbolicLink(p)||(Files.exists(p,LinkOption.NOFOLLOW_LINKS)&&!Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)))throw new IOException();
        }
    }
    private static void key(String k)throws IOException{
        if(!Arrays.asList("owner","remote_slot","remote_receipt","remote_result","intent","receipt","result").contains(k))throw new IOException();
    }
    private static int integer(SQLiteDatabase db,String sql)throws Exception{try(Cursor c=db.rawQuery(sql,null)){if(!c.moveToFirst()||c.getType(0)!=Cursor.FIELD_TYPE_INTEGER)throw new IOException();int v=c.getInt(0);if(c.moveToNext())throw new IOException();return v;}}
    private static String string(SQLiteDatabase db,String sql)throws Exception{try(Cursor c=db.rawQuery(sql,null)){if(!c.moveToFirst()||c.getType(0)!=Cursor.FIELD_TYPE_STRING)throw new IOException();String v=c.getString(0);if(c.moveToNext())throw new IOException();return v;}}
    private static void verify(SQLiteDatabase db)throws Exception{
        if(integer(db,"PRAGMA application_id")!=ID||integer(db,"PRAGMA user_version")!=1||integer(db,"PRAGMA synchronous")!=2||
            !"delete".equalsIgnoreCase(string(db,"PRAGMA journal_mode"))||
            !DDL.equals(string(db,"SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"))||
            !"ok".equals(string(db,"PRAGMA quick_check")))throw new IOException("fixture_database_hold");
    }
    private SQLiteDatabase open()throws Exception{
        safe();boolean fresh=!Files.exists(path,LinkOption.NOFOLLOW_LINKS);
        if(fresh){for(String suffix:new String[]{"-journal","-wal","-shm"})if(Files.exists(dir.resolve(path.getFileName()+suffix),LinkOption.NOFOLLOW_LINKS))throw new IOException();Files.createFile(path);AndroidSelectedTranscriptDirectorySync.sync(dir);}
        SQLiteDatabase db=SQLiteDatabase.openDatabase(path.toString(),null,SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS,ignored->{});
        try{
            db.disableWriteAheadLogging();if(!"delete".equalsIgnoreCase(string(db,"PRAGMA journal_mode=DELETE")))throw new IOException();
            db.execSQL("PRAGMA synchronous=FULL");
            if(fresh){db.beginTransaction();try{if(integer(db,"PRAGMA application_id")!=0||integer(db,"PRAGMA user_version")!=0||integer(db,"SELECT count(*) FROM sqlite_master")!=0)throw new IOException();
                db.execSQL(DDL);db.execSQL("PRAGMA application_id="+ID);db.setVersion(1);db.setTransactionSuccessful();}finally{db.endTransaction();}AndroidSelectedTranscriptDirectorySync.sync(dir);}
            verify(db);return db;
        }catch(Exception e){db.close();throw e;}
    }
    private static byte[] row(SQLiteDatabase db,String k)throws Exception{
        try(Cursor r=db.rawQuery("SELECT length(payload),payload FROM fixture_state WHERE k=?",new String[]{k})){
            if(!r.moveToFirst())return null;if(r.getType(0)!=Cursor.FIELD_TYPE_INTEGER||r.getType(1)!=Cursor.FIELD_TYPE_BLOB)throw new IOException();
            int n=r.getInt(0);if(n<1||n>131072)throw new IOException();byte[] b=r.getBlob(1);if(b.length!=n||r.moveToNext())throw new IOException();return b;}
    }
    public synchronized byte[] read(String k)throws Exception{key(k);try(SQLiteDatabase db=open()){return row(db,k);}}
    public synchronized boolean cas(String k,byte[] old,byte[] next)throws Exception{
        key(k);if(next==null||next.length<1||next.length>131072)throw new IOException();
        if(old!=null&&!"owner".equals(k)&&!"remote_slot".equals(k))throw new IOException("fixture_immutable");
        try(SQLiteDatabase db=open()){
            db.beginTransaction();try{
                if(!Arrays.equals(old,row(db,k)))return false;
                ContentValues v=new ContentValues();v.put("k",k);v.put("payload",next);
                if(old==null){if(db.insertOrThrow("fixture_state",null,v)<0)throw new IOException();}
                else if(db.update("fixture_state",v,"k=?",new String[]{k})!=1)throw new IOException();
                db.setTransactionSuccessful();return true;
            }finally{db.endTransaction();}
        }
    }
}
