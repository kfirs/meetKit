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
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Unregistered Android private model *metadata* store; no model files,
 * no native runtime, no new owner/release authority, no startup DDL. */
final class AndroidVoiceModelRegistryStore implements Journal,Fence,AutoCloseable {
    private static final long MAX_DB=16L*1024*1024;
    private final Path dir,path;
    private final Scope scope;
    private final VoiceModelSqliteCore.Host owner;
    private SQLiteDatabase db;
    private VoiceModelSqliteCore core;
    private long dev,ino;
    AndroidVoiceModelRegistryStore(Context context,Scope s,VoiceModelSqliteCore.Host host)throws Exception{
        need(Build.VERSION.SDK_INT>=29&&context!=null&&s!=null&&host!=null,"registry_android_scope");
        scope=s;owner=host;
        dir=context.getApplicationContext().getNoBackupFilesDir().getCanonicalFile().toPath();
        path=dir.resolve("voice-model-registry-v1-"+s.digest+".sqlite");safe();
    }
    private static boolean exists(Path p)throws IOException{
        try{Files.readAttributes(p,java.nio.file.attribute.BasicFileAttributes.class,LinkOption.NOFOLLOW_LINKS);return true;}
        catch(NoSuchFileException absent){return false;}
    }
    private void safe()throws Exception{
        need(dir.isAbsolute()&&dir.equals(dir.normalize())&&Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS)&&dir.toFile().getCanonicalFile().equals(dir.toFile()),"registry_android_directory");
        for(Path p=dir;p!=null;p=p.getParent())need(!Files.isSymbolicLink(p),"registry_android_link");
        StructStat d=Os.lstat(dir.toString());need(OsConstants.S_ISDIR(d.st_mode)&&d.st_uid==Process.myUid(),"registry_android_owner");
        for(String suffix:new String[]{"","-journal","-wal","-shm"}){
            Path p=dir.resolve(path.getFileName().toString()+suffix);
            if(!exists(p)){if(suffix.isEmpty())need(ino==0,"registry_android_missing");continue;}
            need(!"-wal".equals(suffix)&&!"-shm".equals(suffix)&&!Files.isSymbolicLink(p)&&p.toFile().getCanonicalFile().equals(p.toFile()),"registry_android_mode");
            StructStat st=Os.lstat(p.toString());need(OsConstants.S_ISREG(st.st_mode)&&st.st_uid==Process.myUid()&&st.st_nlink==1&&st.st_size>=0&&st.st_size<=MAX_DB,"registry_android_file");
            if(suffix.isEmpty()&&ino!=0)need(st.st_dev==dev&&st.st_ino==ino,"registry_android_replaced");
        }
    }
    /** Explicit owner provisioning or existing-only reopen. Outer trusted host
     * must ensure creation is approved and scope count/disk budget bounded. */
    synchronized void open(boolean explicitlyCreateNew)throws Exception{
        need(Build.VERSION.SDK_INT>=29&&db==null&&core==null,"registry_android_open");
        Thread caller=Thread.currentThread();boolean[] invoked={false},accepting={true};
        try{owner.withOwner(scope,()->{
            need(Thread.currentThread()==caller&&accepting[0]&&!invoked[0],"registry_android_owner_fence");invoked[0]=true;
            owner.current(scope);safe();boolean fresh=!exists(path);need(fresh==explicitlyCreateNew,"registry_android_creation");
            if(fresh){
                need(!exists(dir.resolve(path.getFileName().toString()+"-journal")),"registry_android_orphan");
                Files.createFile(path);AndroidSelectedTranscriptDirectorySync.sync(dir);
            }else{
                byte[] header=new byte[100];long size=Files.size(path);
                try(DataInputStream in=new DataInputStream(Files.newInputStream(path,LinkOption.NOFOLLOW_LINKS))){in.readFully(header);}
                LocalHebrewPilotSqliteCore.requireRollbackHeader(header,size);safe();need(Files.size(path)==size,"registry_android_header");
            }
            StructStat file=Os.lstat(path.toString());dev=file.st_dev;ino=file.st_ino;need(ino!=0,"registry_android_inode");safe();
            try{
                db=openRollback(path.toFile());safe();db.setForeignKeyConstraintsEnabled(true);
                VoiceModelSqliteCore candidate=new VoiceModelSqliteCore(new Driver(),scope,owner);
                // The actual trusted owner host must support synchronous same-thread
                // reentry for provisioning while core transactions remain nonnested.
                if(fresh)candidate.initializeNew();candidate.verifyExisting();owner.current(scope);safe();core=candidate;return null;
            }catch(Exception|LinkageError failure){close();throw failure;}
        });
        need(invoked[0]&&core!=null,"registry_android_held");
        }catch(Exception|LinkageError failure){close();throw failure;}finally{accepting[0]=false;}
    }
    @android.annotation.TargetApi(29)
    private static SQLiteDatabase openRollback(File file)throws IOException{
        need(Build.VERSION.SDK_INT>=29,"registry_android_api");
        SQLiteDatabase.OpenParams.Builder b=new SQLiteDatabase.OpenParams.Builder()
            .setOpenFlags(SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS).setErrorHandler(ignored->{});
        if(Build.VERSION.SDK_INT>=33)b.setJournalMode(SQLiteDatabase.JOURNAL_MODE_DELETE).setSynchronousMode(SQLiteDatabase.SYNC_MODE_FULL);
        else legacyModes(b);
        return SQLiteDatabase.openDatabase(file,b.build());
    }
    @android.annotation.TargetApi(29)
    @android.annotation.SuppressLint("WrongConstant")
    private static void legacyModes(SQLiteDatabase.OpenParams.Builder b)throws IOException{
        need(Build.VERSION.SDK_INT>=29&&Build.VERSION.SDK_INT<33,"registry_android_api");
        b.setJournalMode("DELETE").setSynchronousMode("FULL");
    }
    private final class Driver implements VoiceModelSqliteCore.Driver{
        boolean dirty;
        @Override public void begin()throws Exception{safe();need(db!=null&&db.isOpen()&&!db.inTransaction(),"registry_android_tx");dirty=false;db.beginTransaction();}
        @Override public void finish(boolean commit)throws Exception{
            boolean successful=false;
            try{if(commit){safe();db.setTransactionSuccessful();successful=true;}}finally{db.endTransaction();}
            if(successful&&dirty)AndroidSelectedTranscriptDirectorySync.sync(dir);safe();dirty=false;
        }
        @Override public int exec(String sql,Object... args)throws Exception{
            need(db!=null&&db.isOpen()&&db.inTransaction(),"registry_android_tx");dirty=true;db.execSQL(sql,args);
            try(Cursor c=db.rawQuery("SELECT changes()",null)){need(c.moveToFirst()&&c.getType(0)==Cursor.FIELD_TYPE_INTEGER,"registry_android_changes");int n=c.getInt(0);need(!c.moveToNext(),"registry_android_changes");return n;}
        }
        @Override public List<Object[]> query(String sql,int max,Object... args)throws Exception{
            need(db!=null&&db.isOpen()&&max>0&&max<=VoiceModelSqliteCore.MAX_EVENTS+1,"registry_android_query");
            String[] bind=new String[args.length];for(int i=0;i<args.length;i++){need(args[i] instanceof String||args[i] instanceof Integer||args[i] instanceof Long,"registry_android_bind");bind[i]=args[i].toString();}
            List<Object[]> out=new ArrayList<>();
            try(Cursor c=db.rawQuery(sql,bind)){
                while(c.moveToNext()){
                    need(out.size()<max&&c.getColumnCount()>0&&c.getColumnCount()<=5,"registry_android_rows");Object[] row=new Object[c.getColumnCount()];
                    for(int i=0;i<row.length;i++)switch(c.getType(i)){
                        case Cursor.FIELD_TYPE_INTEGER:row[i]=c.getLong(i);break;
                        case Cursor.FIELD_TYPE_STRING:{String s=c.getString(i);need(s!=null&&s.length()<=4096,"registry_android_text");row[i]=s;break;}
                        case Cursor.FIELD_TYPE_BLOB:{byte[] b=c.getBlob(i);need(b!=null&&b.length<=VoiceModelRegistryMetadata.MAX_DESCRIPTOR,"registry_android_blob");row[i]=b;break;}
                        case Cursor.FIELD_TYPE_NULL:row[i]=null;break;
                        default:throw new IOException("registry_android_type");
                    }out.add(row);
                }
            }return out;
        }
    }
    private VoiceModelSqliteCore current()throws Exception{safe();need(core!=null&&db!=null&&db.isOpen(),"registry_android_closed");return core;}
    @Override public synchronized <T>T within(Scope s,Work<T> action)throws Exception{return current().within(s,action);}
    @Override public synchronized State read(Scope s)throws Exception{return current().read(s);}
    @Override public synchronized boolean compareAndSet(Scope s,State old,State next)throws Exception{return current().compareAndSet(s,old,next);}
    synchronized Installed recordInstalled(Scope s,Descriptor d,VoiceModelReleaseApproval.Approval a,String install)throws Exception{return current().recordInstalled(s,d,a,install);}
    synchronized Descriptor descriptor(Scope s,Installed i)throws Exception{return current().descriptor(s,i);}
    synchronized VoiceModelReleaseApproval.Approval approval(Scope s,Installed i)throws Exception{return current().approval(s,i);}
    @Override public synchronized void close(){core=null;try{if(db!=null)db.close();}finally{db=null;dev=0;ino=0;}}
}
