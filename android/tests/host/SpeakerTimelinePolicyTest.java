package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.ByteBuffer;
import java.security.MessageDigest;
import java.util.*;

public final class SpeakerTimelinePolicyTest {
    static int checks;
    static void yes(boolean x){checks++;if(!x)throw new AssertionError("check "+checks);}
    interface Work {void run()throws Exception;}
    static void denied(Work w)throws Exception {try{w.run();throw new AssertionError("unexpected admission");}catch(IllegalArgumentException|IOException|IllegalStateException ok){checks++;}}
    static final SpeakerAlignmentPolicy.Check LIVE=()->{};
    static SpeakerAlignmentPolicy.Span sp(int s,long a,long b){return new SpeakerAlignmentPolicy.Span(s,a,b);}
    static SpeakerTimestampAdapter.Word w(int i,long a,long b){return SpeakerTimestampAdapter.Word.estimated(i,i+1,a,b);}
    static final String A="11111111-1111-4111-8111-111111111111",B="22222222-2222-4222-8222-222222222222",C="33333333-3333-4333-8333-333333333333",D="44444444-4444-4444-8444-444444444444";
    static String hash(char c){char[] a=new char[64];Arrays.fill(a,c);return new String(a);}
    static SpeakerTimelineSidecar.Expected expected(String owner,String result,List<SpeakerTimelineSidecar.ExpectedSegment> x)throws Exception{
        return new SpeakerTimelineSidecar.Expected(owner,A,B,1,hash('a'),result,model("asr.synthetic","1",SpeakerTimelineSidecar.OutputContract.TOKEN_START_V1),model("diar.synthetic","1",SpeakerTimelineSidecar.OutputContract.DIARIZATION_SPAN_V1),hash('d'),x);
    }
    static SpeakerTimelineSidecar.ModelProvenance model(String plugin,String version,SpeakerTimelineSidecar.OutputContract contract)throws Exception{
        return new SpeakerTimelineSidecar.ModelProvenance(plugin,version,hash('1'),hash('2'),hash('3'),hash('4'),hash('c'),hash('d'),hash('e'),contract);
    }
    static byte[] withHash(byte[] raw)throws Exception{
        byte[] body=Arrays.copyOf(raw,raw.length-32),h=MessageDigest.getInstance("SHA-256").digest(body);
        System.arraycopy(h,0,raw,body.length,32);return raw;
    }
    static void adapter()throws Exception{
        SpeakerTimestampAdapter.Result x=SpeakerTimestampAdapter.capture("שלום עולם!",new String[]{"\u2581של","ום","\u2581עו","לם","!"},new float[]{0,.1f,.5f,.6f,.7f},32000);
        yes(x.text.equals("שלום עולם!")&&x.words.size()==2&&x.status==SpeakerTimestampAdapter.Status.ESTIMATED);
        yes(x.words.get(0).from==0&&x.words.get(0).to==4&&x.words.get(0).lo==0&&x.words.get(0).hi==8000);
        yes(x.rawStarts.size()==5&&x.rawStarts.get(1).frame==1600&&x.rawStarts.get(3).piece.equals("לם"));
        yes(x.words.get(1).from==4&&x.words.get(1).to==x.text.length()&&x.words.get(1).timing==SpeakerTimestampAdapter.Timing.UNAVAILABLE);
        yes(SpeakerTimestampAdapter.capture("not exact",new String[]{"\u2581different"},new float[]{0},16000).status==SpeakerTimestampAdapter.Status.TEXT_ONLY);
        for(float[] bad:new float[][]{null,new float[]{0},new float[]{0,Float.NaN},new float[]{0,Float.POSITIVE_INFINITY},new float[]{0,2f},new float[]{.4f,.2f}}){
            x=SpeakerTimestampAdapter.capture("a b",new String[]{"\u2581a","\u2581b"},bad,16000);
            yes(x.status==SpeakerTimestampAdapter.Status.TIMING_UNAVAILABLE&&x.words.stream().allMatch(z->z.lo==-1)&&x.rawStarts.stream().allMatch(z->z.frame==-1));
        }
        yes(SpeakerTimestampAdapter.capture("a b",new String[]{"\u2581a","\u2581b"},new float[]{0,0},16000).status==SpeakerTimestampAdapter.Status.TIMING_UNAVAILABLE);
        yes(SpeakerTimestampAdapter.capture("a b",new String[]{"\u2581a","\u2581b"},new float[]{0,1.5f},32000).status==SpeakerTimestampAdapter.Status.TIMING_UNAVAILABLE);
        yes(SpeakerTimestampAdapter.capture(" a b",new String[]{"\u2581a","\u2581b"},new float[]{0,.5f},16000).text.equals(" a b"));
        yes(SpeakerTimestampAdapter.capture("א\u05B0 ב",new String[]{"\u2581א","\u05B0","\u2581ב"},new float[]{0,.1f,.5f},16000).words.size()==2);
        denied(()->SpeakerTimestampAdapter.capture("bad\uD800",new String[]{"bad"},null,16000));
        denied(()->SpeakerTimestampAdapter.capture("x",new String[]{"x"},null,SpeakerTimestampAdapter.MAX_FRAMES+1));
    }
    static void alignment()throws Exception{
        List<SpeakerTimestampAdapter.Word> a=Collections.singletonList(w(0,0,100));
        yes(SpeakerAlignmentPolicy.align("x",100,a,Arrays.asList(sp(0,0,40),sp(0,20,70)),LIVE).get(0).speaker==0);
        yes(SpeakerAlignmentPolicy.align("x",100,a,Collections.singletonList(sp(0,0,69)),LIVE).get(0).reason==SpeakerAlignmentPolicy.Reason.WEAK_COVERAGE);
        yes(SpeakerAlignmentPolicy.align("x",100,a,Arrays.asList(sp(0,0,100),sp(1,99,100)),LIVE).get(0).reason==SpeakerAlignmentPolicy.Reason.OVERLAP);
        yes(SpeakerAlignmentPolicy.align("x",100,a,Arrays.asList(sp(0,0,80),sp(1,80,100)),LIVE).get(0).reason==SpeakerAlignmentPolicy.Reason.SPEAKER_BOUNDARY);
        yes(SpeakerAlignmentPolicy.align("x",100,a,Collections.emptyList(),LIVE).get(0).speaker==-1);
        denied(()->SpeakerAlignmentPolicy.align("x",100,a,Collections.singletonList(sp(32,0,100)),LIVE));
        denied(()->SpeakerAlignmentPolicy.align("x",100,a,Collections.singletonList(sp(0,-1,100)),LIVE));
        denied(()->SpeakerAlignmentPolicy.align("x",100,a,Collections.singletonList(sp(0,0,101)),LIVE));
        denied(()->SpeakerAlignmentPolicy.align("ab",100,Arrays.asList(w(0,0,50),w(1,50,60)),Collections.emptyList(),LIVE));
        denied(()->SpeakerAlignmentPolicy.align("a b",100,Arrays.asList(w(0,0,50),SpeakerTimestampAdapter.Word.estimated(1,3,40,60)),Collections.emptyList(),LIVE));
        denied(()->SpeakerAlignmentPolicy.align("😀",100,Arrays.asList(w(0,0,50),w(1,50,100)),Collections.emptyList(),LIVE));
        denied(()->SpeakerAlignmentPolicy.align("x",100,a,Collections.emptyList(),()->{throw new IOException("cancel");}));
        Random r=new Random(470);
        for(int c=0;c<500;c++){
            List<SpeakerAlignmentPolicy.Span> spans=new ArrayList<>();
            for(int i=0,k=r.nextInt(30);i<k;i++){int lo=r.nextInt(100);spans.add(sp(r.nextInt(4),lo,lo+1+r.nextInt(100-lo)));}
            List<SpeakerTimestampAdapter.Word> words=new ArrayList<>();StringBuilder text=new StringBuilder();
            for(int i=0;i<20;i++){int from=text.length();if(i>0)text.append(' ');text.append('x');words.add(SpeakerTimestampAdapter.Word.estimated(from,text.length(),5*i,5*i+5));}
            List<SpeakerAlignmentPolicy.Label> labels=SpeakerAlignmentPolicy.align(text.toString(),100,words,spans,LIVE);
            for(int j=0;j<20;j++){int[] cnt=new int[4];boolean overlap=false;SpeakerTimestampAdapter.Word word=words.get(j);
                for(long t=word.lo;t<word.hi;t++){int mask=0;for(SpeakerAlignmentPolicy.Span s:spans)if(s.lo<=t&&t<s.hi)mask|=1<<s.speaker;if(Integer.bitCount(mask)>1)overlap=true;else if(mask!=0)cnt[Integer.numberOfTrailingZeros(mask)]++;}
                int expected=-1,nonzero=0;for(int i=0;i<4;i++){if(cnt[i]>0)nonzero++;if(cnt[i]*10>=35)expected=i;}
                if(overlap||nonzero!=1)expected=-1;yes(labels.get(j).speaker==expected);
            }
            int count=0;for(List<SpeakerAlignmentPolicy.Label> turn:SpeakerAlignmentPolicy.turns(labels))count+=turn.size();yes(count==20);
        }
    }
    static void sidecarAndAliases()throws Exception{
        String text="one two";long frames=4*16000;
        SpeakerTimestampAdapter.Result raw=SpeakerTimestampAdapter.capture(text,new String[]{"\u2581one","\u2581two"},new float[]{0,.8f},frames);
        SpeakerTimelineSidecar.Expected e=expected(C,hash('b'),Arrays.asList(new SpeakerTimelineSidecar.ExpectedSegment(C,text,frames),new SpeakerTimelineSidecar.ExpectedSegment(D,text,frames)));
        SpeakerTimelineSidecar.Section s=new SpeakerTimelineSidecar.Section(C,raw.words,Arrays.asList(sp(0,0,frames),sp(1,30000,40000)));
        SpeakerTimelineSidecar.Section s2=new SpeakerTimelineSidecar.Section(D,raw.words,Collections.singletonList(sp(0,0,frames)));
        byte[] bytes=SpeakerTimelineSidecar.encode(e,Arrays.asList(s,s2),LIVE);
        SpeakerTimelineSidecar.Timeline tl=SpeakerTimelineSidecar.decode(e,bytes,LIVE);
        yes(!tl.shareable&&!tl.wholeMeetingComplete&&tl.sections.size()==2&&tl.estimatedLabels.get(0).get(0).speaker==0);
        yes(!new String(bytes,StandardCharsets.ISO_8859_1).contains(text));
        yes(SpeakerTimelineSidecar.immutableState(e,bytes,null,LIVE)==SpeakerTimelineSidecar.ImmutableState.NEW);
        yes(SpeakerTimelineSidecar.immutableState(e,bytes,bytes.clone(),LIVE)==SpeakerTimelineSidecar.ImmutableState.SAME);
        byte[] changed=bytes.clone();changed[8]^=1;denied(()->SpeakerTimelineSidecar.decode(e,changed,LIVE));denied(()->SpeakerTimelineSidecar.decode(e,withHash(changed),LIVE));
        denied(()->SpeakerTimelineSidecar.decode(expected(D,hash('b'),e.segments),bytes,LIVE));
        denied(()->SpeakerTimelineSidecar.decode(expected(C,hash('e'),e.segments),bytes,LIVE));
        SpeakerTimelineSidecar.Expected upgraded=new SpeakerTimelineSidecar.Expected(e.owner,e.installation,e.meeting,e.epoch,e.witness,e.textResult,e.asr,model("diar.other","2",SpeakerTimelineSidecar.OutputContract.DIARIZATION_SPAN_V1),e.policy,e.segments);
        denied(()->SpeakerTimelineSidecar.decode(upgraded,bytes,LIVE));
        byte[] newer=SpeakerTimelineSidecar.encode(upgraded,Arrays.asList(s,s2),LIVE);
        yes(!SpeakerTimelineSidecar.decode(upgraded,newer,LIVE).identity.equals(tl.identity));
        denied(()->new SpeakerTimelineSidecar.Expected(e.owner,e.installation,e.meeting,e.epoch,e.witness,e.textResult,e.diarizer,e.asr,e.policy,e.segments));
        SpeakerTimelineSidecar.ModelProvenance wrongSource=new SpeakerTimelineSidecar.ModelProvenance("diar.synthetic","1",hash('1'),hash('2'),hash('3'),hash('5'),hash('c'),hash('d'),hash('e'),SpeakerTimelineSidecar.OutputContract.DIARIZATION_SPAN_V1);
        denied(()->new SpeakerTimelineSidecar.Expected(e.owner,e.installation,e.meeting,e.epoch,e.witness,e.textResult,e.asr,wrongSource,e.policy,e.segments));
        denied(()->SpeakerTimelineSidecar.decode(expected(C,hash('b'),Arrays.asList(new SpeakerTimelineSidecar.ExpectedSegment(C,"one too",frames),e.segments.get(1))),bytes,LIVE));
        denied(()->SpeakerTimelineSidecar.decode(e,Arrays.copyOf(bytes,bytes.length-1),LIVE));
        denied(()->SpeakerTimelineSidecar.decode(e,bytes,()->{throw new IOException("cancel");}));
        byte[] other=SpeakerTimelineSidecar.encode(e,Arrays.asList(new SpeakerTimelineSidecar.Section(C,raw.words,Collections.singletonList(sp(1,0,frames))),s2),LIVE);
        denied(()->SpeakerTimelineSidecar.immutableState(e,other,bytes,LIVE));
        SpeakerAliasModel a=new SpeakerAliasModel(tl,LIVE);String key=tl.identity;
        SpeakerAliasModel.Key c=a.speakers(key,LIVE).stream().filter(k->k.segment.equals(C)&&k.speaker==0).findFirst().get(),d=a.speakers(key,LIVE).stream().filter(k->k.segment.equals(D)&&k.speaker==0).findFirst().get();
        yes(a.speakers(key,LIVE).containsAll(Arrays.asList(c,d)));
        yes(a.localLabel(key,c,LIVE).equals("Section 1 · Speaker 1")&&a.localLabel(key,d,LIVE).equals("Section 2 · Speaker 1"));
        SpeakerAliasModel.Preview p=a.preview(key,c,true,LIVE);yes(p.segment.equals(C)&&p.timelineIdentity.equals(key)&&p.key.equals(c)&&p.lo>=0&&p.hi<=frames&&p.hi<=30000&&a.previewCurrent(key,p,LIVE));
        denied(()->a.preview(key,c,false,LIVE));denied(()->a.preview(hash('f'),c,true,LIVE));
        denied(()->a.assign(key,c,"x",false,LIVE));denied(()->a.assign(hash('f'),c,"x",true,LIVE));denied(()->a.assign(key,c,"\u202e",true,LIVE));denied(()->a.assign(key,c,"\nname",true,LIVE));
        a.assign(key,c,"אורן",true,LIVE);yes(a.localLabel(key,c,LIVE).equals("אורן")&&a.localLabel(key,d,LIVE).equals("Section 2 · Speaker 1"));
        yes(!new String(bytes,StandardCharsets.UTF_8).contains("אורן"));
        a.assign(key,c,null,true,LIVE);yes(a.localLabel(key,c,LIVE).equals("Section 1 · Speaker 1"));
        SpeakerTimelineSidecar.Expected[] changedScopes={upgraded,expected(D,hash('b'),e.segments),expected(C,hash('e'),e.segments),e};
        for(SpeakerTimelineSidecar.Expected changedScope:changedScopes){
            SpeakerTimelineSidecar.Timeline nt=SpeakerTimelineSidecar.decode(changedScope,SpeakerTimelineSidecar.encode(changedScope,Arrays.asList(s,s2),LIVE),LIVE);
            SpeakerAliasModel otherModel=new SpeakerAliasModel(nt,LIVE);String now=nt.identity;
            SpeakerAliasModel.Key newKey=otherModel.speakers(now,LIVE).stream().filter(k->k.segment.equals(C)&&k.speaker==0).findFirst().get();
            yes(!newKey.equals(c));
            denied(()->otherModel.assign(now,c,"wrong person",true,LIVE));
            denied(()->otherModel.preview(now,c,true,LIVE));denied(()->otherModel.localLabel(now,c,LIVE));
            yes(otherModel.localLabel(now,newKey,LIVE).equals("Section 1 · Speaker 1")&&!otherModel.previewCurrent(now,p,LIVE));
        }
        a.retire();denied(()->a.localLabel(key,c,LIVE));denied(()->a.previewCurrent(key,p,LIVE));
    }
    static byte[] wordRecord(int from,int to,int kind,long lo,long hi){
        return ByteBuffer.allocate(25).putInt(from).putInt(to).put((byte)kind).putLong(lo).putLong(hi).array();
    }
    static int uniqueOffset(byte[] b,byte[] pattern){
        int found=-1;for(int i=0;i<=b.length-32-pattern.length;i++){
            boolean eq=true;for(int j=0;j<pattern.length;j++)if(b[i+j]!=pattern[j]){eq=false;break;}
            if(eq){yes(found==-1);found=i;}
        }yes(found>=0);return found;
    }
    static void tokenContractAdversaries()throws Exception{
        long frames=4*16000;String text="one two";
        SpeakerTimelineSidecar.Expected e=expected(C,hash('b'),Collections.singletonList(new SpeakerTimelineSidecar.ExpectedSegment(C,text,frames)));
        List<SpeakerAlignmentPolicy.Span> span=Collections.singletonList(sp(0,0,frames));
        SpeakerTimelineSidecar.Section wholeBad=new SpeakerTimelineSidecar.Section(C,Collections.singletonList(SpeakerTimestampAdapter.Word.estimated(0,text.length(),0,8000)),span);
        denied(()->SpeakerTimelineSidecar.encode(e,Collections.singletonList(wholeBad),LIVE));
        SpeakerTimelineSidecar.Section plain=new SpeakerTimelineSidecar.Section(C,Collections.singletonList(SpeakerTimestampAdapter.Word.unknown(0,text.length())),span);
        byte[] valid=SpeakerTimelineSidecar.encode(e,Collections.singletonList(plain),LIVE);
        int at=uniqueOffset(valid,wordRecord(0,7,0,-1,-1));byte[] forged=valid.clone();System.arraycopy(wordRecord(0,7,1,0,8000),0,forged,at,25);withHash(forged);
        denied(()->SpeakerTimelineSidecar.decode(e,forged,LIVE));
        SpeakerTimestampAdapter.Result r=SpeakerTimestampAdapter.capture(text,new String[]{"▁one","▁two"},new float[]{0,.5f},frames);
        byte[] ok=SpeakerTimelineSidecar.encode(e,Collections.singletonList(new SpeakerTimelineSidecar.Section(C,r.words,span)),LIVE);
        int last=uniqueOffset(ok,wordRecord(3,7,0,-1,-1));byte[] terminal=ok.clone();System.arraycopy(wordRecord(3,7,1,8000,12000),0,terminal,last,25);withHash(terminal);
        denied(()->SpeakerTimelineSidecar.decode(e,terminal,LIVE));
        denied(()->SpeakerTimelineSidecar.encode(e,Collections.singletonList(new SpeakerTimelineSidecar.Section(C,Arrays.asList(r.words.get(0),SpeakerTimestampAdapter.Word.estimated(3,7,8000,12000)),span)),LIVE));
        String longer="one two three";SpeakerTimelineSidecar.Expected longE=expected(C,hash('b'),Collections.singletonList(new SpeakerTimelineSidecar.ExpectedSegment(C,longer,frames)));
        SpeakerTimestampAdapter.Result good=SpeakerTimestampAdapter.capture(longer,new String[]{"▁one","▁two","▁three"},new float[]{0,.5f,.75f},frames);
        byte[] original=SpeakerTimelineSidecar.encode(longE,Collections.singletonList(new SpeakerTimelineSidecar.Section(C,good.words,span)),LIVE);
        int first=uniqueOffset(original,wordRecord(0,3,1,0,8000));
        // Independently forge a canonical-size byte stream with two ranges and a newly valid checksum:
        // first covers two words, second terminal remains unknown. No broken size/count/CRC excuse.
        byte[] multi=new byte[original.length-25];System.arraycopy(original,0,multi,0,first);
        ByteBuffer.wrap(multi).putInt(first-4,2);System.arraycopy(wordRecord(0,7,1,0,12000),0,multi,first,25);
        System.arraycopy(original,first+50,multi,first+25,original.length-first-50);withHash(multi);
        denied(()->SpeakerTimelineSidecar.decode(longE,multi,LIVE));
        denied(()->SpeakerTimelineSidecar.encode(longE,Collections.singletonList(new SpeakerTimelineSidecar.Section(C,Arrays.asList(SpeakerTimestampAdapter.Word.estimated(0,7,0,12000),good.words.get(2)),span)),LIVE));
        String nbsp="one two three";SpeakerTimelineSidecar.Expected ns=expected(C,hash('b'),Collections.singletonList(new SpeakerTimelineSidecar.ExpectedSegment(C,nbsp,frames)));
        denied(()->SpeakerTimelineSidecar.encode(ns,Collections.singletonList(new SpeakerTimelineSidecar.Section(C,Arrays.asList(SpeakerTimestampAdapter.Word.estimated(0,7,0,12000),SpeakerTimestampAdapter.Word.unknown(7,13)),span)),LIVE));
        yes(SpeakerTimestampAdapter.capture(nbsp,new String[]{"▁one two","▁three"},new float[]{0,.75f},frames).status==SpeakerTimestampAdapter.Status.TEXT_ONLY);
    }
    public static void main(String[] args)throws Exception{adapter();alignment();sidecarAndAliases();tokenContractAdversaries();System.out.println("SPEAKER_TIMELINE_POLICY checks="+checks+" synthetic metadata only");}
}
