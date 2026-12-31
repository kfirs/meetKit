package com.inpersonmeetkit.app;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import org.json.JSONObject;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.*;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Explicit no-backup Android selected-transcript transaction store. Only
 * the independently gated disposable journey host selects this adapter;
 * normal builds have no authenticated production recipient or route. */
final class AndroidSelectedTranscriptSqliteStore implements DurableStore {
    private final Context context;private final String installation;
    private final Selection boundSelection;private final Connection boundConnection;
    private final Path dir,path;
    private final StageObserver stages;
    private SQLiteDatabase db;
    AndroidSelectedTranscriptSqliteStore(Context c,String installation,Selection selected,Connection recipient,StageObserver observer)throws Exception{
        context=c.getApplicationContext();if(!LegacyTranscriptProductCoordinator.available(context)||!LegacyTranscriptSelectionSpike.id(installation)||!installation.equals(LegacyAudioSealPlatform.installation(context)))throw deny();
        this.installation=installation;boundSelection=Objects.requireNonNull(selected);boundConnection=Objects.requireNonNull(recipient);
        dir=context.getNoBackupFilesDir().getCanonicalFile().toPath();path=dir.resolve("selected-agent-insights-sqlite-v1.sqlite");stages=Objects.requireNonNull(observer);safeDirectory();
        // Never migrate, delete, or re-offer across uncertain previous file-store state.
        if(Files.exists(dir.resolve("selected-agent-insights-v1"),LinkOption.NOFOLLOW_LINKS))throw deny();
    }
    @Override public void note(Stage stage){stages.stage(stage);}
    private void safeDirectory()throws Exception{
        if(!Files.isDirectory(dir,LinkOption.NOFOLLOW_LINKS)||!dir.toFile().getCanonicalFile().equals(dir.toFile())||Files.exists(dir.resolve("selected-agent-insights-v1"),LinkOption.NOFOLLOW_LINKS))throw deny();
        for(Path p=dir;p!=null;p=p.getParent())if(Files.isSymbolicLink(p))throw deny();
        for(String suffix:new String[]{"","-journal","-wal","-shm"}){Path p=dir.resolve(path.getFileName().toString()+suffix);if(Files.isSymbolicLink(p)||(Files.exists(p,LinkOption.NOFOLLOW_LINKS)&&!Files.isRegularFile(p,LinkOption.NOFOLLOW_LINKS)))throw deny();}
    }
    @Override public void initialize()throws Exception{
        note(Stage.SQL_INIT);safeDirectory();if(db!=null)throw deny();boolean fresh=!Files.exists(path,LinkOption.NOFOLLOW_LINKS);
        if(fresh){for(String suffix:new String[]{"-journal","-wal","-shm"})if(Files.exists(dir.resolve(path.getFileName().toString()+suffix),LinkOption.NOFOLLOW_LINKS))throw deny();Files.createFile(path);AndroidSelectedTranscriptDirectorySync.sync(dir);}
        // No default corruption handler, destructive recovery, CREATE flag or migration.
        db=SQLiteDatabase.openDatabase(path.toString(),null,SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS,ignored->{});
        try{
            note(Stage.SQL_DURABILITY);db.disableWriteAheadLogging();db.setForeignKeyConstraintsEnabled(true);
            if(!"delete".equalsIgnoreCase(text("PRAGMA journal_mode=DELETE")))throw deny();db.execSQL("PRAGMA synchronous=FULL");durability();
            note(Stage.SQL_SCHEMA);
            if(fresh){db.beginTransaction();try{if(number("PRAGMA user_version")!=0||number("PRAGMA application_id")!=0||!schema().isEmpty())throw deny();for(String ddl:SelectedTranscriptSqliteSchema.DDL)db.execSQL(ddl);db.execSQL("PRAGMA application_id="+SelectedTranscriptSqliteSchema.APPLICATION_ID);db.setVersion(SelectedTranscriptSqliteSchema.VERSION);verifySchema();db.setTransactionSuccessful();}finally{db.endTransaction();}AndroidSelectedTranscriptDirectorySync.sync(dir);}
            verifySchema();durability();if(!"ok".equals(text("PRAGMA quick_check")))throw deny();try(Cursor c=db.rawQuery("PRAGMA foreign_key_check",null)){if(c.moveToFirst())throw deny();}
        }catch(Exception|LinkageError failure){close();throw failure;}
    }
    private void durability()throws Exception{if(number("PRAGMA synchronous")!=2||number("PRAGMA foreign_keys")!=1||!"delete".equalsIgnoreCase(text("PRAGMA journal_mode")))throw deny();}
    private int number(String sql)throws Exception{try(Cursor c=db.rawQuery(sql,null)){if(!c.moveToFirst()||c.getType(0)!=Cursor.FIELD_TYPE_INTEGER)throw deny();int n=c.getInt(0);if(c.moveToNext())throw deny();return n;}}
    private String text(String sql)throws Exception{try(Cursor c=db.rawQuery(sql,null)){if(!c.moveToFirst()||c.getType(0)!=Cursor.FIELD_TYPE_STRING)throw deny();String n=c.getString(0);if(c.moveToNext())throw deny();return n;}}
    private Set<String> schema()throws Exception{Set<String> s=new HashSet<>();try(Cursor c=db.rawQuery("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'",null)){while(c.moveToNext()){if(c.getType(0)!=Cursor.FIELD_TYPE_STRING||!s.add(c.getString(0)))throw deny();}}return s;}
    private void verifySchema()throws Exception{if(number("PRAGMA user_version")!=SelectedTranscriptSqliteSchema.VERSION||number("PRAGMA application_id")!=SelectedTranscriptSqliteSchema.APPLICATION_ID||!schema().equals(new HashSet<>(Arrays.asList(SelectedTranscriptSqliteSchema.DDL))))throw deny();}
    private JSONObject scope(Selection s,Connection c)throws Exception{return s.reference().put("installation",installation).put("owner",c.owner).put("config",c.config).put("principal",c.principal);}
    private String key(Selection s,Connection c)throws Exception{return NativeTimeline.digest(scope(s,c));}
    private void current(Selection s,Connection c,Authority a)throws Exception{safeDirectory();if(db==null||!db.isOpen()||s!=boundSelection||c!=boundConnection||!LegacyTranscriptProductCoordinator.available(context)||!installation.equals(LegacyAudioSealPlatform.installation(context)))throw deny();check(s,c,a);}
    private interface Work<T>{T run()throws Exception;}
    private <T>T transaction(Selection s,Connection c,Authority a,Work<T> work)throws Exception{
        note(Stage.SQL_TRANSACTION);current(s,c,a);durability();db.beginTransaction();try{current(s,c,a);T result=work.run();current(s,c,a);durability();note(Stage.SQL_COMMIT);db.setTransactionSuccessful();return result;}finally{db.endTransaction();}
    }
    private boolean hasIntent(Selection s,Connection c)throws Exception{
        String k=key(s,c);try(Cursor r=db.rawQuery("SELECT length(scope), scope, envelope_digest FROM intent WHERE selection=? AND length(scope)<=4096",new String[]{k})){if(!r.moveToFirst()){try(Cursor x=db.rawQuery("SELECT 1 FROM intent WHERE selection=?",new String[]{k})){if(x.moveToFirst())throw deny();}return false;}if(r.getType(0)!=Cursor.FIELD_TYPE_INTEGER)throw deny();int n=r.getInt(0);if(n<1||n>4096||r.getType(1)!=Cursor.FIELD_TYPE_BLOB||r.getType(2)!=Cursor.FIELD_TYPE_STRING)throw deny();byte[] b=r.getBlob(1);if(b.length!=n||!Arrays.equals(b,canonicalBytes(scope(s,c)))||!r.getString(2).equals(NativeTimeline.digest(envelope(s,c)))||r.moveToNext())throw deny();return true;}
    }
    private byte[] payload(String table,String k,String identity,int max)throws Exception{
        // Only fixed table names/columns (never caller-controlled).
        final String sql;if("receipt".equals(table))sql="SELECT length(payload),payload,request_id FROM receipt WHERE selection=? AND length(payload)<=4096";else if("result".equals(table))sql="SELECT length(payload),payload,result_id FROM result WHERE selection=? AND length(payload)<=65536";else throw deny();
        try(Cursor r=db.rawQuery(sql,new String[]{k})){if(!r.moveToFirst()){String existence="receipt".equals(table)?"SELECT 1 FROM receipt WHERE selection=?":"SELECT 1 FROM result WHERE selection=?";try(Cursor exists=db.rawQuery(existence,new String[]{k})){if(exists.moveToFirst())throw deny();}return null;}
            if(r.getType(0)!=Cursor.FIELD_TYPE_INTEGER||r.getType(1)!=Cursor.FIELD_TYPE_BLOB||r.getType(2)!=Cursor.FIELD_TYPE_STRING)throw deny();int n=r.getInt(0);if(n<=0||n>max)throw deny();byte[] b=r.getBlob(1);if(b.length!=n)throw deny();JSONObject j=parseCanonical(b,max);if(!r.getString(2).equals(j.getString(identity))||r.moveToNext())throw deny();return b;}
    }
    private JSONObject receipt(Selection s,Connection c)throws Exception{
        boolean intent=hasIntent(s,c);byte[] b=payload("receipt",key(s,c),"request_id",4096);if(b==null)return null;if(!intent)throw deny();JSONObject r=parseCanonical(b,4096);validateReceipt(r,s,c);return r;
    }
    private JSONObject exactReceipt(Selection s,Connection c,JSONObject supplied)throws Exception{validateReceipt(supplied,s,c);JSONObject r=receipt(s,c);if(r==null||!Arrays.equals(canonicalBytes(r),canonicalBytes(supplied)))throw deny();return r;}
    private void insert(String table,ContentValues v)throws Exception{note(Stage.SQL_INSERT);if(db.insertOrThrow(table,null,v)<0)throw deny();}
    @Override public boolean pending(Selection s,Connection c,Authority a)throws Exception{return transaction(s,c,a,()->hasIntent(s,c)&&receipt(s,c)==null);}
    @Override public void reserve(Selection s,Connection c,JSONObject body,Authority a)throws Exception{transaction(s,c,a,()->{if(hasIntent(s,c)||receipt(s,c)!=null||!Arrays.equals(canonicalBytes(body),canonicalBytes(envelope(s,c))))throw deny();ContentValues v=new ContentValues();v.put("selection",key(s,c));v.put("scope",canonicalBytes(scope(s,c)));v.put("envelope_digest",NativeTimeline.digest(body));insert("intent",v);return null;});}
    @Override public void saveReceipt(Selection s,Connection c,JSONObject value,Authority a)throws Exception{transaction(s,c,a,()->{validateReceipt(value,s,c);if(!hasIntent(s,c))throw deny();JSONObject old=receipt(s,c);if(old!=null){if(!Arrays.equals(canonicalBytes(old),canonicalBytes(value)))throw deny();return null;}ContentValues v=new ContentValues();v.put("selection",key(s,c));v.put("request_id",value.getString("request_id"));v.put("payload",canonicalBytes(value));insert("receipt",v);return null;});}
    @Override public JSONObject readReceipt(Selection s,Connection c,Authority a)throws Exception{return transaction(s,c,a,()->receipt(s,c));}
    @Override public JSONObject requireReceipt(Selection s,Connection c,JSONObject value,Authority a)throws Exception{return transaction(s,c,a,()->exactReceipt(s,c,value));}
    private JSONObject readResult(Selection s,Connection c,JSONObject durable)throws Exception{byte[] b=payload("result",key(s,c),"result_id",MAX_RESULT);if(b==null)return null;JSONObject value=parseCanonical(b,MAX_RESULT);validateResult(value,durable,s,c);return value;}
    @Override public JSONObject read(Selection s,Connection c,JSONObject value,Authority a)throws Exception{return transaction(s,c,a,()->readResult(s,c,exactReceipt(s,c,value)));}
    @Override public void put(Selection s,Connection c,JSONObject value,JSONObject result,Authority a)throws Exception{transaction(s,c,a,()->{JSONObject durable=exactReceipt(s,c,value);validateResult(result,durable,s,c);JSONObject old=readResult(s,c,durable);if(old!=null){if(!Arrays.equals(canonicalBytes(old),canonicalBytes(result)))throw deny();return null;}ContentValues v=new ContentValues();v.put("selection",key(s,c));v.put("result_id",result.getString("result_id"));v.put("payload",canonicalBytes(result));insert("result",v);return null;});}
    @Override public void close(){if(db!=null){db.close();db=null;}}
}
