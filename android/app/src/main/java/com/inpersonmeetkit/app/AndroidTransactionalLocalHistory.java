package com.inpersonmeetkit.app;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.io.*;
import java.util.*;
import static com.inpersonmeetkit.app.TransactionalLocalHistory.*;

/** Unregistered actual Android SQLite driver, app-private file and explicit schema. */
final class AndroidTransactionalLocalHistory implements Driver {
    private final Context context;
    AndroidTransactionalLocalHistory(Context context){this.context=Objects.requireNonNull(context);}
    private File path()throws IOException {
        File root=context.getFilesDir().getCanonicalFile();
        File f=new File(root,"transactional-local-history-v1.sqlite");
        if(!f.getCanonicalFile().equals(f))throw new IOException("invalid_history_path");return f;
    }
    private static void require(boolean ok,String code)throws IOException{if(!ok)throw new IOException(code);}
    private static void schema(SQLiteDatabase db)throws IOException{
        require(db.getVersion()==VERSION,"unsupported_history_schema");
        Map<String,String> expected=new HashMap<>();expected.put("local_history_profile",PROFILE);expected.put("local_capture_metadata",META);
        expected.put("local_capture_journal",JOURNAL);expected.put("local_capture_visible_page",PAGE_INDEX);expected.put("local_capture_journal_proof",PROOF_INDEX);expected.put("local_capture_single_active",ACTIVE_INDEX);
        // Unknown tables/triggers are not accepted in this dedicated database.
        try(Cursor c=db.rawQuery("SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'",null)){
            while(c.moveToNext()){String name=c.getString(0);require(expected.containsKey(name)&&Objects.equals(expected.remove(name),c.getString(1)),"invalid_history_schema");}
        }
        require(expected.isEmpty(),"missing_history_schema");
    }
    public void provision()throws Exception{
        synchronized(MeetingStore.class){
            File file=path();boolean exists=file.isFile();require(!file.exists()||exists,"invalid_history_file");
            int flags=SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS|(exists?0:SQLiteDatabase.CREATE_IF_NECESSARY);
            try(SQLiteDatabase db=SQLiteDatabase.openDatabase(file.getPath(),null,flags)){
                db.setForeignKeyConstraintsEnabled(true);
                if(!exists){
                    db.beginTransaction();try{
                        for(String sql:SCHEMA)db.execSQL(sql);db.setVersion(VERSION);schema(db);db.setTransactionSuccessful();
                    }finally{db.endTransaction();}
                }else schema(db);
            }
        }
    }
    public <T>T transaction(boolean write,Work<T> work)throws Exception{
        synchronized(MeetingStore.class){
            File file=path();require(file.isFile(),"history_not_provisioned");
            // API26-compatible non-exclusive transaction. No read-side writes:
            // underlying connection is read/write merely to support a consistent
            // multi-query SQLite transaction; Tx explicitly fences all mutations.
            try(SQLiteDatabase db=SQLiteDatabase.openDatabase(file.getPath(),null,SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS)){
                db.setForeignKeyConstraintsEnabled(true);
                db.beginTransactionNonExclusive();
                try{
                    schema(db);
                    Tx tx=new Tx(){
                        public List<Row> query(String sql,List<String> args,int max)throws Exception{
                            require(sql.startsWith("SELECT ")&&max>0&&max<=21,"invalid_history_query");
                            List<Row> rows=new ArrayList<>();
                            try(Cursor c=db.rawQuery(sql,args.toArray(new String[0]))){
                                while(c.moveToNext()){
                                    require(rows.size()<max,"over_limit");final Map<String,Object> values=new HashMap<>();
                                    for(int k=0;k<c.getColumnCount();k++){
                                        int type=c.getType(k);require(type==Cursor.FIELD_TYPE_STRING||type==Cursor.FIELD_TYPE_INTEGER,"invalid_history_row");
                                        values.put(c.getColumnName(k),type==Cursor.FIELD_TYPE_STRING?c.getString(k):c.getLong(k));
                                    }
                                    rows.add(new Row(){
                                        public String text(String name){Object v=values.get(name);if(!(v instanceof String))throw new IllegalArgumentException("invalid_history_text");return (String)v;}
                                        public long number(String name){Object v=values.get(name);if(!(v instanceof Long))throw new IllegalArgumentException("invalid_history_number");return (Long)v;}
                                    });
                                }
                            }
                            return rows;
                        }
                        public int write(String sql,List<String> args)throws Exception{
                            require(write&&(sql.startsWith("INSERT INTO ")||sql.startsWith("UPDATE ")),"history_read_only");
                            db.execSQL(sql,args.toArray());
                            try(Cursor c=db.rawQuery("SELECT changes()",null)){require(c.moveToFirst(),"missing_update_count");return c.getInt(0);}
                        }
                    };
                    T result=work.run(tx);db.setTransactionSuccessful();return result;
                }finally{db.endTransaction();}
            }
        }
    }
}
