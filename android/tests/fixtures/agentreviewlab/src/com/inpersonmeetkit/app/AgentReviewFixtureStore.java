package com.inpersonmeetkit.app;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import org.json.JSONObject;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.util.Arrays;
import static com.inpersonmeetkit.app.AgentTranscriptHandoff.*;

/** Fixed single synthetic selection store, TEST OVERLAY ONLY. No production
 * namespace, migration, arbitrary meeting, registration or identity grant.
 * Existing Handoff canonical validation is used on every receipt/result. */
final class AgentReviewFixtureStore implements DurableStore {
    static final String PACKAGE="com.meetmekit.agentreviewlab";
    static final String DB_NAME="synthetic-agent-review-only.sqlite";
    private final File file;
    private final Selection s;private final Connection c;
    private SQLiteDatabase db;
    AgentReviewFixtureStore(Context context,Selection s,Connection c)throws Exception{
        if(!PACKAGE.equals(context.getPackageName())||s==null||c==null)throw deny();
        this.s=s;this.c=c;
        File parent=context.getNoBackupFilesDir().getCanonicalFile();
        if(!parent.isDirectory())throw deny();file=new File(parent,DB_NAME);
        if(!file.getCanonicalFile().equals(file)||Files.isSymbolicLink(file.toPath()))throw deny();
    }
    @Override public void initialize()throws Exception{
        boolean fresh=!file.exists();
        if(fresh){Files.createFile(file.toPath());AndroidSelectedTranscriptDirectorySync.sync(file.getParentFile().toPath());}
        if(!Files.isRegularFile(file.toPath(),LinkOption.NOFOLLOW_LINKS))throw deny();
        db=SQLiteDatabase.openDatabase(file.getPath(),null,SQLiteDatabase.OPEN_READWRITE|SQLiteDatabase.NO_LOCALIZED_COLLATORS,ignored->{});
        try{
            db.disableWriteAheadLogging();db.execSQL("PRAGMA synchronous=FULL");
            if(!"delete".equalsIgnoreCase(scalar("PRAGMA journal_mode=DELETE"))||!"2".equals(scalar("PRAGMA synchronous")))throw deny();
            if(fresh){
                db.beginTransaction();try{
                    db.execSQL("CREATE TABLE one_fixture(id INTEGER PRIMARY KEY CHECK(id=1), envelope_digest TEXT, receipt BLOB, result BLOB, revoked INTEGER NOT NULL CHECK(revoked IN (0,1)))");
                    db.execSQL("INSERT INTO one_fixture(id,revoked) VALUES(1,0)");
                    db.setVersion(1);db.setTransactionSuccessful();
                }finally{db.endTransaction();}
                AndroidSelectedTranscriptDirectorySync.sync(file.getParentFile().toPath());
            }
            if(db.getVersion()!=1||!"ok".equals(scalar("PRAGMA quick_check")))throw deny();
            try(Cursor rows=db.rawQuery("SELECT count(*) FROM one_fixture WHERE id=1",null)){
                if(!rows.moveToFirst()||rows.getInt(0)!=1||rows.moveToNext())throw deny();
            }
        }catch(Exception held){close();throw held;}
    }
    private String scalar(String sql)throws Exception{
        try(Cursor r=db.rawQuery(sql,null)){if(!r.moveToFirst())throw deny();String value=r.getString(0);if(r.moveToNext())throw deny();return value;}
    }
    boolean revoked()throws Exception{return "1".equals(scalar("SELECT revoked FROM one_fixture WHERE id=1"));}
    void revokeFixture()throws Exception{
        db.beginTransaction();try{
            ContentValues v=new ContentValues();v.put("revoked",1);
            v.putNull("receipt");v.putNull("result");
            if(db.update("one_fixture",v,"id=1",null)!=1)throw deny();
            db.setTransactionSuccessful();
        }finally{db.endTransaction();}
        if(!revoked())throw deny();
    }
    private void checkFixture(Selection a,Connection b,Authority gate)throws Exception{
        if(a!=s||b!=c||db==null||!db.isOpen()||revoked())throw deny();check(a,b,gate);
    }
    @Override public void note(Stage stage){}
    private interface Transaction<T>{T run()throws Exception;}
    private <T>T transaction(Selection a,Connection b,Authority gate,Transaction<T> call)throws Exception{
        checkFixture(a,b,gate);
        db.beginTransaction();try{checkFixture(a,b,gate);T v=call.run();checkFixture(a,b,gate);db.setTransactionSuccessful();return v;}finally{db.endTransaction();}
    }
    private boolean intent()throws Exception{
        String value=scalar("SELECT envelope_digest FROM one_fixture WHERE id=1");
        if(value==null)return false;
        if(!value.equals(NativeTimeline.digest(envelope(s,c))))throw deny();return true;
    }
    private JSONObject body(boolean isResult)throws Exception{
        String sql=isResult?"SELECT length(result),result FROM one_fixture WHERE id=1":"SELECT length(receipt),receipt FROM one_fixture WHERE id=1";
        int max=isResult?MAX_RESULT:4096;
        try(Cursor r=db.rawQuery(sql,null)){
            if(!r.moveToFirst())throw deny();
            if(r.isNull(0)&&r.isNull(1))return null;
            if(r.getType(0)!=Cursor.FIELD_TYPE_INTEGER||r.getType(1)!=Cursor.FIELD_TYPE_BLOB)throw deny();
            int len=r.getInt(0);if(len<=0||len>max)throw deny();byte[] bytes=r.getBlob(1);
            if(bytes.length!=len||r.moveToNext())throw deny();return parseCanonical(bytes,max);
        }
    }
    private JSONObject receipt()throws Exception{
        JSONObject r=body(false);if(r!=null){if(!intent())throw deny();validateReceipt(r,s,c);}return r;
    }
    private JSONObject exact(JSONObject supplied)throws Exception{
        validateReceipt(supplied,s,c);JSONObject durable=receipt();
        if(durable==null||!Arrays.equals(canonicalBytes(durable),canonicalBytes(supplied)))throw deny();return durable;
    }
    @Override public boolean pending(Selection a,Connection b,Authority gate)throws Exception{return transaction(a,b,gate,()->intent()&&receipt()==null);}
    @Override public void reserve(Selection a,Connection b,JSONObject e,Authority gate)throws Exception{transaction(a,b,gate,()->{
        if(intent()||receipt()!=null||!Arrays.equals(canonicalBytes(e),canonicalBytes(envelope(s,c))))throw deny();
        ContentValues v=new ContentValues();v.put("envelope_digest",NativeTimeline.digest(e));if(db.update("one_fixture",v,"id=1 AND envelope_digest IS NULL",null)!=1)throw deny();return null;
    });}
    @Override public void saveReceipt(Selection a,Connection b,JSONObject r,Authority gate)throws Exception{transaction(a,b,gate,()->{
        if(!intent())throw deny();validateReceipt(r,s,c);JSONObject old=receipt();
        if(old!=null){exact(r);return null;}ContentValues v=new ContentValues();v.put("receipt",canonicalBytes(r));
        if(db.update("one_fixture",v,"id=1 AND receipt IS NULL",null)!=1)throw deny();return null;
    });}
    @Override public JSONObject readReceipt(Selection a,Connection b,Authority gate)throws Exception{return transaction(a,b,gate,this::receipt);}
    @Override public JSONObject requireReceipt(Selection a,Connection b,JSONObject r,Authority gate)throws Exception{return transaction(a,b,gate,()->exact(r));}
    @Override public JSONObject read(Selection a,Connection b,JSONObject r,Authority gate)throws Exception{return transaction(a,b,gate,()->{
        JSONObject exact=exact(r),v=body(true);if(v!=null)validateResult(v,exact,s,c);return v;
    });}
    @Override public void put(Selection a,Connection b,JSONObject r,JSONObject result,Authority gate)throws Exception{transaction(a,b,gate,()->{
        JSONObject exact=exact(r);validateResult(result,exact,s,c);JSONObject old=body(true);
        if(old!=null){if(!Arrays.equals(canonicalBytes(old),canonicalBytes(result)))throw deny();return null;}
        ContentValues v=new ContentValues();v.put("result",canonicalBytes(result));if(db.update("one_fixture",v,"id=1 AND result IS NULL",null)!=1)throw deny();return null;
    });}
    @Override public void close(){if(db!=null){db.close();db=null;}}
}
