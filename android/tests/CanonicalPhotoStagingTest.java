package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.util.Arrays;

public final class CanonicalPhotoStagingTest {
    static int n;
    static void check(boolean b){n++;if(!b)throw new AssertionError(n);}
    interface Work{void run()throws Exception;}
    static void rejected(Work w)throws Exception{try{w.run();throw new AssertionError("accepted invalid");}catch(IOException expected){n++;}}
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("meetkit-photo-staging");
        try{
            String a="00000000-0000-0000-0000-000000000001",b="00000000-0000-0000-0000-000000000002";
            File target=Files.createFile(root.resolve(a+".jpg")).toFile();
            File stage=CanonicalPhotoStaging.allocate(target,b);
            check(stage.isFile()&&stage.length()==0&&!stage.equals(target));
            rejected(()->CanonicalPhotoStaging.allocate(target,b));
            rejected(()->CanonicalPhotoStaging.copyExact(stage,target));
            Files.write(stage.toPath(),new byte[]{1,2,3,4});
            // A camera FD can outlive callback/revoke. Both successful and empty
            // canceled staging files must remain addressable after late writes.
            try(RandomAccessFile camera=new RandomAccessFile(stage,"rw")){
                CanonicalPhotoStaging.copyExact(stage,target);
                check(Arrays.equals(Files.readAllBytes(target.toPath()),new byte[]{1,2,3,4}));
                rejected(()->CanonicalPhotoStaging.copyExact(stage,target));
                check(CanonicalPhotoStaging.retainAfterCallback(stage)==4);
                camera.seek(0);camera.write(new byte[]{9,2,3,4});camera.getFD().sync();
                check(Arrays.equals(Files.readAllBytes(target.toPath()),new byte[]{1,2,3,4}));
                check(stage.exists()&&Arrays.equals(Files.readAllBytes(stage.toPath()),new byte[]{9,2,3,4}));
                check(target.isFile()&&target.length()==4);
            }
            String c="00000000-0000-0000-0000-000000000003",d="00000000-0000-0000-0000-000000000004";
            File canceledTarget=Files.createFile(root.resolve(c+".jpg")).toFile();
            File canceled=CanonicalPhotoStaging.allocate(canceledTarget,d);
            try(RandomAccessFile camera=new RandomAccessFile(canceled,"rw")){
                check(CanonicalPhotoStaging.retainAfterCallback(canceled)==0&&canceledTarget.length()==0); // callback observes empty
                camera.write(new byte[]{7,8,9});camera.getFD().sync();
                check(canceled.exists()&&Arrays.equals(Files.readAllBytes(canceled.toPath()),new byte[]{7,8,9}));
                check(canceledTarget.length()==0); // canceled media never becomes canonical
            }
            File alias=root.resolve("alias").toFile();Files.createSymbolicLink(alias.toPath(),target.toPath());
            rejected(()->CanonicalPhotoStaging.copyExact(alias,canceledTarget));check(target.isFile());
            System.out.println(n+" synthetic photo staging checks passed");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(root)){paths.sorted(java.util.Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException e){throw new RuntimeException(e);}});}}
    }
}
