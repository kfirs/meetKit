package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

public final class UploadIntegrityTest {
    private static int checks;
    static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    static void reject(UploadAttemptFence.Action action)throws Exception{
        try{action.run();throw new AssertionError("Expected rejection");}catch(IOException expected){checks++;}
    }
    static String hash(byte[] b)throws Exception{
        StringBuilder s=new StringBuilder();for(byte v:MessageDigest.getInstance("SHA-256").digest(b))s.append(String.format(Locale.ROOT,"%02x",v&255));return s.toString();
    }
    public static void main(String[] args)throws Exception{
        check(UploadIntegrity.maySchedule(false,89));check(!UploadIntegrity.maySchedule(false,90));check(!UploadIntegrity.maySchedule(false,150));
        check(UploadIntegrity.maySchedule(true,150));check(!UploadIntegrity.maySchedule(true,-1));
        String m="12345678-1234-1234-1234-123456789012",i="12345678-1234-1234-1234-123456789013";
        check(UploadIntegrity.itemKey(m,i).equals("meeting:"+m+":item:"+i));
        try{UploadIntegrity.itemKey(m,"x");throw new AssertionError();}catch(IllegalArgumentException e){checks++;}
        Path dir=Files.createTempDirectory("upload-integrity-fixture");
        Path file=dir.resolve("sample");
        try{
            byte[] b=new byte[150000];new Random(42).nextBytes(b);Files.write(file,b);String h=hash(b);
            try(UploadIntegrity.Verified v=UploadIntegrity.open(file.toFile(),b.length,h,()->{})){
                ByteArrayOutputStream out=new ByteArrayOutputStream();v.copy(out,()->{});check(Arrays.equals(out.toByteArray(),b));check(v.bytes==b.length&&v.sha.equals(h));
            }
            reject(()->UploadIntegrity.open(file.toFile(),b.length-1,h,()->{}));reject(()->UploadIntegrity.open(file.toFile(),b.length,String.join("",Collections.nCopies(64,"0")),()->{}));
            reject(()->UploadIntegrity.open(file.toFile(),b.length,h.toUpperCase(Locale.ROOT),()->{}));
            reject(()->UploadIntegrity.open(file.toFile(),UploadIntegrity.MAX_MEDIA_BYTES+1,h,()->{}));
            reject(()->UploadIntegrity.open(file.toFile(),b.length,h,()->{throw new IOException("cancelled");}));
            try(UploadIntegrity.Verified v=UploadIntegrity.open(file.toFile(),b.length,h,()->{})){
                try(RandomAccessFile r=new RandomAccessFile(file.toFile(),"rw")){r.seek(0);r.write(b[0]^1);}
                ByteArrayOutputStream out=new ByteArrayOutputStream();reject(()->v.copy(out,()->{}));check(out.size()==0);
            }
            Files.write(file,b);
            try(UploadIntegrity.Verified v=UploadIntegrity.open(file.toFile(),b.length,h,()->{})){
                try(RandomAccessFile r=new RandomAccessFile(file.toFile(),"rw")){r.seek(70000);r.write(b[70000]^1);}
                ByteArrayOutputStream out=new ByteArrayOutputStream();reject(()->v.copy(out,()->{}));check(out.size()==65536);check(Arrays.equals(out.toByteArray(),Arrays.copyOf(b,65536)));
            }
            Files.write(file,b);
            try(UploadIntegrity.Verified v=UploadIntegrity.open(file.toFile(),b.length,h,()->{})){
                ByteArrayOutputStream out=new ByteArrayOutputStream();reject(()->v.copy(out,()->{throw new IOException("cancelled");}));check(out.size()==0);
            }
        }finally{Files.deleteIfExists(file);Files.deleteIfExists(dir);}
        System.out.println("Upload integrity checks passed: "+checks);
    }
}
