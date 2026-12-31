package com.inpersonmeetkit.app;

import java.io.*;
import java.security.MessageDigest;
import java.util.Locale;

/** Bounded, cancellable verification of the exact sealed media descriptor. */
final class UploadIntegrity {
    static final int PENDING_JOB_BUDGET=90; // below the documented 100-job older API limit
    static final long MAX_MEDIA_BYTES=64L*1024*1024;
    interface Check {void run()throws IOException;}
    static final class Mismatch extends IOException {
        private static final long serialVersionUID=1L;
        Mismatch(){super("missing/changed file");}
    }
    private UploadIntegrity(){}
    static boolean maySchedule(boolean replacing,int pending){return pending>=0&&(replacing||pending<PENDING_JOB_BUDGET);}
    static String itemKey(String meeting,String item){
        if(!FoundationPolicy.validId(meeting)||!FoundationPolicy.validId(item))throw new IllegalArgumentException("Invalid item reference");
        return "meeting:"+meeting+":item:"+item;
    }
    static Verified open(File f,long size,String sha,Check check)throws IOException{
        if(size<=0||size>MAX_MEDIA_BYTES||sha==null||!sha.matches("[0-9a-f]{64}")||!f.isFile())throw new Mismatch();
        FileInputStream in=new FileInputStream(f);
        boolean ok=false;
        try{
            Verified v=new Verified(in,size,sha);
            v.copy(null,check);in.getChannel().position(0);ok=true;return v;
        }finally{if(!ok)in.close();}
    }
    static final class Verified implements Closeable {
        private final FileInputStream in;
        private final java.util.List<byte[]> chunkHashes=new java.util.ArrayList<>();
        final long bytes;final String sha;
        private Verified(FileInputStream in,long bytes,String sha){this.in=in;this.bytes=bytes;this.sha=sha;}
        void copy(OutputStream out,Check check)throws IOException{
            if(in.getChannel().size()!=bytes)throw new Mismatch();
            MessageDigest digest;
            try{digest=MessageDigest.getInstance("SHA-256");}catch(java.security.NoSuchAlgorithmException e){throw new IOException("SHA-256 unavailable",e);}
            byte[] b=new byte[64*1024];long total=0;int index=0;
            MessageDigest chunk;
            try{chunk=MessageDigest.getInstance("SHA-256");}catch(java.security.NoSuchAlgorithmException e){throw new IOException("SHA-256 unavailable",e);}
            while(total<bytes){
                int expected=(int)Math.min(b.length,bytes-total),filled=0;
                while(filled<expected){check.run();int n=in.read(b,filled,expected-filled);if(n<=0)throw new Mismatch();filled+=n;}
                digest.update(b,0,filled);chunk.update(b,0,filled);byte[] observed=chunk.digest();total+=filled;
                if(out==null)chunkHashes.add(observed);
                else{
                    // Do not send changed bytes, even if a private file changed after preflight.
                    if(index>=chunkHashes.size()||!MessageDigest.isEqual(chunkHashes.get(index),observed))throw new Mismatch();
                    check.run();out.write(b,0,filled);
                }
                index++;
            }
            check.run();if(in.read()!=-1||in.getChannel().size()!=bytes)throw new Mismatch();
            StringBuilder hex=new StringBuilder(64);for(byte v:digest.digest())hex.append(String.format(Locale.ROOT,"%02x",v&255));
            if(!sha.equals(hex.toString()))throw new Mismatch();
        }
        public void close()throws IOException{in.close();}
    }
}
