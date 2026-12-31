package com.inpersonmeetkit.app;
/** Inert explicit private product-local pilot schema. No startup DDL/migration. */
final class LocalHebrewPilotSqliteSchema {
    static final int VERSION=2,APPLICATION_ID=1296912457;
    static final String[] DDL={
        "CREATE TABLE pilot_owner(id INTEGER NOT NULL PRIMARY KEY CHECK(id=1), sequence INTEGER NOT NULL CHECK(typeof(sequence)='integer' AND sequence>=0), observed_epoch INTEGER NOT NULL CHECK(typeof(observed_epoch)='integer' AND observed_epoch>0), retired_epoch INTEGER NOT NULL CHECK(typeof(retired_epoch)='integer' AND retired_epoch BETWEEN 0 AND observed_epoch), held INTEGER NOT NULL CHECK(held IN (0,1)), pending_kind INTEGER NOT NULL CHECK(pending_kind IN (0,1,2)), journal_revision INTEGER NOT NULL CHECK(typeof(journal_revision)='integer' AND journal_revision>=0), binding_sha TEXT NOT NULL CHECK(length(binding_sha)=64), payload BLOB NOT NULL CHECK(typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 8192), payload_sha TEXT NOT NULL CHECK(length(payload_sha)=64))",
        "CREATE TABLE pilot_event(nonce TEXT NOT NULL PRIMARY KEY CHECK(length(nonce)=36), owner_id INTEGER NOT NULL CHECK(owner_id=1) REFERENCES pilot_owner(id), action TEXT NOT NULL CHECK(action IN ('ENABLE_LOCAL','NORMAL_CAPTURE_START','TRANSCRIBE_LOCAL','REOPEN_LOCAL','DISCONNECT_LOCAL')), meeting TEXT NOT NULL CHECK((action IN ('NORMAL_CAPTURE_START','TRANSCRIBE_LOCAL','REOPEN_LOCAL') AND length(meeting)=36) OR (action IN ('ENABLE_LOCAL','DISCONNECT_LOCAL') AND meeting='')), epoch INTEGER NOT NULL CHECK(typeof(epoch)='integer' AND epoch>0), state_revision INTEGER NOT NULL CHECK(typeof(state_revision)='integer' AND state_revision>=0), event_sha TEXT NOT NULL CHECK(length(event_sha)=64))",
        "CREATE UNIQUE INDEX pilot_one_original_begin ON pilot_event(meeting) WHERE action='NORMAL_CAPTURE_START'",
        "CREATE TRIGGER pilot_owner_no_delete BEFORE DELETE ON pilot_owner BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER pilot_owner_monotone BEFORE UPDATE ON pilot_owner WHEN NEW.id<>OLD.id OR NEW.binding_sha<>OLD.binding_sha OR NEW.sequence<>OLD.sequence+1 OR NEW.observed_epoch<OLD.observed_epoch OR NEW.retired_epoch<OLD.retired_epoch OR NEW.held<OLD.held OR NEW.journal_revision<OLD.journal_revision OR NEW.journal_revision>OLD.journal_revision+1 BEGIN SELECT RAISE(ABORT,'stale'); END",
        "CREATE TRIGGER pilot_event_no_update BEFORE UPDATE ON pilot_event BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER pilot_event_no_delete BEFORE DELETE ON pilot_event BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TABLE pilot_finish(meeting TEXT NOT NULL PRIMARY KEY CHECK(length(meeting)=36), owner_id INTEGER NOT NULL CHECK(owner_id=1) REFERENCES pilot_owner(id), begin_nonce TEXT NOT NULL UNIQUE REFERENCES pilot_event(nonce), manifest_sha TEXT NOT NULL CHECK(length(manifest_sha)=64), audio_seal_sha TEXT NOT NULL CHECK(length(audio_seal_sha)=64), witness_sha TEXT NOT NULL CHECK(length(witness_sha)=64), payload BLOB NOT NULL CHECK(typeof(payload)='blob' AND length(payload) BETWEEN 1 AND 32768))",
        "CREATE TRIGGER pilot_finish_no_update BEFORE UPDATE ON pilot_finish BEGIN SELECT RAISE(ABORT,'immutable'); END",
        "CREATE TRIGGER pilot_finish_no_delete BEFORE DELETE ON pilot_finish BEGIN SELECT RAISE(ABORT,'immutable'); END"
    };
    private LocalHebrewPilotSqliteSchema(){}
}
