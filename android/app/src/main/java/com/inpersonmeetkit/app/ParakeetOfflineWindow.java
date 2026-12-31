package com.inpersonmeetkit.app;

import java.io.IOException;
import java.nio.CharBuffer;
import java.nio.charset.*;
import java.util.Arrays;

/** Inert one-window contract for a future qualified OFFLINE transducer.
 * Not a segmentation algorithm, model selector, normal-capture or authority
 * provider. No window may be inferred from a longer recording here. */
final class ParakeetOfflineWindow {
    static final int SAMPLE_RATE=16000,CHANNELS=1,MAX_SECONDS=30,MAX_SAMPLES=SAMPLE_RATE*MAX_SECONDS;
    static final int READ_CHUNK=8192,MAX_TOKENS=4096,MAX_TEXT_BYTES=65536,MAX_TOKEN_BYTES=256;
    static final long MAX_ORIGINAL_SAMPLES=15L*60*SAMPLE_RATE;

    static final class Window {
        final long startSample;final int samples;
        Window(int sampleRate,int channels,long start,long count)throws IOException{
            need(sampleRate==SAMPLE_RATE&&channels==CHANNELS,"offline_pcm_format");
            need(start>=0&&count>0&&count<=MAX_SAMPLES&&start<=MAX_ORIGINAL_SAMPLES-count,"offline_window_bound");
            startSample=start;samples=(int)count;
        }
        double duration(){return samples/(double)SAMPLE_RATE;}
    }
    interface Source extends AutoCloseable {
        /** Exact selected mono float PCM only. -1 EOF, positive count <=limit. */
        int read(float[] buffer,int limit)throws Exception;
        void close()throws Exception;
    }
    interface Fence {void check()throws Exception;}
    interface Engine extends AutoCloseable {
        /** Exactly one complete bounded window, no arbitrary language/model input.
         * May be synchronous; caller cannot claim forced native cancellation. */
        Raw decode(float[] exactSamples,int sampleRate)throws Exception;
        void close()throws Exception;
    }
    interface Factory {Engine open()throws Exception;}
    static final class Raw {
        final String text;final String[] tokens;final double[] starts;
        Raw(String text,String[] tokens,double[] starts){this.text=text;this.tokens=tokens;this.starts=starts;}
    }
    static final class Result {
        final Window window;final String text;final boolean noSpeech;
        private final String[] tokens;private final double[] starts;
        private Result(Window w,String t,String[] a,double[] b){window=w;text=t;tokens=a.clone();starts=b.clone();noSpeech=t.trim().isEmpty();}
        String[] tokens(){return tokens.clone();}
        double[] tokenStartSecondsInWindow(){return starts.clone();}
        /** Exact additive offset only; no word grouping, end, confidence or
         * speaker assignment asserted by this raw-start-only result. */
        double tokenStartSecondsInOriginal(int i){return window.startSample/(double)SAMPLE_RATE+starts[i];}
    }
    private static void need(boolean ok,String reason)throws IOException{if(!ok)throw new IOException(reason);}
    private static void validText(String s,int max)throws Exception{
        need(s!=null,"offline_text_missing");need(s.length()<=max,"offline_text_bound");
        int n=StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT)
                .onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(s)).remaining();
        need(n<=max,"offline_text_bound");
        for(int i=0;i<s.length();i++)need(!Character.isISOControl(s.charAt(i))||s.charAt(i)=='\n'||s.charAt(i)=='\r'||s.charAt(i)=='\t',"offline_text_control");
    }
    private static Result validate(Window w,Raw raw,boolean signal)throws Exception{
        need(raw!=null&&raw.tokens!=null&&raw.starts!=null,"offline_raw_missing");
        validText(raw.text,MAX_TEXT_BYTES);need(raw.tokens.length==raw.starts.length&&raw.tokens.length<=MAX_TOKENS,"offline_timestamp_count");
        String[] tokens=raw.tokens.clone();double[] starts=raw.starts.clone();
        boolean empty=raw.text.trim().isEmpty();
        need(empty==(tokens.length==0),"offline_text_token_mismatch");
        need(signal||empty,"offline_digital_silence_words"); // not an acoustic VAD or confidence assertion
        double previous=-1;
        for(int i=0;i<tokens.length;i++){
            String token=tokens[i];validText(token,MAX_TOKEN_BYTES);need(!token.isEmpty(),"offline_token_empty");
            double start=starts[i];need(Double.isFinite(start)&&start>=0&&start>=previous&&start<=w.duration(),"offline_timestamp_range");
            previous=start;
        }
        return new Result(w,raw.text,tokens,starts);
    }
    /** Ownership of a valid supplied source transfers on entry. The source and
     * opened engine are always closed before a result may escape. Fences before
     * and after reads/decode/close ensure a stale or canceled synchronous decode
     * cannot publish a late result. No retries or external transfer. */
    static Result run(Window window,Source source,Factory factory,Fence fence)throws Exception{
        need(window!=null&&source!=null&&factory!=null&&fence!=null,"offline_window_dependencies");
        float[] exact=null,chunk=null;Result result;
        try(Source input=source){
            fence.check();exact=new float[window.samples];chunk=new float[READ_CHUNK];int offset=0;boolean signal=false;
            while(offset<exact.length){
                int limit=Math.min(chunk.length,exact.length-offset);fence.check();int n=input.read(chunk,limit);fence.check();
                need(n>0&&n<=limit,"offline_pcm_short_or_invalid");
                for(int i=0;i<n;i++){float v=chunk[i];need(Float.isFinite(v)&&v>=-1f&&v<=1f,"offline_pcm_sample");exact[offset++]=v;signal|=v!=0f;}
            }
            fence.check();int extra=input.read(chunk,1);fence.check();need(extra==-1,"offline_pcm_extra");
            try(Engine engine=factory.open()){
                need(engine!=null,"offline_engine_unavailable");fence.check();
                Raw raw=engine.decode(exact,SAMPLE_RATE);fence.check();
                result=validate(window,raw,signal);fence.check();
            }
            fence.check();
        }finally{if(exact!=null)Arrays.fill(exact,0f);if(chunk!=null)Arrays.fill(chunk,0f);}
        fence.check();return result;
    }
}

