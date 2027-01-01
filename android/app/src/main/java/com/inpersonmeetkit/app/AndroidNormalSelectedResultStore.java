package com.inpersonmeetkit.app;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.os.Build;
import android.os.Looper;
import android.os.Process;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Unregistered normal-package adapter. The independently qualified host has
 * already opened and verified its private DB/owner/route lease. This class
 * cannot create, migrate, open a filename, or reuse the journey-test store. */
final class AndroidNormalSelectedResultStore {
    static final String PACKAGE="com.meetmekit.app",FILE="normal-selected-results-v1.sqlite";
    static final long MAX_DB=128L*1024*1024;
    interface Preopened extends NormalSelectedResultStore.Lease {
        /** Exact stable already-open native DB, owned by this exclusive lease.
         * Must independently attest connection/file identity and owner scope;
         * Android public SQLite path alone cannot prove underlying FD identity. */
        SQLiteDatabase database();
    }
    private static void need(boolean ok)throws IOException{if(!ok)throw new IOException("normal_selected_android_store_held");}
    private static final class Driver implements NormalSelectedResultStore.Driver {
        final Preopened lease;final SQLiteDatabase db;final File dir,file;final StructStat original;
        Driver(Context context,Preopened lease)throws Exception{
            need(Build.VERSION.SDK_INT>=29&&Looper.myLooper()!=Looper.getMainLooper()&&context!=null&&PACKAGE.equals(context.getPackageName())&&lease!=null);
            this.lease=lease;db=lease.database();
            dir=context.getApplicationContext().getNoBackupFilesDir().getCanonicalFile();need(dir.isDirectory());
            file=new File(dir,FILE);need(file.getCanonicalFile().equals(file)&&file.isFile()&&!Files.isSymbolicLink(file.toPath()));
            original=Os.lstat(file.getPath());guard();
        }
        private void guard()throws Exception{
            need(Looper.myLooper()!=Looper.getMainLooper()&&db!=null&&db==lease.database()&&db.isOpen()&&!db.isReadOnly()&&file.getPath().equals(db.getPath()));
            need(dir.equals(dir.getCanonicalFile())&&dir.isDirectory()&&!Files.isSymbolicLink(dir.toPath()));
            for(File p=dir;p!=null;p=p.getParentFile())need(!Files.isSymbolicLink(p.toPath()));
            StructStat d=Os.lstat(dir.getPath());need(OsConstants.S_ISDIR(d.st_mode)&&d.st_uid==Process.myUid()&&(d.st_mode&0077)==0);
            StructStat f=privateFile(file);
            need(f.st_dev==original.st_dev&&f.st_ino==original.st_ino);
            for(String suffix:new String[]{"-journal","-wal","-shm"}){
                File side=new File(dir,FILE+suffix);
                if(Files.exists(side.toPath(),LinkOption.NOFOLLOW_LINKS)){need("-journal".equals(suffix));privateFile(side);}
            }
        }
        private StructStat privateFile(File f)throws Exception{
            need(f.getParentFile().equals(dir)&&f.getCanonicalFile().equals(f)&&!Files.isSymbolicLink(f.toPath()));
            StructStat st=Os.lstat(f.getPath());need(OsConstants.S_ISREG(st.st_mode)&&st.st_uid==Process.myUid()&&st.st_nlink==1&&(st.st_mode&0077)==0&&st.st_size>=0&&st.st_size<=MAX_DB);return st;
        }
        @Override public void begin()throws Exception{guard();need(!db.inTransaction());db.beginTransaction();}
        @Override public void finish(boolean commit)throws Exception{
            need(db!=null&&db.inTransaction());try{if(commit){guard();db.setTransactionSuccessful();}}finally{db.endTransaction();}
            guard();
        }
        @Override public int exec(String sql,Object... args)throws Exception{
            guard();need(db.inTransaction());db.execSQL(sql,args);
            try(Cursor c=db.rawQuery("SELECT changes()",null)){need(c.moveToFirst()&&c.getType(0)==Cursor.FIELD_TYPE_INTEGER);int n=c.getInt(0);need(!c.moveToNext());return n;}
        }
        @Override public List<Object[]> query(String sql,int max,Object... args)throws Exception{
            guard();need(max>0&&max<=NormalSelectedResultSchema.MAX_ROWS+1);String[] values=new String[args.length];
            for(int i=0;i<args.length;i++){need(args[i] instanceof String||args[i] instanceof Integer||args[i] instanceof Long);values[i]=args[i].toString();}
            List<Object[]> rows=new ArrayList<>();
            try(Cursor c=db.rawQuery(sql,values)){
                while(c.moveToNext()){
                    need(rows.size()<max&&c.getColumnCount()>0&&c.getColumnCount()<=8);Object[] row=new Object[c.getColumnCount()];
                    for(int i=0;i<row.length;i++)switch(c.getType(i)){
                        case Cursor.FIELD_TYPE_NULL:break;
                        case Cursor.FIELD_TYPE_INTEGER:row[i]=c.getLong(i);break;
                        case Cursor.FIELD_TYPE_STRING:{String s=c.getString(i);need(s!=null&&s.length()<=4096);row[i]=s;break;}
                        case Cursor.FIELD_TYPE_BLOB:{byte[] b=c.getBlob(i);need(b!=null&&b.length<=MAX_RESULT);row[i]=b;break;}
                        default:throw new IOException("normal_selected_android_store_held");
                    }
                    rows.add(row);
                }
            }
            return rows;
        }
        @Override public void close(){/* native database belongs exclusively to the qualified lease */}
    }
    static NormalSelectedResultStore selected(Context context,Preopened lease,NormalSelectedResultStore.Scope scope,NormalSelectedResultStore.LocalFence fence,Selection selected,Connection recipient)throws Exception{
        boolean transferred=false;
        try{Driver driver=new Driver(context,lease);need(scope!=null&&lease.current(scope));NormalSelectedResultStore store=new NormalSelectedResultStore(driver,lease,scope,fence,selected,recipient);transferred=true;return store;}
        finally{if(!transferred&&lease!=null)lease.close();}
    }
    static NormalSelectedResultStore.Withdrawal withdrawal(Context context,Preopened lease,NormalSelectedResultStore.WithdrawalTicket ticket)throws Exception{
        boolean transferred=false;
        try{Driver driver=new Driver(context,lease);need(ticket!=null&&lease.current(ticket.scope));transferred=true;return NormalSelectedResultStore.Withdrawal.open(driver,lease,ticket);}
        finally{if(!transferred&&lease!=null)lease.close();}
    }
}
