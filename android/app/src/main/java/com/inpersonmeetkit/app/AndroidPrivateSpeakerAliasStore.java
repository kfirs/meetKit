package com.inpersonmeetkit.app;

import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.io.IOException;
import java.util.Arrays;

/** Unregistered transaction adapter. Never opens a DB, installs schema, provisions
 * authority, changes SQLite mode, migrates, repairs or deletes. A future trusted
 * private store owner must independently verify app/owner, noBackup-root descriptor
 * and exact schema, DELETE/FULL durability, no corrupt fallback, and worker lease.
 * This class alone is not that qualification. */
final class AndroidPrivateSpeakerAliasStore implements PrivateSpeakerAliasCore.Store {
    static final int MAX_SCOPES=128;
    static final long MAX_TOTAL_BYTES=16L*1024*1024;
    static final String TABLE="private_speaker_alias_v1";
    // Proposed explicit migration only, deliberately no invocation here.
    static final String PROPOSED_DDL="CREATE TABLE private_speaker_alias_v1(scope TEXT NOT NULL PRIMARY KEY CHECK(length(scope)=64),payload BLOB NOT NULL CHECK(typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 196608))";
    interface Lease {
        /** Must authenticate exact independently provisioned private database, schema,
         * owner and current worker, not just isOpen or package identity. */
        void require(SQLiteDatabase db)throws Exception;
    }
    private final SQLiteDatabase db;private final Lease lease;
    AndroidPrivateSpeakerAliasStore(SQLiteDatabase alreadyVerifiedPrivateDb,Lease currentLease)throws IOException{
        if(alreadyVerifiedPrivateDb==null||currentLease==null)throw new IOException("speaker_alias_store");
        db=alreadyVerifiedPrivateDb;lease=currentLease;
    }
    private void require(String scope)throws Exception{
        if(!SpeakerTimelineSidecar.digest(scope)||!db.isOpen()||db.isReadOnly())throw new IOException("speaker_alias_store");
        lease.require(db);
    }
    private byte[] readBounded(String scope)throws Exception{
        require(scope);
        try(Cursor c=db.rawQuery("SELECT typeof(payload),length(payload),CASE WHEN typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 196608 THEN payload ELSE NULL END FROM "+TABLE+" WHERE scope=?",new String[]{scope})){
            if(!c.moveToFirst())return null;
            if(!"blob".equals(c.getString(0))||c.isNull(1)||c.getLong(1)<=0||c.getLong(1)>PrivateSpeakerAliasCore.MAX_BYTES||c.isNull(2))throw new IOException("speaker_alias_corrupt");
            byte[] bytes=c.getBlob(2);
            if(bytes==null||bytes.length!=c.getLong(1)||c.moveToNext())throw new IOException("speaker_alias_corrupt");
            return bytes;
        }
    }
    @Override public synchronized byte[] read(String scope)throws Exception {
        require(scope);if(db.inTransaction())throw new IOException("speaker_alias_transaction");
        byte[] out=readBounded(scope);require(scope);return out;
    }
    @Override public synchronized boolean compareAndSet(String scope,byte[] expected,byte[] replacement,SpeakerAlignmentPolicy.Check gate)throws Exception{
        require(scope);if(db.inTransaction()||gate==null||replacement==null||replacement.length==0||replacement.length>PrivateSpeakerAliasCore.MAX_BYTES)throw new IOException("speaker_alias_transaction");
        // Do not accept corrupted or cross-scope bytes from another caller.
        PrivateSpeakerAliasCore.Snapshot next=PrivateSpeakerAliasCore.decode(scope,replacement);
        long oldRevision=expected==null?0:PrivateSpeakerAliasCore.decode(scope,expected).revision;
        if(oldRevision==Long.MAX_VALUE||next.revision!=oldRevision+1)throw new IOException("speaker_alias_revision");
        db.beginTransaction();
        try {
            gate.current();byte[] actual=readBounded(scope);
            if(!Arrays.equals(actual,expected))return false;
            long n,total;
            try(Cursor c=db.rawQuery("SELECT COUNT(*),COALESCE(SUM(length(payload)),0) FROM "+TABLE,new String[0])){
                if(!c.moveToFirst()||c.isNull(0)||c.isNull(1))throw new IOException("speaker_alias_capacity");
                n=c.getLong(0);total=c.getLong(1);
                if(c.moveToNext()||n<0||n>MAX_SCOPES||total<0||total>MAX_TOTAL_BYTES||actual!=null&&total<actual.length)throw new IOException("speaker_alias_capacity");
            }
            if(n+(actual==null?1:0)>MAX_SCOPES||total-(actual==null?0:actual.length)+replacement.length>MAX_TOTAL_BYTES)throw new IOException("speaker_alias_capacity");
            ContentValues values=new ContentValues();values.put("payload",replacement.clone());
            if(actual==null){values.put("scope",scope);if(db.insertOrThrow(TABLE,null,values)<0)throw new IOException("speaker_alias_write");}
            else if(db.update(TABLE,values,"scope=?",new String[]{scope})!=1)throw new IOException("speaker_alias_write");
            if(!Arrays.equals(readBounded(scope),replacement))throw new IOException("speaker_alias_readback");
            require(scope);gate.current();db.setTransactionSuccessful();
        }finally{db.endTransaction();}
        // A later concurrent accepted commit or interrupted I/O is uncertain,
        // not a fabricated success; caller retires and explicitly reopens.
        require(scope);
        if(!Arrays.equals(readBounded(scope),replacement))throw new IOException("speaker_alias_uncertain");
        gate.current();return true;
    }
}
