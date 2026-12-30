package com.inpersonmeetkit.app;

import java.io.IOException;

/** Finite process-local first failure receipt; never includes exception text, paths, IDs or media. */
final class CaptureDiagnostic {
    enum Code {NONE,FOREGROUND_GESTURE_UNAVAILABLE,FOREGROUND_START_REJECTED,MIC_OR_NOTIFICATION_PERMISSION_UNAVAILABLE,NOTIFICATION_NOT_POSTED,GESTURE_EXPIRED_BEFORE_RECORD,OWNER_OR_JOURNAL_UNAVAILABLE,SEGMENT_OPEN_FAILED,RECORDER_CREATE_FAILED,RECORDER_CONFIG_FAILED,RECORDER_PREPARE_FAILED,GESTURE_EXPIRED_AT_NATIVE_ADMISSION,NOTICE_UNAVAILABLE_AT_NATIVE_ADMISSION,NATIVE_START_FAILED,OWN_INPUT_UNCONFIRMED,OWN_INPUT_SILENCED,OWN_INPUT_ABSENT,INPUT_CONFIG_INVALID,INPUT_CALLBACK_ERROR,NATIVE_ERROR,NATIVE_LIMIT,NOTICE_LOST,START_CANCELED,RELEASE_UNCONFIRMED,STOP_OR_INPUT_DRAIN_FAILED,AAC_VALIDATION_FAILED,SEGMENT_COMMIT_FAILED,SEAL_FAILED,SERVICE_STOPPED,UNKNOWN}
    static final class Hold extends IOException {final Code code;Hold(Code code){super(code.name());this.code=code;}}
    static Code classify(Throwable error,Code fallback){return error instanceof Hold?((Hold)error).code:fallback;}
    static Code fromInput(LegacyInputSignals.Cause cause){if(cause==null)return Code.UNKNOWN;switch(cause){
        case START_CANCELED:return Code.START_CANCELED;
        case OWN_INPUT_NULL:return Code.OWN_INPUT_UNCONFIRMED;
        case INPUT_SILENCED:return Code.OWN_INPUT_SILENCED;
        case INPUT_ABSENT:return Code.OWN_INPUT_ABSENT;
        case INPUT_CONFIG_INVALID:return Code.INPUT_CONFIG_INVALID;
        case INPUT_CALLBACK_ERROR:return Code.INPUT_CALLBACK_ERROR;
        case NATIVE_ERROR:return Code.NATIVE_ERROR;
        case NATIVE_LIMIT:return Code.NATIVE_LIMIT;
        case NOTICE_LOST:return Code.NOTICE_LOST;
        case CALLBACK_UNREGISTER:case DRAIN_TIMEOUT:return Code.STOP_OR_INPUT_DRAIN_FAILED;
        default:return Code.UNKNOWN;
    }}
    static final class Latch {
        private Code first=Code.NONE;
        synchronized Code record(Code reason){if(first==Code.NONE&&reason!=null&&reason!=Code.NONE)first=reason;return first;}
        synchronized Code first(){return first;}
        synchronized void reset(){first=Code.NONE;}
    }
    static String line(Code code){return code==null||code==Code.NONE?"":"\nCapture diagnostic: "+code.name();}
}
