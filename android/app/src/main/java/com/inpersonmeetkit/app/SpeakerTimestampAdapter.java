package com.inpersonmeetkit.app;

import java.util.*;

/** Inert typed view of one exact native ASR segment. Never treats token starts as word ends. */
final class SpeakerTimestampAdapter {
    static final int RATE=16000,MAX_WORDS=12000,MAX_TEXT=12000,MAX_PIECES=24000;
    static final long MAX_FRAMES=900L*RATE,MAX_SUPPORT=RATE;
    enum Timing { ESTIMATED_NEXT_START, UNAVAILABLE }
    enum Status { ESTIMATED, TIMING_UNAVAILABLE, TEXT_ONLY }
    static final class Word {
        final int from,to; final long lo,hi; final Timing timing;
        private Word(int from,int to,long lo,long hi,Timing timing){
            this.from=from;this.to=to;this.lo=lo;this.hi=hi;this.timing=timing;
        }
        static Word unknown(int from,int to){return new Word(from,to,-1,-1,Timing.UNAVAILABLE);}
        static Word estimated(int from,int to,long lo,long hi){return new Word(from,to,lo,hi,Timing.ESTIMATED_NEXT_START);}
    }
    static final class TokenStart {
        final int ordinal;final String piece;final long frame;
        private TokenStart(int i,String piece,long frame){ordinal=i;this.piece=piece;this.frame=frame;}
    }
    static final class Result {
        final String text;final long frames;final Status status;final List<Word> words;final List<TokenStart> rawStarts;
        private Result(String text,long frames,Status status,List<Word> words,List<TokenStart> rawStarts){
            this.text=text;this.frames=frames;this.status=status;this.words=Collections.unmodifiableList(new ArrayList<>(words));
            this.rawStarts=Collections.unmodifiableList(new ArrayList<>(rawStarts));
            validate(text,frames,this.words);
        }
    }
    private static void need(boolean b){if(!b)throw new IllegalArgumentException("speaker_timing_unavailable");}
    static boolean validText(String s,int cap){
        if(s==null||s.length()>cap)return false;
        for(int i=0;i<s.length();i++){
            char c=s.charAt(i);if(c==0||c==0xfffd)return false;
            if(Character.isHighSurrogate(c)){if(i+1>=s.length()||!Character.isLowSurrogate(s.charAt(++i)))return false;}
            else if(Character.isLowSurrogate(c))return false;
        }
        return true;
    }
    static boolean textBoundary(String s,int i){
        return i>=0&&i<=s.length()&&(i==s.length()||!Character.isLowSurrogate(s.charAt(i)));
    }
    static void validate(String text,long frames,List<Word> words){
        need(validText(text,MAX_TEXT)&&frames>0&&frames<=MAX_FRAMES&&words!=null&&words.size()<=MAX_WORDS);
        int end=0;long last=0;
        for(Word w:words){
            need(w!=null&&w.from==end&&w.to>w.from&&textBoundary(text,w.from)&&textBoundary(text,w.to));
            if(w.from!=0)need(text.charAt(w.from)==' '); // exact leading separator, never mid-word
            if(w.timing==Timing.UNAVAILABLE)need(w.lo==-1&&w.hi==-1);
            else{need(w.timing==Timing.ESTIMATED_NEXT_START&&w.lo>=last&&w.hi>w.lo&&w.hi<=frames&&w.hi-w.lo<=MAX_SUPPORT);last=w.hi;}
            end=w.to;
        }
        need(end==text.length());
    }
    private static Result plain(String text,long frames){
        return new Result(text,frames,Status.TEXT_ONLY,text.isEmpty()?Collections.emptyList():
            Collections.singletonList(Word.unknown(0,text.length())),Collections.emptyList());
    }
    /** Caller supplies owned copies of exact text, getTokens(), getTimestamps() and verified frames.
     * This subset supports SentencePiece leading U+2581 boundaries with lossless text round-trip.
     * Unknown tokenizer encodings, normalization differences and malformed timing retain plain text.
     * No runtime calls this until the product timestamp/decoder integration is independently qualified. */
    static Result capture(String text,String[] tokens,float[] starts,long frames){
        need(validText(text,MAX_TEXT)&&frames>0&&frames<=MAX_FRAMES);
        if(tokens==null||tokens.length>MAX_PIECES||tokens.length==0)return plain(text,frames);
        String[] pieces=tokens.clone();
        float[] raw=starts==null||starts.length>MAX_PIECES?null:starts.clone();
        StringBuilder reconstructed=new StringBuilder();
        List<int[]> bounds=new ArrayList<>();int groupStart=0,firstToken=-1;
        for(int i=0;i<pieces.length;i++){
            String token=pieces[i];
            if(!validText(token,MAX_TEXT)||token.isEmpty())return plain(text,frames);
            boolean marker=token.charAt(0)=='\u2581';String piece=marker?token.substring(1):token;
            if(piece.indexOf('\u2581')>=0||piece.isEmpty())return plain(text,frames);
            for(int j=0;j<piece.length();j++)if(Character.isWhitespace(piece.charAt(j))||Character.isSpaceChar(piece.charAt(j)))return plain(text,frames);
            if(marker&&firstToken>=0){bounds.add(new int[]{groupStart,reconstructed.length(),firstToken});groupStart=reconstructed.length();firstToken=-1;}
            if(firstToken<0)firstToken=i;
            if(marker&&(i>0||text.startsWith(" ")))reconstructed.append(' ');
            reconstructed.append(piece);
            if(reconstructed.length()>MAX_TEXT||bounds.size()>=MAX_WORDS)return plain(text,frames);
        }
        if(firstToken>=0)bounds.add(new int[]{groupStart,reconstructed.length(),firstToken});
        if(!text.equals(reconstructed.toString()))return plain(text,frames);
        long[] marks=new long[pieces.length];boolean timing=raw!=null&&raw.length==pieces.length;
        if(timing)for(int i=0;i<raw.length;i++){
            float seconds=raw[i];long f=Math.round((double)seconds*RATE);
            if(Float.isNaN(seconds)||Float.isInfinite(seconds)||seconds<0||f>=frames||f<0||(i>0&&f<marks[i-1])){timing=false;break;}
            marks[i]=f;
        }
        List<Word> out=new ArrayList<>();boolean estimated=false;
        for(int i=0;i<bounds.size();i++){
            int[] cur=bounds.get(i);long a=marks[cur[2]],b=i+1<bounds.size()?marks[bounds.get(i+1)[2]]:-1;
            boolean ok=timing&&i+1<bounds.size()&&b>a&&b-a<=MAX_SUPPORT&&(i==0||marks[bounds.get(i-1)[2]]<a);
            if(ok){out.add(Word.estimated(cur[0],cur[1],a,b));estimated=true;}
            else out.add(Word.unknown(cur[0],cur[1]));
        }
        List<TokenStart> retained=new ArrayList<>(pieces.length);
        for(int i=0;i<pieces.length;i++)retained.add(new TokenStart(i,pieces[i],timing?marks[i]:-1));
        return new Result(text,frames,estimated?Status.ESTIMATED:Status.TIMING_UNAVAILABLE,out,retained);
    }
}
