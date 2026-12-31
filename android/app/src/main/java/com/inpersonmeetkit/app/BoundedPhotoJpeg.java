package com.inpersonmeetkit.app;

import java.io.*;

/** Bounded structural inspection before Android's sampled decoder. No rewriting. */
final class BoundedPhotoJpeg {
    private BoundedPhotoJpeg(){}
    static final long MAX_PIXELS=100_000_000L;
    static final int MAX_EDGE=32768;
    static void dimensions(int width,int height)throws IOException{
        if(width<=0||height<=0||width>MAX_EDGE||height>MAX_EDGE||(long)width*height>MAX_PIXELS)
            throw new IOException("invalid_photo_dimensions");
    }
    static void inspect(File f)throws IOException{
        if(!CanonicalPhotoStaging.safe(f)||!f.isFile()||f.length()<4||f.length()>CanonicalPhotoStaging.MAX_BYTES)
            throw new IOException("invalid_photo");
        long size=f.length();
        try(DataInputStream in=new DataInputStream(new BufferedInputStream(new Limited(new FileInputStream(f),size),65536))){
            image(in);
            // Appended images or other media are not yet qualified. Merely
            // claiming MPF in APP2 does not link a secondary image to the
            // primary or establish that it is an authorized gain map.
            if(in.read()!=-1)throw new IOException("unsupported_photo_trailer");
        }
        if(f.length()!=size)throw new IOException("photo_changed");
    }
    private static final class Limited extends FilterInputStream{
        private long remaining;
        Limited(InputStream in,long size){super(in);remaining=size;}
        @Override public int read()throws IOException{
            if(remaining==0)return end();
            int b=in.read();if(b>=0)remaining--;return b;
        }
        @Override public int read(byte[] b,int off,int len)throws IOException{
            if(len==0)return 0;
            if(remaining==0)return end();
            int count=in.read(b,off,(int)Math.min(remaining,len));if(count>0)remaining-=count;return count;
        }
        @Override public long skip(long n)throws IOException{long count=in.skip(Math.min(remaining,n));remaining-=count;return count;}
        private int end()throws IOException{if(in.read()!=-1)throw new IOException("photo_changed");return -1;}
    }
    private static void image(DataInputStream in)throws IOException{
        if(in.readUnsignedShort()!=0xffd8)throw new IOException("invalid_jpeg");
        body(in);
    }
    private static void skip(DataInputStream in,int n)throws IOException{while(n>0){int skipped=in.skipBytes(n);if(skipped<=0){in.readUnsignedByte();skipped=1;}n-=skipped;}}
    private static boolean sof(int m){
        return m>=0xc0&&m<=0xcf&&m!=0xc4&&m!=0xc8&&m!=0xcc;
    }
    private static void body(DataInputStream in)throws IOException{
        boolean frame=false,scan=false,entropy=false;
        int pending=-1;
        for(;;){
            int m=pending;pending=-1;
            if(m<0){
                if(in.readUnsignedByte()!=0xff)throw new IOException("invalid_jpeg_marker");
                do{m=in.readUnsignedByte();}while(m==0xff);
            }
            if(m==0xd9){
                if(!frame||!scan||!entropy)throw new IOException("invalid_jpeg_end");
                return;
            }
            if(m==0||m==0xd8||m==1||(m>=0xd0&&m<=0xd7)||m==0xdc)
                throw new IOException("invalid_jpeg_marker");
            int n=in.readUnsignedShort()-2;
            if(n<0)throw new IOException("invalid_jpeg_segment");
            if(sof(m)){
                if(frame||n<6)throw new IOException("invalid_jpeg_frame");
                in.readUnsignedByte();
                int h=in.readUnsignedShort(),w=in.readUnsignedShort(),components=in.readUnsignedByte();
                dimensions(w,h);
                if(components<1||components>4||n!=6+3*components)throw new IOException("invalid_jpeg_frame");
                skip(in,n-6);frame=true;
            }else if(m==0xda){
                if(!frame||n<6)throw new IOException("invalid_jpeg_scan");
                int components=in.readUnsignedByte();
                if(components<1||components>4||n!=4+2*components)throw new IOException("invalid_jpeg_scan");
                skip(in,n-1);scan=true;
                boolean data=false;
                for(;;){
                    int b=in.readUnsignedByte();
                    if(b!=0xff){data=true;continue;}
                    do{b=in.readUnsignedByte();}while(b==0xff);
                    if(b==0){data=true;continue;}
                    if(b>=0xd0&&b<=0xd7)continue;
                    if(!data)throw new IOException("empty_jpeg_scan");
                    entropy=true;pending=b;break;
                }
            }else skip(in,n);
        }
    }
}
