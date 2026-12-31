package com.inpersonmeetkit.app;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.Build;
import android.os.Process;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Unregistered private SQLite adapter. Construction does not create/open a
 * database or activate a pilot. Trusted product identity/owner/epoch, gesture,
 * pack, idle and original recorder proof remain externally injected.
 * Never use test identity, package string or debuggable as a trust provider. */
final class AndroidLocalHebrewPilotSqliteStore implements Authority,Journal,ProductLocalAudioWitness.Store,AutoCloseable {
    private static final long MAX_DB_BYTES=16L*1024*1024;
    private final Path dir,path;
    private final Identity bound;
    private final LocalHebrewPilotSqliteCore.Evidence evidence;
    private SQLiteDatabase db;
    private LocalHebrewPilotSqliteCore core;
    AndroidLocalHebrewPilotSqliteStore(Context context,Identity expected,LocalHebrewPilotSqliteCore.Evidence evidence)throws Exception{
        need(Build.VERSION.SDK_INT>=29&&context!=null&&expected!=null&&evidence!=null);
        this.bound=expected;this.evidence=evidence;
        File base=context.getApplicationContext().getNoBackupFilesDir();
        dir=base.getCanonicalFile().toPath();path=dir.resolve("local-hebrew-pilot-authority-v1.sqlite");
        need(context.getPackageName().equals(expected.packageName));
        // The package match is a scope check only; injected producer must
        // independently verify artifact/signer and current local owner.
        safeDirectory();
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("local_pilot_android_store_held");}
    private static boolean exists(Path p)throws IOException{
        try{Files.readAttributes(p,java.nio.file.attribute.BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);return true;}
        catch(NoSuchFileException absent){return false;}
    }
    private void safeDirectory()throws Exception{
        need(dir.isAbsolute()&&dir.equals(dir.normalize())&&dir.toFile().getCanonicalFile().equals(dir.toFile())&&Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS));
        for(Path p=dir;p!=null;p=p.getParent())need(!Files.isSymbolicLink(p));
        StructStat owner=Os.lstat(dir.toString());need(OsConstants.S_ISDIR(owner.st_mode)&&owner.st_uid==Process.myUid());
        for(String suffix:new String[]{"","-journal","-wal","-shm"}){
            Path p=dir.resolve(path.getFileName().toString()+suffix);
            if(exists(p)){
                need(!Files.isSymbolicLink(p)&&p.toFile().getCanonicalFile().equals(p.toFile()));
                StructStat s=Os.lstat(p.toString());
                need(OsConstants.S_ISREG(s.st_mode)&&s.st_uid==Process.myUid()&&s.st_nlink==1&&s.st_size>=0&&s.st_size<=MAX_DB_BYTES);
                // Dedicated DELETE journal store; never silently consume a
                // prior WAL or shm. Native SQLite rollback journal recovery
                // remains allowed only within this private exact scope.
                need(!"-wal".equals(suffix)&&!"-shm".equals(suffix));
            }
        }
    }
    /** Explicit future trusted owner provisioning, not startup DDL. A missing
     * DB cannot be recreated by ordinary reopen, and existing wrong schema
     * never migrates/deletes/reinitializes automatically. */
    synchronized void open(boolean explicitlyCreateNew)throws Exception{
        // Explicit guard before any private-file initialization or native open.
        if(Build.VERSION.SDK_INT<29)throw new IOException("local_pilot_android_store_held");
        need(db==null&&core==null);safeDirectory();
        boolean fresh=!exists(path);
        need(fresh==explicitlyCreateNew);
        if(fresh){
            LocalHebrewPilotAuthorization.Environment e=evidence.current();
            need(e!=null&&bound.same(e.identity)&&e.idle&&!exists(dir.resolve(path.getFileName().toString()+"-journal")));
            Files.createFile(path);safeDirectory();AndroidSelectedTranscriptDirectorySync.sync(dir);
        }else{
            // Check on-disk rollback header BEFORE native open or mode setup;
            // do not convert an unexpected persistent WAL database, even if
            // there are currently no WAL/SHM sidecars.
            byte[] header=new byte[100];long size=Files.size(path);
            try(DataInputStream in=new DataInputStream(Files.newInputStream(path,LinkOption.NOFOLLOW_LINKS))){in.readFully(header);}
            LocalHebrewPilotSqliteCore.requireRollbackHeader(header,size);safeDirectory();need(Files.size(path)==size);
        }
        // Explicit DELETE/FULL avoids Android compatibility-WAL selection;
        // existing file was first proved rollback-format. No CREATE flag,
        // fallback mode change, destructive default corruption handler.
        db=openExactRollback(path.toFile());
        try{
            safeDirectory();db.setForeignKeyConstraintsEnabled(true);
            if(!"delete".equalsIgnoreCase(textPragma("PRAGMA journal_mode")))throw new IOException("local_pilot_android_store_held");
            LocalHebrewPilotSqliteCore candidate=new LocalHebrewPilotSqliteCore(new Driver(),evidence,bound);
            if(fresh)candidate.initializeNew();candidate.verifyExisting();safeDirectory();
            core=candidate;
        }catch(Exception|LinkageError failure){close();throw failure;}
    }
    /** Only reached after the explicit API29 and rollback-header guards. */
    @android.annotation.TargetApi(29)
    private static SQLiteDatabase openExactRollback(File file)throws IOException{
        if(Build.VERSION.SDK_INT<29)throw new IOException("local_pilot_android_store_held");
        SQLiteDatabase.OpenParams.Builder builder=new SQLiteDatabase.OpenParams.Builder()
            .setOpenFlags(SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS)
            .setErrorHandler(ignored->{});
        if(Build.VERSION.SDK_INT>=33){
            builder.setJournalMode(SQLiteDatabase.JOURNAL_MODE_DELETE).setSynchronousMode(SQLiteDatabase.SYNC_MODE_FULL);
        }else setLegacyRollbackModes(builder);
        return SQLiteDatabase.openDatabase(file,builder.build());
    }
    /** API28 setters accepted these exact SQLite strings before the public
     * mode constants were added in API33. No fallback to device defaults. */
    @android.annotation.TargetApi(29)
    @android.annotation.SuppressLint("WrongConstant") // API29–32 exact documented string values only.
    private static void setLegacyRollbackModes(SQLiteDatabase.OpenParams.Builder builder)throws IOException{
        if(Build.VERSION.SDK_INT<29||Build.VERSION.SDK_INT>=33)throw new IOException("local_pilot_android_store_held");
        builder.setJournalMode("DELETE").setSynchronousMode("FULL");
    }
    private String textPragma(String sql)throws Exception{
        try(Cursor c=db.rawQuery(sql,null)){need(c.moveToFirst()&&c.getType(0)==Cursor.FIELD_TYPE_STRING);String s=c.getString(0);need(!c.moveToNext());return s;}
    }
    private final class Driver implements LocalHebrewPilotSqliteCore.Driver {
        private boolean dirty;
        @Override public void begin()throws Exception{safeDirectory();need(db!=null&&db.isOpen()&&!db.inTransaction());dirty=false;db.beginTransaction();}
        @Override public void finish(boolean commit)throws Exception{
            boolean successful=false;
            try{if(commit){safeDirectory();db.setTransactionSuccessful();successful=true;}}
            finally{db.endTransaction();}
            if(successful&&dirty)AndroidSelectedTranscriptDirectorySync.sync(dir);
            safeDirectory();dirty=false;
        }
        @Override public int exec(String sql,Object... args)throws Exception{
            need(db!=null&&db.isOpen()&&db.inTransaction());dirty=true;db.execSQL(sql,args);
            try(Cursor c=db.rawQuery("SELECT changes()",null)){need(c.moveToFirst()&&c.getType(0)==Cursor.FIELD_TYPE_INTEGER);int n=c.getInt(0);need(!c.moveToNext());return n;}
        }
        @Override public List<Object[]> query(String sql,int max,Object... args)throws Exception{
            need(max>0&&max<=LocalHebrewPilotSqliteCore.MAX_EVENTS+1&&db!=null&&db.isOpen());
            String[] bind=new String[args.length];for(int i=0;i<args.length;i++){need(args[i] instanceof String||args[i] instanceof Integer||args[i] instanceof Long);bind[i]=args[i].toString();}
            List<Object[]> rows=new ArrayList<>();
            try(Cursor c=db.rawQuery(sql,bind)){
                while(c.moveToNext()){
                    need(rows.size()<max&&c.getColumnCount()>0&&c.getColumnCount()<=16);Object[] values=new Object[c.getColumnCount()];
                    for(int i=0;i<values.length;i++)switch(c.getType(i)){
                        case Cursor.FIELD_TYPE_INTEGER:values[i]=c.getLong(i);break;
                        case Cursor.FIELD_TYPE_STRING:{String s=c.getString(i);need(s!=null&&s.length()<=LocalHebrewPilotSqliteCore.MAX_PAYLOAD);values[i]=s;break;}
                        case Cursor.FIELD_TYPE_BLOB:{byte[] b=c.getBlob(i);need(b!=null&&b.length<=Math.max(LocalHebrewPilotSqliteCore.MAX_PAYLOAD,ProductLocalAudioWitness.MAX));values[i]=b;break;}
                        case Cursor.FIELD_TYPE_NULL:values[i]=null;break;
                        default:throw new IOException("local_pilot_android_store_held");
                    }
                    rows.add(values);
                }
            }return rows;
        }
    }
    private LocalHebrewPilotSqliteCore currentCore()throws Exception{safeDirectory();need(core!=null&&db!=null&&db.isOpen());return core;}
    synchronized <T>T withCurrentReadFence(State expected,ProductLocalAudioWitness packet,LocalHebrewPilotSqliteCore.Work<T> work)throws Exception{return currentCore().withCurrentReadFence(expected,packet,work);}
    synchronized LocalHebrewPilotSqliteCore.EpochStatus epochStatus()throws Exception{return currentCore().epochStatus();}
    @Override public synchronized Environment current()throws Exception{return currentCore().current();}
    @Override public synchronized boolean consumeCapture(Gesture g,Identity e,CaptureFence f)throws Exception{return currentCore().consumeCapture(g,e,f);}
    @Override public synchronized boolean currentOriginal(CaptureAdmission a)throws Exception{return currentCore().currentOriginal(a);}
    @Override public synchronized void publish(ProductLocalAudioWitness w)throws Exception{currentCore().publish(w);}
    @Override public synchronized ProductLocalAudioWitness readOriginal(String mid)throws Exception{return currentCore().readOriginal(mid);}
    @Override public synchronized boolean consume(Gesture g,Identity expected)throws Exception{return currentCore().consume(g,expected);}
    @Override public synchronized void retire(Identity previous)throws Exception{currentCore().retire(previous);}
    @Override public synchronized void holdUnknownPilot()throws Exception{currentCore().holdUnknownPilot();}
    @Override public synchronized Witness originalWitness(String meeting)throws Exception{return currentCore().originalWitness(meeting);}
    @Override public synchronized State read()throws Exception{return currentCore().read();}
    @Override public synchronized boolean compareAndSet(long revision,State next)throws Exception{return currentCore().compareAndSet(revision,next);}
    @Override public synchronized void close(){core=null;if(db!=null){db.close();db=null;}}
}
