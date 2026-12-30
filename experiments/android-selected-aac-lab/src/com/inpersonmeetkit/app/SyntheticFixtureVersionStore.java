package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.*;
import java.nio.charset.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.SelectedFinishedAacLab.*;
/** Synthetic single-process immutable result reference. Not a product legacy owner/DB transaction. */
final class SyntheticFixtureVersionStore {
    private static final int MAX_PAYLOAD=300000,MAGIC=0x4d4b5331;
    private final File dir;
    SyntheticFixtureVersionStore(File freshPrivate)throws Exception{
        need(freshPrivate!=null&&freshPrivate.isDirectory()&&freshPrivate.getCanonicalFile().equals(freshPrivate.getAbsoluteFile())&&!Files.isSymbolicLink(freshPrivate.toPath()),"private_version_scope");dir=freshPrivate;
    }
    /** Synthetic process-local selection authority; cancel and commit serialize on this monitor. */
    static final class Authority implements Gate {
        private Selection current;private boolean allowed;
        synchronized void select(Selection s){current=s;allowed=s!=null;}
        synchronized void cancel(){allowed=false;}
        public synchronized boolean current(Selection s){return allowed&&s==current;}
    }
    private File file(Selection s)throws Exception{need(s!=null,"invalid_selection");exactSha(s.key);File p=new File(dir,s.key+".ready");need(p.getCanonicalFile().equals(p.getAbsoluteFile())&&!Files.isSymbolicLink(p.toPath())&&p.getParentFile().equals(dir),"private_version_path");return p;}
    private static void writeString(DataOutputStream out,String s,int cap)throws Exception{byte[] b=text(s,cap).getBytes(StandardCharsets.UTF_8);need(b.length<=cap*4,"result_text_bound");out.writeInt(b.length);out.write(b);}
    private static String readString(DataInputStream in,int cap)throws Exception{int n=in.readInt();need(n>=0&&n<=cap*4,"result_text_bound");byte[] b=new byte[n];in.readFully(b);return text(StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(b)).toString(),cap);}
    private static byte[] encode(Selection s,Result r)throws Exception{
        need(r!=null&&!r.productRuntimeAvailable&&s.key.equals(r.key)&&r.segments.size()==s.items.size(),"result_identity");
        ByteArrayOutputStream payload=new ByteArrayOutputStream();try(DataOutputStream out=new DataOutputStream(payload)){
            out.writeInt(MAGIC);writeString(out,r.key,64);out.writeInt(r.segments.size());long frames=0;int chars=0;
            for(int i=0;i<r.segments.size();i++){Segment seg=r.segments.get(i);need(seg!=null&&s.items.get(i).id.equals(seg.mediaId)&&seg.frames>0&&seg.frames<=MAX_FRAMES-frames,"result_media_order");writeString(out,seg.mediaId,36);out.writeLong(seg.frames);writeString(out,seg.text,12000);frames+=seg.frames;chars+=seg.text.length();need(chars<=MAX_TEXT,"result_text_bound");}
            need(frames==r.frames&&frames>0,"result_frames");out.writeLong(frames);
        }
        byte[] bytes=payload.toByteArray();need(bytes.length<=MAX_PAYLOAD,"result_bound");ByteArrayOutputStream file=new ByteArrayOutputStream();file.write(bytes);file.write(MessageDigest.getInstance("SHA-256").digest(bytes));return file.toByteArray();
    }
    private static Result decode(Selection s,byte[] raw)throws Exception{
        need(raw.length>32&&raw.length<=MAX_PAYLOAD+32,"result_bound");byte[] body=Arrays.copyOf(raw,raw.length-32),declared=Arrays.copyOfRange(raw,raw.length-32,raw.length);need(MessageDigest.isEqual(declared,MessageDigest.getInstance("SHA-256").digest(body)),"result_digest");
        try(DataInputStream in=new DataInputStream(new ByteArrayInputStream(body))){need(in.readInt()==MAGIC&&readString(in,64).equals(s.key),"result_identity");int n=in.readInt();need(n==s.items.size(),"result_count");ArrayList<Segment> rows=new ArrayList<>();long frames=0;int chars=0;
            for(int i=0;i<n;i++){String id=readString(in,36);long count=in.readLong();String v=readString(in,12000);need(id.equals(s.items.get(i).id)&&count>0&&count<=MAX_FRAMES-frames,"result_media_order");frames+=count;chars+=v.length();need(chars<=MAX_TEXT,"result_text_bound");rows.add(new Segment(id,count,v));}
            need(in.readLong()==frames&&in.read()==-1,"result_frames");Result r=new Result(s.key,rows,frames);need(Arrays.equals(raw,encode(s,r)),"result_noncanonical");return r;
        }
    }
    private byte[] readExact(File p)throws Exception{
        need(p.isFile()&&!Files.isSymbolicLink(p.toPath()),"result_file_scope");long n=p.length();need(n>32&&n<=MAX_PAYLOAD+32,"result_bound");byte[] b=new byte[(int)n];try(DataInputStream in=new DataInputStream(new FileInputStream(p))){in.readFully(b);need(in.read()==-1,"result_bound");}return b;
    }
    // All writers in this synthetic lab must share the same Authority instance. No multi-process/product guarantee.
    Result commit(Selection s,Authority authority,Result proposed)throws Exception{
        synchronized(authority){check(s,authority);File p=file(s);byte[] raw=encode(s,proposed);
            if(p.exists()){byte[] prior=readExact(p);decode(s,prior);need(Arrays.equals(raw,prior),"immutable_result_conflict");return proposed;}
            File temp=File.createTempFile("pending-",".tmp",dir);try{
                try(FileOutputStream out=new FileOutputStream(temp)){out.write(raw);out.getFD().sync();}
                check(s,authority);need(!p.exists(),"immutable_result_conflict");Files.move(temp.toPath(),p.toPath(),StandardCopyOption.ATOMIC_MOVE);
                byte[] stored=readExact(p);decode(s,stored);need(Arrays.equals(raw,stored),"result_readback");return proposed;
            }finally{Files.deleteIfExists(temp.toPath());}
        }
    }
    Result reopen(Selection s,Authority authority)throws Exception{synchronized(authority){check(s,authority);File p=file(s);return p.exists()?decode(s,readExact(p)):null;}}
}
