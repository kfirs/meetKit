package com.inpersonmeetkit.app;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.io.*;
import java.util.*;
import static com.inpersonmeetkit.app.NativeOwnerHistoryIndex.*;

/** Actual app-private Android SQLite driver. Unregistered; open/write only through authorized repository composition. */
final class AndroidOwnerHistoryIndex implements Driver {
    private final Context context;
    AndroidOwnerHistoryIndex(Context context){this.context=Objects.requireNonNull(context);}
    private File path()throws IOException{
        File root=context.getFilesDir().getCanonicalFile();
        File db=new File(root,"native-owner-history-index-v1.sqlite");
        if(!db.getCanonicalFile().equals(db))throw new IOException("invalid_index_path");
        return db;
    }
    private static void require(boolean valid,String message)throws IOException{if(!valid)throw new IOException(message);}
    private static void schema(SQLiteDatabase db)throws IOException{
        require(db.getVersion()==VERSION,"unsupported_index_schema");
        Map<String,String> expected=new HashMap<>();expected.put("native_owner_history_discovery",TABLE);expected.put("native_owner_history_page",PAGE_INDEX);
        try(Cursor c=db.rawQuery("SELECT name,sql FROM sqlite_master WHERE name='native_owner_history_discovery' OR name='native_owner_history_page'",null)){
            while(c.moveToNext()){
                String name=c.getString(0);require(Objects.equals(expected.remove(name),c.getString(1)),"invalid_index_schema");
            }
        }
        require(expected.isEmpty(),"missing_index_schema");
    }
    public void provision()throws Exception{
        synchronized(MeetingStore.class){
            File file=path();boolean exists=file.isFile();
            if(file.exists()&&!exists)throw new IOException("invalid_index_file");
            // A failed earlier initialization, including version zero, is not
            // silently repaired. Only a new file is created by explicit provisioning.
            int flags=SQLiteDatabase.OPEN_READWRITE|(exists?0:SQLiteDatabase.CREATE_IF_NECESSARY);
            try(SQLiteDatabase db=SQLiteDatabase.openDatabase(file.getPath(),null,flags)){
                if(!exists){
                    db.beginTransaction();try{db.execSQL(TABLE);db.execSQL(PAGE_INDEX);db.setVersion(VERSION);schema(db);db.setTransactionSuccessful();}
                    finally{db.endTransaction();}
                }else schema(db);
            }
        }
    }
    private SQLiteDatabase open(boolean write)throws Exception{
        File file=path();require(file.isFile(),"index_not_provisioned");
        SQLiteDatabase db=SQLiteDatabase.openDatabase(file.getPath(),null,write?SQLiteDatabase.OPEN_READWRITE:SQLiteDatabase.OPEN_READONLY);
        try{schema(db);return db;}catch(Exception e){db.close();throw e;}
    }
    public void write(String sql,List<String> args)throws Exception{
        // No arbitrary SQL exposed to the application; fixed index write only.
        require(UPSERT.equals(sql)&&args.size()==11,"invalid_index_write");
        synchronized(MeetingStore.class){try(SQLiteDatabase db=open(true)){db.execSQL(sql,args.toArray());}}
    }
    public List<Row> query(String sql,List<String> args)throws Exception{
        boolean page=(FILTER+ORDER).equals(sql)||(FILTER+" AND (created_ms,meeting_id)<(?,?)"+ORDER).equals(sql);
        boolean selected=(FILTER+" AND meeting_id=? LIMIT 1").equals(sql);
        require(page||selected,"invalid_index_read");
        synchronized(MeetingStore.class){
            try(SQLiteDatabase db=open(false);Cursor c=db.rawQuery(sql,args.toArray(new String[0]))){
                List<Row> result=new ArrayList<>();
                while(c.moveToNext()){
                    require(result.size()<OwnerMeetingHistory.PAGE_SIZE+1,"index_over_limit");
                    final Map<String,Object> values=new HashMap<>();
                    for(int k=0;k<c.getColumnCount();k++){
                        int type=c.getType(k);String name=c.getColumnName(k);
                        require(type==Cursor.FIELD_TYPE_STRING||type==Cursor.FIELD_TYPE_INTEGER,"malformed_index_row");
                        values.put(name,type==Cursor.FIELD_TYPE_STRING?c.getString(k):c.getLong(k));
                    }
                    result.add(new Row(){
                        public String text(String name){Object v=values.get(name);if(!(v instanceof String))throw new IllegalArgumentException("invalid_index_text");return (String)v;}
                        public long number(String name){Object v=values.get(name);if(!(v instanceof Long))throw new IllegalArgumentException("invalid_index_number");return (Long)v;}
                    });
                }
                return result;
            }
        }
    }
}
