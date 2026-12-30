package com.inpersonmeetkit.app;

import java.util.*;

/** Process-only, bounded, allowlisted test observations. No audio, IDs, paths,
 * exception detail, vendor/device identity, timestamps or external logging. */
final class CaptureLabDiagnostics {
    enum Step { IDLE,FOREGROUND_SERVICE,START_GESTURE,STORE_PROVISION,RUNTIME_PATH,RECORDER_CREATE,RECORDER_CONFIGURE,RECORDER_PREPARE,RECORDER_START,INPUT_CONFIRM,INPUT_SIGNAL,RECORDING,STOP_REQUEST,RECORDER_STOP,RECORDER_RELEASE,INPUT_DRAIN,SEGMENT_CLOSE,AAC_FILE,AAC_TRACK,AAC_CODEC,AAC_PACKET,AAC_PCM,AAC_DURATION,AAC_CLEANUP,AAC_VERIFIED,JOURNAL_READ,JOURNAL_SEAL,INTERRUPTION,COMPLETE }
    enum Cause {
        GESTURE_OR_NOTICE,GESTURE_EXPIRED,PERMISSION_MISSING,NOTICE_NOT_POSTED,NOTICE_LOST,FGS_REJECTED,START_CANCELED,START_UNCONFIRMED,RECORDER_NOT_FRESH,PRIOR_INPUT_UNKNOWN,RECORDER_EVENT_THREAD,OWN_INPUT_UNCONFIRMED,OWN_INPUT_NULL,INPUT_SILENCED,INPUT_ABSENT,INPUT_CONFIG_INVALID,INPUT_CALLBACK_ERROR,NATIVE_ERROR,NATIVE_LIMIT,CALLBACK_UNREGISTER,DRAIN_TIMEOUT,
        RELEASE_UNKNOWN,RECORDER_STOP_NOT_FINALIZED,HARDWARE_NOT_STOPPED,NO_LIVE_SEGMENT,MEDIA_FILE_INVALID,MEDIA_CHANGED,MEDIA_FORMAT_UNVERIFIED,
        AAC_FILE_INVALID,AAC_NOT_MP4,AAC_TRACK_COUNT,AAC_NOT_AAC,AAC_NOT_MONO,AAC_SAMPLE_RATE,AAC_TRACK_DURATION,AAC_VALIDATION_TIMEOUT,AAC_INPUT_BUFFER,AAC_PACKET_INVALID,AAC_PACKET_FLAGS,AAC_TRUNCATED_PACKET,AAC_PCM_FORMAT,AAC_DECODER_RATE_CHANGED,AAC_PCM_CONFIG,AAC_PCM_BUFFER,AAC_PCM_PTS,AAC_DECODE_TOO_LONG,AAC_EOS,AAC_STALLED,AAC_EMPTY_DECODE,AAC_DURATION_DISAGREEMENT,AAC_EMPTY_DURATION,
        CANONICAL_DURATION,STORE_REVISION,STORE_ATOMIC,STORE_OWNER,STORE_HISTORY,STORE_STATE,STORE_CLOCK,STORE_UNAVAILABLE,NONCANONICAL_MEDIA_ROOT,ANDROID_SECURITY,ANDROID_STATE,ANDROID_ARGUMENT,ANDROID_CODEC,IO_OTHER,UNKNOWN
    }
    enum Outcome { NOT_STARTED,PAUSED,SEALED,INTERRUPTED,REVIEW_REQUIRED,UNKNOWN }
    enum Durable { CREATED,CAPTURE_READY,OPEN_MEDIA,PAUSED,INTERRUPTED,RECOVERY_READY,SEALED,UNKNOWN }
    enum Fact { INPUT_RATE_HZ,INPUT_CHANNELS,DECLARED_MS,OUTPUT_RATE_HZ,OUTPUT_CHANNELS,PCM_ENCODING,DECODED_MS,DECODED_FRAMES,FIRST_PACKET_PTS_US,LAST_PACKET_PTS_US,LAST_PCM_PTS_US,LAST_PACKET_BYTES,STOP_DISPATCH_MS,SEGMENT_SPAN_UPPER_MS,VERIFIED_SEGMENTS,VERIFIED_TOTAL_MS,VERIFIED_TOTAL_BYTES,JOURNAL_REVISION,SEAL_METHOD_RETURNED }
    private static final Map<String,Cause> KNOWN;
    static{
        Map<String,Cause> m=new HashMap<>();
        String[] keys={
            "start_gesture_or_visible_notification_unconfirmed","start_canceled_or_foreground_lost","explicit_fresh_foreground_consent_required","start_canceled","microphone_start_unconfirmed","mic_not_observed","recorder_not_fresh","prior_input_signal_unknown","recorder_event_thread_unavailable","own_input_unconfirmed_or_silenced","release_unknown","microphone_release_unconfirmed","unvalidated_recorder_stop","hardware_not_stopped","no_live_segment","invalid_media_file","media_changed","media_format_unverified",
            "invalid_lab_audio","not_mp4","unexpected_track_count","not_aac","not_mono","unsupported_rate","invalid_track_duration","validation_canceled_or_timeout","missing_input_buffer","invalid_aac_packet","unsupported_packet","truncated_packet","invalid_pcm_format","decoder_rate_changed","unexpected_pcm_config","invalid_pcm_buffer","nonmonotonic_pcm","decoded_audio_too_long","premature_eos","decoder_stalled","empty_decode","duration_disagreement","empty_duration",
            "invalid_media_duration","revision_conflict","atomic_readback_mismatch","store_outcome_unknown","invalid_owner_record","capture_runtime_conflict","invalid_history","incomplete_creation","no_closed_capture","unresolved_capture","clock_order_conflict","clock_epoch_conflict","canonical_store_not_initialized","meeting_not_found","canonical_capture_active","store_unavailable","noncanonical_media_root","noncanonical_media_directory","trusted_files_directory_unavailable"};
        Cause[] values={
            Cause.GESTURE_OR_NOTICE,Cause.START_CANCELED,Cause.START_CANCELED,Cause.START_CANCELED,Cause.START_UNCONFIRMED,Cause.START_UNCONFIRMED,Cause.RECORDER_NOT_FRESH,Cause.PRIOR_INPUT_UNKNOWN,Cause.RECORDER_EVENT_THREAD,Cause.OWN_INPUT_UNCONFIRMED,Cause.RELEASE_UNKNOWN,Cause.RELEASE_UNKNOWN,Cause.RECORDER_STOP_NOT_FINALIZED,Cause.HARDWARE_NOT_STOPPED,Cause.NO_LIVE_SEGMENT,Cause.MEDIA_FILE_INVALID,Cause.MEDIA_CHANGED,Cause.MEDIA_FORMAT_UNVERIFIED,
            Cause.AAC_FILE_INVALID,Cause.AAC_NOT_MP4,Cause.AAC_TRACK_COUNT,Cause.AAC_NOT_AAC,Cause.AAC_NOT_MONO,Cause.AAC_SAMPLE_RATE,Cause.AAC_TRACK_DURATION,Cause.AAC_VALIDATION_TIMEOUT,Cause.AAC_INPUT_BUFFER,Cause.AAC_PACKET_INVALID,Cause.AAC_PACKET_FLAGS,Cause.AAC_TRUNCATED_PACKET,Cause.AAC_PCM_FORMAT,Cause.AAC_DECODER_RATE_CHANGED,Cause.AAC_PCM_CONFIG,Cause.AAC_PCM_BUFFER,Cause.AAC_PCM_PTS,Cause.AAC_DECODE_TOO_LONG,Cause.AAC_EOS,Cause.AAC_STALLED,Cause.AAC_EMPTY_DECODE,Cause.AAC_DURATION_DISAGREEMENT,Cause.AAC_EMPTY_DURATION,
            Cause.CANONICAL_DURATION,Cause.STORE_REVISION,Cause.STORE_ATOMIC,Cause.STORE_ATOMIC,Cause.STORE_OWNER,Cause.STORE_OWNER,Cause.STORE_HISTORY,Cause.STORE_HISTORY,Cause.STORE_STATE,Cause.STORE_STATE,Cause.STORE_CLOCK,Cause.STORE_CLOCK,Cause.STORE_UNAVAILABLE,Cause.STORE_UNAVAILABLE,Cause.STORE_OWNER,Cause.STORE_UNAVAILABLE,Cause.NONCANONICAL_MEDIA_ROOT,Cause.NONCANONICAL_MEDIA_ROOT,Cause.STORE_UNAVAILABLE};
        if(keys.length!=values.length)throw new AssertionError("diagnostic_code_table");
        for(int i=0;i<keys.length;i++)m.put(keys[i],values[i]);KNOWN=Collections.unmodifiableMap(m);
    }
    private Step step=Step.IDLE,firstAt,lastAt;private Cause first,last;
    private final EnumMap<Fact,Long> facts=new EnumMap<>(Fact.class);
    synchronized void at(Step p){step=p;}
    synchronized void fact(Fact f,long value){
        // Numeric media metadata only. Bounded, no arbitrary string values.
        if(value>=-10_000_000_000L&&value<=10_000_000_000L)facts.put(f,value);
    }
    synchronized void failure(Step p,Cause c){if(first==null){first=c;firstAt=p;}last=c;lastAt=p;}
    void failure(Step p,Throwable error){failure(p,classify(error));}
    synchronized void failureCurrent(Throwable error){failure(step,classify(error));}
    static Cause classify(Throwable error){
        if(error==null)return Cause.UNKNOWN;
        // Read text only for a fixed exact allowlist lookup; unknown exception
        // details never reach the UI or any persistence.
        Cause known=KNOWN.get(error.getMessage());if(known!=null)return known;
        if(error instanceof SecurityException)return Cause.ANDROID_SECURITY;
        if(error instanceof android.media.MediaCodec.CodecException)return Cause.ANDROID_CODEC;
        if(error instanceof IllegalStateException)return Cause.ANDROID_STATE;
        if(error instanceof IllegalArgumentException)return Cause.ANDROID_ARGUMENT;
        if(error instanceof java.io.IOException)return Cause.IO_OTHER;
        return Cause.UNKNOWN;
    }
    // Fixed schema, enum/fact keys only. No exception strings or IDs survive.
    synchronized byte[] receipt(Outcome outcome,Durable durable){
        StringBuilder b=new StringBuilder("MKCD1\n").append(outcome.name()).append('\n').append(durable.name()).append('\n').append(step.name()).append('\n');
        b.append(firstAt==null?"-":firstAt.name()).append('\n').append(first==null?"-":first.name()).append('\n');
        b.append(lastAt==null?"-":lastAt.name()).append('\n').append(last==null?"-":last.name()).append('\n');
        for(Map.Entry<Fact,Long> e:facts.entrySet())b.append(e.getKey().name()).append('=').append(e.getValue()).append('\n');
        byte[] data=b.toString().getBytes(java.nio.charset.StandardCharsets.US_ASCII);
        if(data.length>4096)throw new IllegalStateException("receipt_bound");
        return data;
    }
    static String renderReceipt(byte[] data){
        if(data==null||data.length==0||data.length>4096)throw new IllegalArgumentException("receipt_bound");
        for(byte c:data)if(c!=10&&(c<32||c>126))throw new IllegalArgumentException("receipt_character");
        String[] line=new String(data,java.nio.charset.StandardCharsets.US_ASCII).split("\n",-1);
        if(line.length<9||!line[0].equals("MKCD1")||!line[line.length-1].isEmpty())throw new IllegalArgumentException("receipt_shape");
        Outcome outcome=Outcome.valueOf(line[1]);Durable durable=Durable.valueOf(line[2]);
        CaptureLabDiagnostics d=new CaptureLabDiagnostics();d.step=Step.valueOf(line[3]);
        boolean noFirst=line[4].equals("-")&&line[5].equals("-"),noLast=line[6].equals("-")&&line[7].equals("-");
        if(noFirst!=noLast)throw new IllegalArgumentException("receipt_cause");
        if(!noFirst){d.firstAt=Step.valueOf(line[4]);d.first=Cause.valueOf(line[5]);d.lastAt=Step.valueOf(line[6]);d.last=Cause.valueOf(line[7]);}
        for(int i=8;i<line.length-1;i++){
            String[] pair=line[i].split("=",-1);
            if(pair.length!=2)throw new IllegalArgumentException("receipt_fact");
            Fact key=Fact.valueOf(pair[0]);long value=Long.parseLong(pair[1]);
            if(d.facts.containsKey(key)||value< -10_000_000_000L||value>10_000_000_000L)throw new IllegalArgumentException("receipt_fact");
            d.facts.put(key,value);
        }
        // Byte-exact canonical serialization eliminates duplicate, unordered
        // or noncanonical representations in a potentially corrupted file.
        if(!java.util.Arrays.equals(data,d.receipt(outcome,durable)))throw new IllegalArgumentException("receipt_noncanonical");
        return "Last stopped UI result: "+outcome.name()+"\nObserved journal state: "+durable.name()+"\n"+d.display();
    }
    synchronized String brief(){return first==null?"Phase: "+step.name():"First hold: "+firstAt.name()+" / "+first.name();}
    synchronized String display(){
        StringBuilder t=new StringBuilder("Phase: ").append(step.name());
        if(first!=null)t.append("\nFirst hold: ").append(firstAt.name()).append(" / ").append(first.name());
        if(last!=null&& (first!=last||firstAt!=lastAt))t.append("\nLast hold: ").append(lastAt.name()).append(" / ").append(last.name());
        for(Map.Entry<Fact,Long> entry:facts.entrySet())t.append("\n").append(entry.getKey().name()).append(": ").append(entry.getValue());
        return t.toString();
    }
}
