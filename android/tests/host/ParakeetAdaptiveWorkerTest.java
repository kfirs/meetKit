package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.*;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

public final class ParakeetAdaptiveWorkerTest {
    static final int R=16000,W=30*R,MIN=20*R,SHORT=6400;
    static int checks;
    interface Run{void run()throws Exception;}
    static void ok(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    static void deny(String why,Run r)throws Exception{checks++;try{r.run();throw new AssertionError("expected "+why);}catch(IOException e){if(!why.equals(e.getMessage()))throw e;}}
    static float sample(long i){return (float)((i%65521)-32760)/32768f;}
    static String hex(byte[] a){StringBuilder b=new StringBuilder();for(byte v:a)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
    static String pin(long start,long count)throws Exception{
        MessageDigest md=MessageDigest.getInstance("SHA-256");ByteBuffer b=ByteBuffer.allocate(32768).order(ByteOrder.LITTLE_ENDIAN);
        for(long i=0;i<count;i++){if(!b.hasRemaining()){md.update(b.array());b.clear();}b.putFloat(sample(start+i));}md.update(b.array(),0,b.position());return hex(md.digest());
    }
    static class Source implements ParakeetOfflineWindow.Source {
        final long count;long read;int close,EOF;boolean extra,failClose;
        Source(long n){count=n;}
        public int read(float[] a,int n){if(read==count){if(extra){extra=false;a[0]=0;return 1;}EOF++;return -1;}
            int k=(int)Math.min(Math.min(count-read,n),503);for(int i=0;i<k;i++)a[i]=sample(read++);return k;}
        public void close()throws IOException{close++;if(failClose)throw new IOException("source_close");}
    }
    static class Strategy implements ParakeetMeetingWindows.WindowStrategy {
        final List<ParakeetMeetingWindows.Cut> cuts;int called;boolean mutate;float[] lastCopy;String id="test-explicit-v1";
        Strategy(ParakeetMeetingWindows.Cut... c){cuts=Arrays.asList(c);}
        public String version(){return id;}
        public ParakeetMeetingWindows.Cut choose(float[] a,ParakeetOfflineWindow.Fence f)throws Exception{f.check();lastCopy=a;ParakeetMeetingWindows.Cut c=cuts.get(called++%cuts.size());if(mutate)Arrays.fill(a,Float.NaN);return c;}
    }
    static class Factory implements ParakeetOfflineWindow.Factory{
        final List<long[]> geometry;final List<ParakeetOfflineWindow.Raw> raw;int opened,closed;CountDownLatch entered,release;boolean failClose;
        Factory(List<long[]> g,List<ParakeetOfflineWindow.Raw> r){geometry=g;raw=r;}
        public ParakeetOfflineWindow.Engine open(){final int i=opened++;
            return new ParakeetOfflineWindow.Engine(){
                public ParakeetOfflineWindow.Raw decode(float[] a,int rate)throws Exception{
                    long[] g=geometry.get(i);ok(rate==R&&a.length==g[1]);
                    for(int j=0;j<a.length;j++)if(a[j]!=sample(g[0]+j))throw new IOException("pcm_reconstruction");
                    if(entered!=null){entered.countDown();if(!release.await(6,TimeUnit.SECONDS))throw new IOException("test_timeout");}
                    return raw.isEmpty()?new ParakeetOfflineWindow.Raw("",new String[0],new double[0]):raw.get(i);
                }
                public void close()throws IOException{closed++;if(failClose)throw new IOException("engine_close");}
            };
        }
    }
    static List<long[]> geometry(long samples,ParakeetMeetingWindows.Cut... cuts){
        List<long[]> out=new ArrayList<>();long s=0;int i=0;
        while(s<samples){long available=Math.min(W,samples-s);if(s+available==samples){out.add(new long[]{s,available});break;}
            ParakeetMeetingWindows.Cut c=cuts[i++%cuts.length];out.add(new long[]{s,c.endOffset});s+=c.nextOffset;}
        return out;
    }
    static ParakeetMeetingWindows.Result run(long samples,Source s,Factory f,Strategy g)throws Exception{
        return ParakeetMeetingWindows.runAdaptiveDraft(samples,pin(0,samples),s,f,()->{},g);
    }
    static ParakeetOfflineWindow.Raw raw(String[] t,double...d){return new ParakeetOfflineWindow.Raw(String.join("",t).trim(),t,d);}
    static void verify(ParakeetMeetingWindows.Result r,Source s,Factory f,List<long[]> g)throws Exception{
        ok(s.read==r.samples&&s.EOF==1&&s.close==1&&f.opened==g.size()&&f.closed==g.size()&&r.windows.size()==g.size());
        ok(r.pcmSha256.equals(pin(0,r.samples))&&r.schema.equals(ParakeetMeetingWindows.ADAPTIVE_SCHEMA));
        long end=0;
        for(int i=0;i<g.size();i++){
            ParakeetMeetingWindows.WindowReceipt x=r.windows.get(i);long[] y=g.get(i);
            ok(x.start==y[0]&&x.samples==y[1]&&x.start<=end&&x.start+x.samples>end);
            ok(x.pcmSha256.equals(pin(x.start,x.samples))&&x.readThrough>=x.start+x.samples&&x.readThrough<=r.samples);
            ok(x.nextStart==(i+1==g.size()?r.samples:g.get(i+1)[0]));
            end=x.start+x.samples;
        }ok(end==r.samples);
    }
    public static void main(String[] args)throws Exception{
        ParakeetMeetingWindows.Cut early=new ParakeetMeetingWindows.Cut(MIN,MIN+SHORT,true),
            later=new ParakeetMeetingWindows.Cut(27*R,27*R+SHORT,true),
            fixed=new ParakeetMeetingWindows.Cut(25*R,W,false);
        long n=90L*R+31;List<long[]> g=geometry(n,early,later,fixed);
        Source s=new Source(n);Factory f=new Factory(g,Collections.emptyList());Strategy plan=new Strategy(early,later,fixed);plan.mutate=true;
        ParakeetMeetingWindows.Result r=run(n,s,f,plan);verify(r,s,f,g);
        ok(r.windows.get(0).readThrough==30L*R&&r.windows.get(0).nextStart==20L*R&&r.windows.get(0).samples==326400);
        ok(r.windows.get(1).readThrough==50L*R&&r.windows.get(1).start==20L*R&&r.windows.get(1).cutKind.equals("preferred"));
        ok(r.windows.get(2).cutKind.equals("fixed")&&r.windows.get(r.windows.size()-1).cutKind.equals("final"));
        ok(plan.lastCopy!=null);for(float v:plan.lastCopy)if(v!=0f)throw new AssertionError("proposal not cleared");
        // Nonzero source with both-empty overlap is explicitly unresolved.
        ok(r.reviewOnly&&!r.wholeMeetingConsensus&&r.text==null&&r.unresolved.size()==g.size()-1);
        ok(r.displayParts.size()==r.unresolved.size()&&r.displayParts.get(0).kind==ParakeetMeetingWindows.DisplayPart.Kind.UNRESOLVED_OVERLAP);
        ParakeetMeetingWindows.Result again=run(n,new Source(n),new Factory(g,Collections.emptyList()),new Strategy(early,later,fixed));
        ok(again.provenanceSha256.equals(r.provenanceSha256));
        Strategy difference=new Strategy(early,later,fixed);difference.id="test-explicit-v2";
        ok(!run(n,new Source(n),new Factory(g,Collections.emptyList()),difference).provenanceSha256.equals(r.provenanceSha256));
        // Readable stable portions + both actual conflicting overlap fragments.
        long small=35L*R;List<long[]> two=geometry(small,early);
        ParakeetOfflineWindow.Raw a=raw(new String[]{" Before"," left"},1,20.2),b=raw(new String[]{" right"," after"},.2,9);
        ParakeetMeetingWindows.Result draft=run(small,new Source(small),new Factory(two,Arrays.asList(a,b)),new Strategy(early));
        ok(draft.text==null&&draft.displayParts.size()==3&&draft.displayParts.get(0).stableText.equals(" Before"));
        ok(draft.displayParts.get(1).leftAlternative.equals(" left")&&draft.displayParts.get(1).rightAlternative.equals(" right"));
        ok(draft.displayParts.get(2).stableText.equals(" after")&&draft.unresolved.get(0).overlapEndSample-draft.unresolved.get(0).overlapStartSample==SHORT);
        // Actual overlap is exact digital zero while retained read-ahead
        // beyond previous decoded endpoint is nonzero. Only overlap decides
        // empty-consensus, never all retained read-ahead.
        Source zeroOverlap=new Source(small){
            @Override public int read(float[] out,int n){
                long before=read;int got=super.read(out,n);
                for(int i=0;i<got;i++)if(before+i>=MIN&&before+i<MIN+SHORT)out[i]=0;
                return got;
            }
        };
        MessageDigest zm=MessageDigest.getInstance("SHA-256");ByteBuffer zb=ByteBuffer.allocate(32768).order(ByteOrder.LITTLE_ENDIAN);
        for(long i=0;i<small;i++){if(!zb.hasRemaining()){zm.update(zb.array());zb.clear();}zb.putFloat(i>=MIN&&i<MIN+SHORT?0:sample(i));}
        zm.update(zb.array(),0,zb.position());final int[] zi={0},zc={0};
        ParakeetMeetingWindows.Result z=ParakeetMeetingWindows.runAdaptiveDraft(small,hex(zm.digest()),zeroOverlap,()->{
            final long[] geom=two.get(zi[0]++);
            return new ParakeetOfflineWindow.Engine(){
                public ParakeetOfflineWindow.Raw decode(float[] a,int sr)throws IOException{
                    for(int j=0;j<a.length;j++){long k=geom[0]+j;float v=k>=MIN&&k<MIN+SHORT?0:sample(k);
                        if(a[j]!=v)throw new IOException("actual_overlap_reconstruction");}
                    return new ParakeetOfflineWindow.Raw("",new String[0],new double[0]);
                }
                public void close(){zc[0]++;}
            };
        },()->{},new Strategy(early));
        ok(z.wholeMeetingConsensus&&z.reviewOnly&&z.unresolved.isEmpty()&&z.text.isEmpty());
        ok(z.windows.get(0).readThrough==W&&z.windows.get(0).samples==MIN+SHORT&&zi[0]==2&&zc[0]==2&&zeroOverlap.close==1);
        // 45-window worst-case 15m exact source, true partial final.
        long max=900L*R;List<long[]> full=geometry(max,early);Source ms=new Source(max);Factory mf=new Factory(full,Collections.emptyList());
        ParakeetMeetingWindows.Result mr=run(max,ms,mf,new Strategy(early));verify(mr,ms,mf,full);
        ok(mr.windows.size()==45&&mr.windows.get(44).start==880L*R&&mr.windows.get(44).samples==20*R);
        // Invalid plans cannot turn a short or unbounded gap into approved coverage.
        for(ParakeetMeetingWindows.Cut c:Arrays.asList(new ParakeetMeetingWindows.Cut(MIN-1,MIN+SHORT,true),
            new ParakeetMeetingWindows.Cut(MIN,MIN+SHORT-1,true),new ParakeetMeetingWindows.Cut(MIN,W,true),
            new ParakeetMeetingWindows.Cut(25*R,W+1,true),new ParakeetMeetingWindows.Cut(W,W,true))){
            Source bad=new Source(small);Factory no=new Factory(two,Collections.emptyList());
            deny("meeting_strategy_geometry",()->run(small,bad,no,new Strategy(c)));ok(bad.close==1&&no.opened==0);
        }
        Source badFallback=new Source(small);deny("meeting_strategy_fallback",()->run(small,badFallback,new Factory(two,Collections.emptyList()),new Strategy(new ParakeetMeetingWindows.Cut(MIN,MIN+SHORT,false))));ok(badFallback.close==1);
        Source badVersion=new Source(small);Strategy v=new Strategy(early);v.id="bad version";deny("meeting_strategy_version",()->run(small,badVersion,new Factory(two,Collections.emptyList()),v));ok(badVersion.close==1&&badVersion.read==0);
        Source extra=new Source(small);extra.extra=true;deny("meeting_pcm_extra",()->run(small,extra,new Factory(two,Collections.emptyList()),new Strategy(early)));ok(extra.close==1);
        Source wrongPin=new Source(small);deny("meeting_pcm_digest",()->ParakeetMeetingWindows.runAdaptiveDraft(small,pin(1,small),wrongPin,new Factory(two,Collections.emptyList()),()->{},new Strategy(early)));ok(wrongPin.close==1);
        Source closeFail=new Source(small);closeFail.failClose=true;deny("source_close",()->run(small,closeFail,new Factory(two,Collections.emptyList()),new Strategy(early)));
        Source engineFail=new Source(small);Factory badEngine=new Factory(two,Collections.emptyList());badEngine.failClose=true;deny("engine_close",()->run(small,engineFail,badEngine,new Strategy(early)));ok(engineFail.close==1&&badEngine.closed==1);
        Source canceled=new Source(small);Factory blocked=new Factory(two,Collections.emptyList());blocked.entered=new CountDownLatch(1);blocked.release=new CountDownLatch(1);AtomicBoolean cancel=new AtomicBoolean();
        ExecutorService pool=Executors.newSingleThreadExecutor();
        try{
            Future<?> future=pool.submit(()->{try{ParakeetMeetingWindows.runAdaptiveDraft(small,pin(0,small),canceled,blocked,()->{if(cancel.get())throw new IOException("canceled");},new Strategy(early));throw new AssertionError("late result");}catch(IOException e){if(!"canceled".equals(e.getMessage()))throw new RuntimeException(e);}catch(Exception e){throw new RuntimeException(e);}});
            ok(blocked.entered.await(6,TimeUnit.SECONDS));cancel.set(true);blocked.release.countDown();future.get(6,TimeUnit.SECONDS);ok(canceled.close==1&&blocked.closed==1&&blocked.opened==1);
        }finally{blocked.release.countDown();pool.shutdownNow();}
        // Strategy failure/cancel while read-ahead owns source, no engine opened.
        Source cutCanceled=new Source(small);Factory none=new Factory(two,Collections.emptyList());final float[][] held={null};
        deny("cut_cancel",()->ParakeetMeetingWindows.runAdaptiveDraft(small,pin(0,small),cutCanceled,none,()->{},new ParakeetMeetingWindows.WindowStrategy(){
            public String version(){return "test-cut-cancel";}
            public ParakeetMeetingWindows.Cut choose(float[] a,ParakeetOfflineWindow.Fence f)throws IOException{held[0]=a;throw new IOException("cut_cancel");}
        }));ok(cutCanceled.close==1&&none.opened==0&&cutCanceled.read==W&&held[0]!=null);for(float value:held[0])if(value!=0f)throw new AssertionError("failed cut copy not cleared");
        System.out.println("adaptive worker checks "+checks);
    }
}
