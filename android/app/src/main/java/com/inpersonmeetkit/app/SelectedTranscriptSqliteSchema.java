package com.inpersonmeetkit.app;

/** Explicit native selected-transcript store schema; disabled unless the isolated product-shaped host binds it, no production migration or startup mutation. */
final class SelectedTranscriptSqliteSchema {
    static final int VERSION=1, APPLICATION_ID=1296781905;
    static final String[] DDL={
        "CREATE TABLE intent(selection TEXT NOT NULL PRIMARY KEY CHECK(length(selection)=64), scope BLOB NOT NULL CHECK(typeof(scope)='blob' AND length(scope) BETWEEN 1 AND 4096), envelope_digest TEXT NOT NULL CHECK(length(envelope_digest)=64))",
        "CREATE TABLE receipt(selection TEXT NOT NULL PRIMARY KEY REFERENCES intent(selection), request_id TEXT NOT NULL UNIQUE CHECK(length(request_id)=36), payload BLOB NOT NULL CHECK(typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 4096))",
        "CREATE TABLE result(selection TEXT NOT NULL PRIMARY KEY REFERENCES receipt(selection), result_id TEXT NOT NULL UNIQUE CHECK(length(result_id)=36), payload BLOB NOT NULL CHECK(typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 65536))",
        "CREATE TRIGGER intent_no_update BEFORE UPDATE ON intent BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER intent_no_delete BEFORE DELETE ON intent BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER receipt_no_update BEFORE UPDATE ON receipt BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER receipt_no_delete BEFORE DELETE ON receipt BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER result_no_update BEFORE UPDATE ON result BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER result_no_delete BEFORE DELETE ON result BEGIN SELECT RAISE(ABORT,'immutable'); END"
    };
    private SelectedTranscriptSqliteSchema(){}
}
