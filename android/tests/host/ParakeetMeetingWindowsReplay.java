package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.util.*;

/** Host-only replay of raw output from exact separate native CPU inference.
 * Synthetic fixture only. This is NOT an Android/native Java bridge. */
public final class ParakeetMeetingWindowsReplay {
    static final class NativeRow {
        final ParakeetOfflineWindow.Raw raw;final String pcm;
        NativeRow(ParakeetOfflineWindow.Raw r,String p){raw=r;pcm=p;}
    }
    static void need(boolean b)throws IOException{if(!b)throw new IOException("replay_identity");}
    static String hex(byte[] a){StringBuilder b=new StringBuilder();for(byte v:a)b.append(String.format(Locale.ROOT,"%02x",v&255));return b.toString();}
    static String decode(String t){return new String(Base64.getDecoder().decode(t),StandardCharsets.UTF_8);}
    static String encode(String t){return Base64.getEncoder().encodeToString(t.getBytes(StandardCharsets.UTF_8));}
    static final class Input implements ParakeetOfflineWindow.Source {
        final InputStream in;boolean closed;
        Input(Path p)throws IOException{in=new BufferedInputStream(Files.newInputStream(p));}
        public int read(float[] a,int n)throws IOException{int i=0;for(;i<n;i++){int lo=in.read();if(lo<0)break;int hi=in.read();need(hi>=0);a[i]=(short)(lo|(hi<<8))/32768f;}return i==0?-1:i;}
        public void close()throws IOException{closed=true;in.close();}
    }
    static void token(PrintWriter out,String label,ParakeetMeetingWindows.Token t){
        out.println(label+"\t"+t.window+"\t"+t.index+"\t"+t.originalStart+"\t"+t.agreeingWindow+"\t"+t.agreeingIndex+"\t"+t.agreeingStart+"\t"+encode(t.value));
    }
    public static void main(String[] args)throws Exception{
        need(args.length==3||args.length==4);boolean adaptive=args.length==4;Path pcm=Paths.get(args[0]),nativeFile=Paths.get(args[1]),output=Paths.get(args[2]);List<NativeRow> rows=new ArrayList<>();
        long n;String pin;int windows,strict;
        try(BufferedReader b=Files.newBufferedReader(nativeFile,StandardCharsets.US_ASCII)){
            String[] h=b.readLine().split("\t",-1);need(h.length==4);n=Long.parseLong(h[0]);pin=h[1];windows=Integer.parseInt(h[2]);strict=Integer.parseInt(h[3]);
            for(int i=0;i<windows;i++){
                String[] row=b.readLine().split("\t",-1);need(row.length==3);int count=Integer.parseInt(row[1]);need(count>=0&&count<=4096);
                String[] t=new String[count];double[] times=new double[count];
                for(int j=0;j<count;j++){String[] v=b.readLine().split("\t",-1);need(v.length==2);t[j]=decode(v[0]);times[j]=Double.parseDouble(v[1]);}
                rows.add(new NativeRow(new ParakeetOfflineWindow.Raw(decode(row[0]),t,times),row[2]));
            }need(b.readLine()==null);
        }
        need(Files.size(pcm)==2*n&&windows==rows.size());
        final int[] opened={0},closed={0};Input input=new Input(pcm);
        ParakeetOfflineWindow.Factory factory=()->{
            NativeRow row=rows.get(opened[0]++);
            return new ParakeetOfflineWindow.Engine(){
                public ParakeetOfflineWindow.Raw decode(float[] a,int rate)throws Exception{
                    need(rate==16000);MessageDigest md=MessageDigest.getInstance("SHA-256");ByteBuffer b=ByteBuffer.allocate(8192).order(ByteOrder.LITTLE_ENDIAN);
                    for(float v:a){if(!b.hasRemaining()){md.update(b.array());b.clear();}int s=(int)(v*32768f);need(s>=Short.MIN_VALUE&&s<=Short.MAX_VALUE);b.putShort((short)s);}
                    md.update(b.array(),0,b.position());need(hex(md.digest()).equals(row.pcm));return row.raw;
                }
                public void close(){closed[0]++;}
            };
        };
        ParakeetMeetingWindows.Result result=adaptive?
                ParakeetMeetingWindows.runAdaptiveDraft(n,pin,input,factory,()->{},new ParakeetEnergyWindowStrategy()):
                ParakeetMeetingWindows.runDraft(n,pin,input,factory,()->{});
        if(adaptive){
            List<String> plan=Files.readAllLines(Paths.get(args[3]),StandardCharsets.US_ASCII);
            need(plan.size()==result.windows.size()&&result.strategyVersion.equals(ParakeetPauseCandidate.VERSION)
                    &&result.schema.equals(ParakeetMeetingWindows.ADAPTIVE_SCHEMA));
            for(int i=0;i<plan.size();i++){
                String[] x=plan.get(i).split("\t",-1);ParakeetMeetingWindows.WindowReceipt w=result.windows.get(i);
                need(x.length>=3&&w.start==Long.parseLong(x[0])&&w.start+w.samples==Long.parseLong(x[1]));
                need(w.cutKind.equals(x[2].equals("energy")?"preferred":x[2]));
                need(w.readThrough==Math.min(n,w.start+ParakeetMeetingWindows.WINDOW));
                long next=i+1==plan.size()?n:Long.parseLong(plan.get(i+1).split("\t",-1)[0]);need(w.nextStart==next);
            }
        }
        need(input.closed&&opened[0]==windows&&closed[0]==windows&&result.windows.size()==windows);
        Set<String> all=new HashSet<>();int raw=0,stableEvidence=0,agree=0,alternatives=0;
        for(NativeRow r:rows)raw+=r.raw.tokens.length;
        for(ParakeetMeetingWindows.Token t:result.tokens){
            need(all.add(t.window+":"+t.index));stableEvidence++;
            if(t.agreeingWindow>=0){need(all.add(t.agreeingWindow+":"+t.agreeingIndex));agree++;stableEvidence++;}
        }
        Set<Long> uncertainSeams=new HashSet<>();
        for(ParakeetMeetingWindows.Unresolved u:result.unresolved){
            uncertainSeams.add(u.overlapStartSample);
            for(List<ParakeetMeetingWindows.Token> side:Arrays.asList(u.left,u.right))for(ParakeetMeetingWindows.Token t:side){need(all.add(t.window+":"+t.index));alternatives++;}
        }
        need(all.size()==raw&&stableEvidence+alternatives==raw&&uncertainSeams.size()==windows-1-strict);
        try(PrintWriter out=new PrintWriter(Files.newBufferedWriter(output,StandardCharsets.US_ASCII,StandardOpenOption.CREATE_NEW))){
            out.println("SUMMARY\t"+n+"\t"+windows+"\t"+strict+"\t"+uncertainSeams.size()+"\t"+result.unresolved.size()+"\t"+raw+"\t"+stableEvidence+"\t"+agree+"\t"+alternatives+"\t"+result.tokens.size()+"\t"+result.wholeMeetingConsensus+"\t"+result.provenanceSha256+"\t"+result.pcmSha256);
            for(ParakeetMeetingWindows.Token t:result.tokens)token(out,"STABLE",t);
            for(ParakeetMeetingWindows.Unresolved u:result.unresolved){
                out.println("UNRESOLVED\t"+u.afterResolvedTokens+"\t"+u.overlapStartSample+"\t"+u.overlapEndSample+"\t"+u.reason);
                for(ParakeetMeetingWindows.Token t:u.left)token(out,"LEFT",t);
                for(ParakeetMeetingWindows.Token t:u.right)token(out,"RIGHT",t);
            }
        }
        System.out.println("replay: windows "+windows+", strict seams "+strict+", unresolved seams "+uncertainSeams.size()+", alternatives "+alternatives+", stable raw evidence "+stableEvidence+"/"+raw+", all raw accounted");
    }
}
