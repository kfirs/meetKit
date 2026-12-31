package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class ParakeetMeetingWindowsTest {
    static int checks;
    static final int R=16000;
    interface Throwing {void run()throws Exception;}
    static void check(boolean x){checks++;if(!x)throw new AssertionError("check "+checks);}
    static void deny(String reason,Throwing x)throws Exception{
        checks++;try{x.run();throw new AssertionError("expected "+reason);}catch(IOException e){if(!reason.equals(e.getMessage()))throw e;}
    }
    static String hex(byte[] a){StringBuilder b=new StringBuilder();for(byte v:a)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
    static String pin(long n,float value)throws Exception{
        MessageDigest md=MessageDigest.getInstance("SHA-256");byte[] block=new byte[32768];ByteBuffer b=ByteBuffer.wrap(block).order(ByteOrder.LITTLE_ENDIAN);
        while(b.remaining()>0)b.putFloat(value);
        for(long i=0;i<n;){int count=(int)Math.min(n-i,block.length/4);md.update(block,0,count*4);i+=count;}return hex(md.digest());
    }
    static class Source implements ParakeetOfflineWindow.Source {
        final long n;final float value;long offset;int closes;boolean extra,failClose;
        Source(long n,float v){this.n=n;value=v;}
        public int read(float[] out,int limit){if(offset==n){if(extra){extra=false;out[0]=0;return 1;}return -1;}
            int count=(int)Math.min(Math.min(n-offset,limit),257);Arrays.fill(out,0,count,value);offset+=count;return count;}
        public void close()throws IOException{closes++;if(failClose)throw new IOException("source_close");}
    }
    static ParakeetOfflineWindow.Raw raw(String[] t,double...ts){return new ParakeetOfflineWindow.Raw(String.join("",t).trim(),t,ts);}
    static class Factory implements ParakeetOfflineWindow.Factory{
        final List<ParakeetOfflineWindow.Raw> input;int opens,closes;boolean failClose;CountDownLatch entered,release;
        Factory(ParakeetOfflineWindow.Raw...r){input=Arrays.asList(r);}
        public ParakeetOfflineWindow.Engine open(){final int i=opens++;
            return new ParakeetOfflineWindow.Engine(){
                public ParakeetOfflineWindow.Raw decode(float[] a,int rate)throws Exception{
                    check(rate==R&&a.length>0&&a.length<=30*R);
                    if(entered!=null){entered.countDown();if(!release.await(5,TimeUnit.SECONDS))throw new IOException("test_timeout");}
                    return input.get(i);
                }
                public void close()throws IOException{closes++;if(failClose)throw new IOException("engine_close");}
            };
        }
    }
    static ParakeetMeetingWindows.Result run(long n,float value,boolean draft,Factory f)throws Exception{
        Source s=new Source(n,value);ParakeetMeetingWindows.Result r=draft?
            ParakeetMeetingWindows.runDraft(n,pin(n,value),s,f,()->{}):
            ParakeetMeetingWindows.run(n,pin(n,value),s,f,()->{});
        check(s.offset==n&&s.closes==1&&f.closes==f.opens);return r;
    }
    static void mainChecks()throws Exception{
        ParakeetOfflineWindow.Raw a=raw(new String[]{" Hello"," world"," seam"},1,4,27),b=raw(new String[]{" seam"," next"},2.08,8);
        ParakeetMeetingWindows.Result good=run(40L*R,.1f,false,new Factory(a,b));
        check(good.wholeMeetingConsensus&&good.unresolved.isEmpty());check(good.text.equals("Hello world seam next"));
        check(good.windows.size()==2&&good.windows.get(0).start==0&&good.windows.get(0).samples==30*R&&good.windows.get(1).start==25L*R&&good.windows.get(1).samples==15*R);
        check(good.tokens.size()==4&&good.tokens.get(2).originalStart==27&&good.tokens.get(2).agreeingWindow==1&&good.tokens.get(2).agreeingIndex==0);
        check(good.pcmSha256.equals(pin(40L*R,.1f)));check(good.provenanceSha256.equals(run(40L*R,.1f,false,new Factory(a,b)).provenanceSha256));
        check(!good.provenanceSha256.equals(run(40L*R,.1f,true,new Factory(a,b)).provenanceSha256));
        ParakeetOfflineWindow.Raw other=raw(new String[]{" alternative"," next"},2,8);
        deny("meeting_overlap_disagreement",()->run(40L*R,.1f,false,new Factory(a,other)));
        ParakeetMeetingWindows.Result draft=run(40L*R,.1f,true,new Factory(a,other));
        check(!draft.wholeMeetingConsensus&&draft.text==null&&draft.unresolved.size()==1&&draft.tokens.size()==3);
        ParakeetMeetingWindows.Unresolved u=draft.unresolved.get(0);
        check(u.afterResolvedTokens==2&&u.overlapStartSample==25L*R&&u.overlapEndSample==30L*R);
        check(u.left.size()==1&&u.left.get(0).value.equals(" seam")&&u.left.get(0).index==2);
        check(u.right.size()==1&&u.right.get(0).value.equals(" alternative")&&u.right.get(0).window==1);
        check(draft.tokens.get(2).value.equals(" next"));
        check(draft.displayParts.size()==3&&draft.displayParts.get(0).kind==ParakeetMeetingWindows.DisplayPart.Kind.STABLE_TOKEN_FRAGMENTS&&draft.displayParts.get(0).stableText.equals(" Hello world"));
        check(draft.displayParts.get(1).kind==ParakeetMeetingWindows.DisplayPart.Kind.UNRESOLVED_OVERLAP&&draft.displayParts.get(1).stableText==null
                &&draft.displayParts.get(1).leftAlternative.equals(" seam")&&draft.displayParts.get(1).rightAlternative.equals(" alternative"));
        check(draft.displayParts.get(2).stableText.equals(" next"));
        check(draft.provenanceSha256.equals(run(40L*R,.1f,true,new Factory(a,other)).provenanceSha256));
        check(!draft.provenanceSha256.equals(run(40L*R,.1f,true,new Factory(a,raw(new String[]{" diff"," next"},2,8))).provenanceSha256));
        try{u.left.clear();throw new AssertionError();}catch(UnsupportedOperationException expected){checks++;}
        try{draft.tokens.clear();throw new AssertionError();}catch(UnsupportedOperationException expected){checks++;}
        ParakeetOfflineWindow.Raw fewer=raw(new String[]{" next"},8);
        deny("meeting_overlap_count",()->run(40L*R,.1f,false,new Factory(a,fewer)));
        ParakeetMeetingWindows.Result missing=run(40L*R,.1f,true,new Factory(a,fewer));
        check(missing.unresolved.get(0).right.isEmpty()&&missing.unresolved.get(0).left.size()==1);
        ParakeetOfflineWindow.Raw jitter=raw(new String[]{" seam"," next"},2.4,8);
        deny("meeting_overlap_disagreement",()->run(40L*R,.1f,false,new Factory(a,jitter)));
        ParakeetOfflineWindow.Raw empty=raw(new String[]{});
        ParakeetMeetingWindows.Result zero=run(40L*R,0f,false,new Factory(empty,empty));
        check(zero.wholeMeetingConsensus&&zero.text.isEmpty()&&zero.windows.size()==2);
        deny("meeting_overlap_empty_signal",()->run(40L*R,.001f,false,new Factory(empty,empty)));
        ParakeetMeetingWindows.Result uncertain=run(40L*R,.001f,true,new Factory(empty,empty));
        check(uncertain.text==null&&uncertain.unresolved.get(0).left.isEmpty()&&uncertain.unresolved.get(0).right.isEmpty());
        // Two unresolved seams and repeated words must retain each exact
        // observed raw fragment once, with no fabricated deduplication.
        ParakeetOfflineWindow.Raw middle=raw(new String[]{" different"," same"," same"," tail"},2,10,11,27);
        ParakeetOfflineWindow.Raw last=raw(new String[]{" wrong"," final"},2,6);
        ParakeetMeetingWindows.Result twice=run(60L*R,.1f,true,new Factory(a,middle,last));
        check(twice.windows.size()==3&&twice.unresolved.size()==2&&twice.tokens.size()==5);
        check(twice.unresolved.get(0).afterResolvedTokens==2&&twice.unresolved.get(1).afterResolvedTokens==4);
        check(twice.tokens.get(2).value.equals(" same")&&twice.tokens.get(3).value.equals(" same"));
        check(twice.unresolved.get(1).left.get(0).value.equals(" tail")&&twice.unresolved.get(1).right.get(0).value.equals(" wrong"));
        // Every raw token occurs in one stable token, one alternative or an
        // exact corroborating reference. No unmatched token silently discarded.
        Set<String> seen=new HashSet<>();
        for(ParakeetMeetingWindows.Token x:twice.tokens)check(seen.add(x.window+":"+x.index));
        for(ParakeetMeetingWindows.Unresolved z:twice.unresolved)for(List<ParakeetMeetingWindows.Token> side:Arrays.asList(z.left,z.right))for(ParakeetMeetingWindows.Token x:side)check(seen.add(x.window+":"+x.index));
        check(seen.size()==a.tokens.length+middle.tokens.length+last.tokens.length);
        // A unique exact center anchor is salvaged, both disagreeing edge
        // fragments remain explicit; no arbitrary left/right choice.
        ParakeetOfflineWindow.Raw centerL=raw(new String[]{" before"," Left"," one"," two"," three"," tail"},1,25.2,26,26.3,26.6,29),
            centerR=raw(new String[]{" Right"," one"," two"," three"," different"," after"},.2,1.05,1.35,1.65,4,9);
        ParakeetMeetingWindows.Result center=run(40L*R,.1f,true,new Factory(centerL,centerR));
        check(center.text==null&&center.unresolved.size()==2&&center.tokens.size()==5&&center.displayParts.size()==5);
        check(center.unresolved.get(0).left.get(0).value.equals(" Left")&&center.unresolved.get(0).right.get(0).value.equals(" Right"));
        check(center.tokens.get(1).value.equals(" one")&&center.tokens.get(1).agreeingWindow==1&&center.tokens.get(3).value.equals(" three"));
        check(center.unresolved.get(1).left.get(0).value.equals(" tail")&&center.unresolved.get(1).right.get(0).value.equals(" different"));
        check(center.displayParts.get(2).stableText.equals(" one two three"));
        // Repeated equally long disjoint anchors are not guessed.
        ParakeetOfflineWindow.Raw tieL=raw(new String[]{" before"," one"," two"," three"," x"," one"," two"," three"," tail"},1,25.2,25.5,25.8,26,27,27.3,27.6,29),
            tieR=raw(new String[]{" one"," two"," three"," y"," one"," two"," three"," z"," after"},.2,.5,.8,1,2,2.3,2.6,4,9);
        ParakeetMeetingWindows.Result tie=run(40L*R,.1f,true,new Factory(tieL,tieR));
        check(tie.unresolved.size()==1&&tie.tokens.size()==2&&tie.unresolved.get(0).left.size()==8&&tie.unresolved.get(0).right.size()==8);
        Source bad=new Source(R,.1f);deny("meeting_pcm_digest",()->ParakeetMeetingWindows.run(R,pin(R,.2f),bad,new Factory(empty),()->{}));check(bad.closes==1);
        Source extra=new Source(R,.1f);extra.extra=true;deny("meeting_pcm_extra",()->ParakeetMeetingWindows.runDraft(R,pin(R,.1f),extra,new Factory(empty),()->{}));check(extra.closes==1);
        Source shortSource=new Source(R-1,.1f);deny("meeting_pcm_short_or_invalid",()->ParakeetMeetingWindows.run(R,pin(R,.1f),shortSource,new Factory(empty),()->{}));check(shortSource.closes==1);
        Source invalid=new Source(R,Float.NaN);deny("meeting_pcm_sample",()->ParakeetMeetingWindows.run(R,pin(R,.1f),invalid,new Factory(empty),()->{}));check(invalid.closes==1);
        Source lc=new Source(R,.1f);lc.failClose=true;deny("source_close",()->ParakeetMeetingWindows.run(R,pin(R,.1f),lc,new Factory(empty),()->{}));
        Factory ec=new Factory(empty);ec.failClose=true;deny("engine_close",()->run(R,.1f,true,ec));check(ec.closes==1);
        deny("meeting_token_render_mismatch",()->run(R,.1f,true,new Factory(new ParakeetOfflineWindow.Raw("other",new String[]{" text"},new double[]{0}))));
        Source huge=new Source(1,0);deny("meeting_pcm_bound",()->ParakeetMeetingWindows.run(901L*R,pin(1,0),huge,new Factory(empty),()->{}));check(huge.closes==1);
        Source canceled=new Source(R,.1f);Factory blocking=new Factory(empty);blocking.entered=new CountDownLatch(1);blocking.release=new CountDownLatch(1);AtomicBoolean cancel=new AtomicBoolean();
        ExecutorService pool=Executors.newSingleThreadExecutor();try{
            Future<?> f=pool.submit(()->{try{ParakeetMeetingWindows.runDraft(R,pin(R,.1f),canceled,blocking,()->{if(cancel.get())throw new IOException("cancelled");});throw new AssertionError("late result");}catch(IOException e){if(!"cancelled".equals(e.getMessage()))throw new RuntimeException(e);}catch(Exception e){throw new RuntimeException(e);}});
            check(blocking.entered.await(5,TimeUnit.SECONDS));cancel.set(true);blocking.release.countDown();f.get(5,TimeUnit.SECONDS);check(canceled.closes==1&&blocking.closes==1);
        }finally{blocking.release.countDown();pool.shutdownNow();}
        // Exact 15 minute coverage, final partial window, zero overlaps; no
        // allocation proportional to total PCM length.
        ParakeetOfflineWindow.Raw[] all=new ParakeetOfflineWindow.Raw[36];Arrays.fill(all,empty);
        ParakeetMeetingWindows.Result max=run(900L*R,0f,false,new Factory(all));
        check(max.windows.size()==36&&max.windows.get(35).start==875L*R&&max.windows.get(35).samples==25*R);
    }
    public static void main(String[] args)throws Exception{mainChecks();System.out.println("meeting windows checks "+checks);}
}
