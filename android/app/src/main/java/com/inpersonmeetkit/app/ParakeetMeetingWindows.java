package com.inpersonmeetkit.app;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Inert, bounded PCM coverage and strict two-window reconciliation. No
 * authority, durable result, model select, VAD, segmentation of real recordings
 * or data transfer. Any disagreement denies the entire candidate result. */
final class ParakeetMeetingWindows {
    static final int RATE=ParakeetOfflineWindow.SAMPLE_RATE;
    static final int WINDOW=ParakeetOfflineWindow.MAX_SAMPLES,OVERLAP=5*RATE,STRIDE=WINDOW-OVERLAP;
    static final int MAX_WINDOWS=36,MAX_TOKENS=147456,MAX_TEXT=2*1024*1024;
    static final int MIN_ADVANCE=20*RATE,MIN_ADAPTIVE_OVERLAP=6400,MAX_ADAPTIVE_WINDOWS=45,MAX_ADAPTIVE_TOKENS=45*4096;
    static final double TIMESTAMP_TOLERANCE=.160001; // model frame granularity; not accuracy
    static final String SCHEMA="parakeet-pcm-overlap-v1",DRAFT_SCHEMA="parakeet-pcm-overlap-unresolved-v2",ADAPTIVE_SCHEMA="parakeet-pcm-adaptive-unresolved-v1";
    /** Explicit compiled-in strategy, no model selector or authority. Worker
     * validates all geometry and passes only a disposable copy of verified PCM. */
    interface WindowStrategy {
        String version();
        Cut choose(float[] exactValidatedThirtySeconds,ParakeetOfflineWindow.Fence fence)throws Exception;
    }
    static final class Cut {
        final int nextOffset,endOffset;final boolean preferred;
        Cut(int n,int e,boolean p){nextOffset=n;endOffset=e;preferred=p;}
    }
    static final class Token {
        final String value;final double originalStart;final int window,index;
        final int agreeingWindow,agreeingIndex;final double agreeingStart;
        private Token(String v,double s,int w,int i,int aw,int ai,double as){value=v;originalStart=s;window=w;index=i;agreeingWindow=aw;agreeingIndex=ai;agreeingStart=as;}
        Token agree(int w,int i,double s){return new Token(value,originalStart,window,index,w,i,s);}
    }
    static final class WindowReceipt {
        final long start,readThrough,nextStart;final int samples;final String pcmSha256,rawSha256,cutKind;final int tokens;
        private WindowReceipt(long s,int n,String p,String r,int t,long read,long next,String kind){start=s;samples=n;pcmSha256=p;rawSha256=r;tokens=t;readThrough=read;nextStart=next;cutKind=kind;}
    }
    /** Unresolved token fragments are exact alternatives, NOT words/ends or
     * corrections. afterResolvedTokens is an insertion position in tokens.
     * Both alternatives remain immutable and neither is selected. */
    static final class Unresolved {
        final int afterResolvedTokens;final long overlapStartSample,overlapEndSample;
        final String reason;final List<Token> left,right;
        private Unresolved(int p,long s,long e,String r,List<Token>a,List<Token>b){
            afterResolvedTokens=p;overlapStartSample=s;overlapEndSample=e;reason=r;
            left=Collections.unmodifiableList(new ArrayList<>(a));right=Collections.unmodifiableList(new ArrayList<>(b));
        }
    }
    /** Display-ready ordered local review parts. No flattening or guessed
     * alternative. Stable text consists of exact token fragments and can end
     * mid-word at an unresolved boundary. The app must show the seam as such. */
    static final class DisplayPart {
        enum Kind { STABLE_TOKEN_FRAGMENTS, UNRESOLVED_OVERLAP }
        final Kind kind;final String stableText,leftAlternative,rightAlternative;final Unresolved seam;
        private DisplayPart(String t){kind=Kind.STABLE_TOKEN_FRAGMENTS;stableText=t;leftAlternative=rightAlternative=null;seam=null;}
        private DisplayPart(Unresolved u){kind=Kind.UNRESOLVED_OVERLAP;stableText=null;leftAlternative=tokenText(u.left);rightAlternative=tokenText(u.right);seam=u;}
    }
    static final class Result {
        final long samples;final String pcmSha256,provenanceSha256,text,schema,strategyVersion;final boolean wholeMeetingConsensus,reviewOnly;
        final List<WindowReceipt> windows;final List<Token> tokens;final List<Unresolved> unresolved;final List<DisplayPart> displayParts;
        private Result(long s,String p,String d,String t,String version,String strategy,List<WindowReceipt>w,List<Token>x,List<Unresolved>u){
            samples=s;pcmSha256=p;provenanceSha256=d;text=t;schema=version;strategyVersion=strategy;wholeMeetingConsensus=u.isEmpty();reviewOnly=!SCHEMA.equals(version);unresolved=Collections.unmodifiableList(new ArrayList<>(u));
            windows=Collections.unmodifiableList(new ArrayList<>(w));tokens=Collections.unmodifiableList(new ArrayList<>(x));displayParts=display(x,u);
        }
    }
    /** Conservative salvage: only a unique longest consecutive mutually
     * unique same-token/time anchor. Bound all pair comparisons; on ambiguity
     * retain whole seam as alternatives. No word accuracy claimed. */
    private static int[] anchor(List<Token> a,List<Token> b){
        int[] match=new int[a.size()],leftCount=new int[a.size()],rightCount=new int[b.size()];
        Arrays.fill(match,-1);int lo=0,work=0;
        for(int i=0;i<a.size();i++){
            Token x=a.get(i);
            while(lo<b.size()&&b.get(lo).originalStart<x.originalStart-TIMESTAMP_TOLERANCE)lo++;
            for(int j=lo;j<b.size()&&b.get(j).originalStart<=x.originalStart+TIMESTAMP_TOLERANCE;j++){
                if(++work>65536)return null;
                if(x.value.equals(b.get(j).value)){
                    leftCount[i]++;rightCount[j]++;match[i]=j;
                }
            }
        }
        int bestLen=0,bestA=-1,bestB=-1,bestCount=0;
        for(int i=0;i<a.size();){
            int j=match[i];
            if(j<0||leftCount[i]!=1||rightCount[j]!=1){i++;continue;}
            int first=i,firstJ=j;i++;
            while(i<a.size()&&match[i]==firstJ+i-first&&leftCount[i]==1&&rightCount[match[i]]==1)i++;
            int n=i-first;
            boolean lexical=false;
            for(int k=first;k<i;k++){String v=a.get(k).value;if(v.startsWith(" ")&&v.length()>1&&Character.isLetterOrDigit(v.codePointAt(1)))lexical=true;}
            if(n<3||!lexical||a.get(i-1).originalStart-a.get(first).originalStart<.24)continue;
            if(n>bestLen){bestLen=n;bestA=first;bestB=firstJ;bestCount=1;}else if(n==bestLen)bestCount++;
        }
        return bestCount==1?new int[]{bestA,bestB,bestLen}:null;
    }
    private static void addUnresolved(List<Unresolved> u,int p,long start,long end,String reason,List<Token>a,List<Token>b){
        if(!a.isEmpty()||!b.isEmpty()||"meeting_overlap_empty_signal".equals(reason))u.add(new Unresolved(p,start,end,reason,a,b));
    }
    private static String tokenText(List<Token> t){StringBuilder s=new StringBuilder();for(Token x:t)s.append(x.value);return s.toString();}
    private static List<DisplayPart> display(List<Token> t,List<Unresolved> u){
        List<DisplayPart> out=new ArrayList<>();int from=0;
        for(Unresolved x:u){
            if(x.afterResolvedTokens>from)out.add(new DisplayPart(tokenText(t.subList(from,x.afterResolvedTokens))));
            out.add(new DisplayPart(x));from=x.afterResolvedTokens;
        }
        if(from<t.size())out.add(new DisplayPart(tokenText(t.subList(from,t.size()))));
        return Collections.unmodifiableList(out);
    }
    private static void need(boolean b,String reason)throws IOException{if(!b)throw new IOException(reason);}
    private static MessageDigest digest()throws Exception{return MessageDigest.getInstance("SHA-256");}
    private static String hex(byte[] a){StringBuilder b=new StringBuilder();for(byte v:a)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
    private static void number(MessageDigest md,long v){md.update(ByteBuffer.allocate(8).putLong(v).array());}
    private static void field(MessageDigest md,String s){byte[] a=s.getBytes(StandardCharsets.UTF_8);number(md,a.length);md.update(a);}
    private static void pcm(MessageDigest md,float[] a,int count,byte[] tmp){
        ByteBuffer b=ByteBuffer.wrap(tmp).order(ByteOrder.LITTLE_ENDIAN);
        for(int i=0;i<count;){b.clear();int n=Math.min(count-i,tmp.length/4);for(int j=0;j<n;j++)b.putInt(Float.floatToRawIntBits(a[i+j]));md.update(tmp,0,n*4);i+=n;}
    }
    private static boolean zero(float[] a,int n){for(int i=0;i<n;i++)if(a[i]!=0f)return false;return true;}
    private static String rawDigest(ParakeetOfflineWindow.Result r,String[] t,double[] times)throws Exception{
        MessageDigest md=digest();field(md,SCHEMA+"/raw");field(md,r.text);number(md,t.length);
        for(int i=0;i<t.length;i++){field(md,t[i]);number(md,Double.doubleToLongBits(times[i]));}return hex(md.digest());
    }
    private static String concatenate(String[] t){StringBuilder b=new StringBuilder();for(String v:t)b.append(v);return b.toString();}
    private static void tokenDigest(MessageDigest md,Token t){
        field(md,t.value);number(md,Double.doubleToLongBits(t.originalStart));number(md,t.window);number(md,t.index);
        number(md,t.agreeingWindow);number(md,t.agreeingIndex);number(md,Double.doubleToLongBits(t.agreeingStart));
    }
    /** Expected SHA is the independently supplied SHA-256 of all original
     * normalized float32 little-endian PCM bytes, not the compressed file hash.
     * The caller must still prove exact source/decoder/witness generation. */
    static Result run(long samples,String expectedPcmSha256,ParakeetOfflineWindow.Source source,
                      ParakeetOfflineWindow.Factory factory,ParakeetOfflineWindow.Fence fence)throws Exception{
        return runPolicy(samples,expectedPcmSha256,source,factory,fence,false,null);
    }
    /** Explicit draft path: preserve both exact raw alternatives for every
     * unresolved seam, not a best guess. Result.text is null on any such seam;
     * no caller may infer complete transcript or share unresolved contents. */
    static Result runDraft(long samples,String expectedPcmSha256,ParakeetOfflineWindow.Source source,
                           ParakeetOfflineWindow.Factory factory,ParakeetOfflineWindow.Fence fence)throws Exception{
        return runPolicy(samples,expectedPcmSha256,source,factory,fence,true,null);
    }
    /** Separately versioned adaptive review draft; no default/automatic use.
     * A strategy can propose geometry only, never speech deletion or selection. */
    static Result runAdaptiveDraft(long samples,String expectedPcmSha256,ParakeetOfflineWindow.Source source,
                           ParakeetOfflineWindow.Factory factory,ParakeetOfflineWindow.Fence fence,WindowStrategy strategy)throws Exception{
        need(strategy!=null,"meeting_strategy_missing");
        return runPolicy(samples,expectedPcmSha256,source,factory,fence,true,strategy);
    }
    private static Result runPolicy(long samples,String expectedPcmSha256,ParakeetOfflineWindow.Source source,
                      ParakeetOfflineWindow.Factory factory,ParakeetOfflineWindow.Fence fence,boolean draft,WindowStrategy strategy)throws Exception{
        need(source!=null&&factory!=null&&fence!=null,"meeting_dependencies");
        final boolean adaptive=strategy!=null;final String schema=adaptive?ADAPTIVE_SCHEMA:(draft?DRAFT_SCHEMA:SCHEMA);
        float[] buffer=null,chunk=null;byte[] tmp=null;Result result;
        try(ParakeetOfflineWindow.Source input=source){
            need(samples>0&&samples<=ParakeetOfflineWindow.MAX_ORIGINAL_SAMPLES,"meeting_pcm_bound");
            need(expectedPcmSha256!=null&&expectedPcmSha256.matches("[0-9a-f]{64}"),"meeting_pcm_pin");
            fence.check();String strategyVersion=adaptive?strategy.version():"fixed-30s-overlap-5s-v1";fence.check();
            need(strategyVersion!=null&&strategyVersion.matches("[a-z0-9][a-z0-9._-]{0,95}"),"meeting_strategy_version");
            buffer=new float[WINDOW];chunk=new float[ParakeetOfflineWindow.READ_CHUNK];tmp=new byte[chunk.length*4];
            List<WindowReceipt> receipts=new ArrayList<>();List<Token> merged=new ArrayList<>();List<Unresolved> unresolved=new ArrayList<>();long rawCount=0,rawBytes=0;
            MessageDigest original=digest();long start=0,read=0;int retained=0;
            String[] prevTokens=null;double[] prevTimes=null;long prevStart=0;int prevCount=0;
            while(start<samples){
                fence.check();int available=(int)Math.min(WINDOW,samples-start);
                need(receipts.size()<(adaptive?MAX_ADAPTIVE_WINDOWS:MAX_WINDOWS)&&retained<=available&&read==start+retained,"meeting_coverage");
                for(int offset=retained;offset<available;){
                    int limit=Math.min(chunk.length,available-offset);fence.check();int n=input.read(chunk,limit);fence.check();
                    need(n>0&&n<=limit,"meeting_pcm_short_or_invalid");
                    for(int i=0;i<n;i++){float v=chunk[i];need(Float.isFinite(v)&&v>=-1f&&v<=1f,"meeting_pcm_sample");buffer[offset+i]=v;}
                    pcm(original,chunk,n,tmp);read+=n;offset+=n;
                }
                // Read-ahead may extend beyond the selected decode endpoint.
                // Retain *all* buffered source from nextOffset onward, not only
                // the recognized overlap. Source/hash advance never rewinds.
                int count=available,nextOffset=0;String cutKind="final";
                boolean terminal=start+available==samples;
                if(!terminal){
                    need(available==WINDOW,"meeting_coverage");
                    if(adaptive){
                        Cut cut;float[] proposal=buffer.clone();
                        try{fence.check();cut=strategy.choose(proposal,fence);fence.check();}
                        finally{Arrays.fill(proposal,0f);}
                        need(cut!=null&&cut.nextOffset>=MIN_ADVANCE&&cut.endOffset<=available
                             &&cut.endOffset>cut.nextOffset
                             &&cut.endOffset-cut.nextOffset>=MIN_ADAPTIVE_OVERLAP
                             &&cut.endOffset-cut.nextOffset<=OVERLAP,"meeting_strategy_geometry");
                        need(cut.preferred||(cut.nextOffset==STRIDE&&cut.endOffset==WINDOW),"meeting_strategy_fallback");
                        count=cut.endOffset;nextOffset=cut.nextOffset;cutKind=cut.preferred?"preferred":"fixed";
                    }else{nextOffset=STRIDE;cutKind="fixed";}
                }
                if(receipts.size()>0)need(start+count>prevStart+prevCount,"meeting_coverage");
                MessageDigest wm=digest();pcm(wm,buffer,count,tmp);
                String windowSha=hex(wm.digest());
                final float[] exact=buffer;final int length=count;
                ParakeetOfflineWindow.Source view=new ParakeetOfflineWindow.Source(){
                    int offset;
                    public int read(float[] out,int limit){if(offset==length)return -1;int n=Math.min(limit,length-offset);System.arraycopy(exact,offset,out,0,n);offset+=n;return n;}
                    public void close(){}
                };
                ParakeetOfflineWindow.Result raw=ParakeetOfflineWindow.run(new ParakeetOfflineWindow.Window(RATE,1,start,count),view,factory,fence);
                String[] t=raw.tokens();double[] ts=raw.tokenStartSecondsInWindow();
                need(concatenate(t).trim().equals(raw.text.trim()),"meeting_token_render_mismatch");rawCount+=t.length;for(String token:t)rawBytes+=token.getBytes(StandardCharsets.UTF_8).length;need(rawCount<=(adaptive?MAX_ADAPTIVE_TOKENS:MAX_TOKENS)&&rawBytes<=MAX_TEXT,"meeting_raw_bound");
                int wi=receipts.size(),prefix=0;
                if(wi>0){
                    long overlap=prevStart+prevCount-start;
                    if(adaptive)need(start-prevStart>=MIN_ADVANCE&&overlap>=MIN_ADAPTIVE_OVERLAP&&overlap<=OVERLAP&&overlap<=retained&&overlap<=count,"meeting_overlap_geometry");
                    else need(start==prevStart+STRIDE&&retained==OVERLAP&&prevCount==WINDOW,"meeting_overlap_geometry");
                    double overlapStart=start/(double)RATE,overlapEnd=(prevStart+prevCount)/(double)RATE;
                    int suffix=prevTokens.length;
                    while(suffix>0&&prevStart/(double)RATE+prevTimes[suffix-1]>=overlapStart)suffix--;
                    while(prefix<t.length&&start/(double)RATE+ts[prefix]<=overlapEnd)prefix++;
                    int n=prevTokens.length-suffix;
                    need(n<=merged.size(),"meeting_overlap_provenance");
                    int position=merged.size()-n;
                    for(int i=0;i<n;i++){
                        int left=suffix+i;Token old=merged.get(position+i);
                        need(old.window==wi-1&&old.index==left&&old.agreeingWindow==-1&&old.value.equals(prevTokens[left]),"meeting_overlap_provenance");
                    }
                    String reason=null;
                    if(n!=prefix)reason="meeting_overlap_count";
                    else if(n==0&&!zero(buffer,(int)overlap))reason="meeting_overlap_empty_signal";
                    else for(int i=0;i<n;i++){
                        Token old=merged.get(position+i);double right=start/(double)RATE+ts[i];
                        if(!old.value.equals(t[i])||Math.abs(old.originalStart-right)>TIMESTAMP_TOLERANCE){reason="meeting_overlap_disagreement";break;}
                    }
                    if(reason==null){
                        for(int i=0;i<n;i++)merged.set(position+i,merged.get(position+i).agree(wi,i,start/(double)RATE+ts[i]));
                    }else{
                        need(draft,reason);
                        List<Token> left=new ArrayList<>(merged.subList(position,merged.size())),right=new ArrayList<>();
                        for(int i=0;i<prefix;i++)right.add(new Token(t[i],start/(double)RATE+ts[i],wi,i,-1,-1,Double.NaN));
                        merged.subList(position,merged.size()).clear();
                        int[] anchor=anchor(left,right);
                        if(anchor==null)unresolved.add(new Unresolved(position,start,prevStart+prevCount,reason,left,right));
                        else{
                            int la=anchor[0],ra=anchor[1],lengthAnchor=anchor[2];
                            addUnresolved(unresolved,position,start,prevStart+prevCount,reason,left.subList(0,la),right.subList(0,ra));
                            for(int k=0;k<lengthAnchor;k++){
                                Token l=left.get(la+k),r=right.get(ra+k);
                                merged.add(l.agree(r.window,r.index,r.originalStart));
                            }
                            addUnresolved(unresolved,merged.size(),start,prevStart+prevCount,reason,left.subList(la+lengthAnchor,left.size()),right.subList(ra+lengthAnchor,right.size()));
                        }
                    }
                }
                need(merged.size()+(long)t.length-prefix<=(adaptive?MAX_ADAPTIVE_TOKENS:MAX_TOKENS),"meeting_token_bound");
                for(int i=prefix;i<t.length;i++){
                    double s=start/(double)RATE+ts[i];
                    need(merged.isEmpty()||s>=merged.get(merged.size()-1).originalStart,"meeting_timestamp_order");
                    merged.add(new Token(t[i],s,wi,i,-1,-1,Double.NaN));
                }
                receipts.add(new WindowReceipt(start,count,windowSha,rawDigest(raw,t,ts),t.length,read,terminal?samples:start+nextOffset,cutKind));
                prevTokens=t;prevTimes=ts;prevStart=start;prevCount=count;
                                fence.check();if(terminal)break;
                retained=available-nextOffset;
                System.arraycopy(buffer,nextOffset,buffer,0,retained);start+=nextOffset;
            }
            fence.check();need(read==samples&&input.read(chunk,1)==-1,"meeting_pcm_extra");fence.check();
            String pin=hex(original.digest());need(pin.equals(expectedPcmSha256),"meeting_pcm_digest");
            StringBuilder text=new StringBuilder();for(Token t:merged){need(text.length()+(long)t.value.length()<=MAX_TEXT,"meeting_text_bound");text.append(t.value);}
            String joined=text.toString().trim();need(joined.getBytes(StandardCharsets.UTF_8).length<=MAX_TEXT,"meeting_text_bound");
            MessageDigest evidence=digest();field(evidence,schema);if(adaptive)field(evidence,strategyVersion);field(evidence,pin);number(evidence,samples);number(evidence,receipts.size());
            for(WindowReceipt w:receipts){number(evidence,w.start);number(evidence,w.samples);field(evidence,w.pcmSha256);field(evidence,w.rawSha256);number(evidence,w.tokens);if(adaptive){number(evidence,w.readThrough);number(evidence,w.nextStart);field(evidence,w.cutKind);}}
            number(evidence,merged.size());for(Token t:merged)tokenDigest(evidence,t);
            number(evidence,unresolved.size());for(Unresolved u:unresolved){
                number(evidence,u.afterResolvedTokens);number(evidence,u.overlapStartSample);number(evidence,u.overlapEndSample);field(evidence,u.reason);
                number(evidence,u.left.size());for(Token t:u.left)tokenDigest(evidence,t);
                number(evidence,u.right.size());for(Token t:u.right)tokenDigest(evidence,t);
            }
            field(evidence,unresolved.isEmpty()?joined:"");fence.check();
            result=new Result(samples,pin,hex(evidence.digest()),unresolved.isEmpty()?joined:null,schema,strategyVersion,receipts,merged,unresolved);
        }finally{if(buffer!=null)Arrays.fill(buffer,0f);if(chunk!=null)Arrays.fill(chunk,0f);if(tmp!=null)Arrays.fill(tmp,(byte)0);}
        fence.check();return result;
    }
}
