package com.inpersonmeetkit.app;
import java.io.*;
import java.nio.file.*;
import java.awt.image.BufferedImage;
import javax.imageio.ImageIO;
import java.util.Arrays;
final class BoundedPhotoJpegTest {
    private static int checks;
    private static void check(boolean b,String label){checks++;if(!b)throw new AssertionError(label);}
    private static void reject(File f,byte[] b)throws Exception{
        Files.write(f.toPath(),b);boolean failed=false;
        try{BoundedPhotoJpeg.inspect(f);}catch(IOException expected){failed=true;}
        check(failed,"malformed/unsupported input should fail");
    }
    public static void main(String[] args)throws Exception{
        Path root=Files.createTempDirectory("bounded-photo").toRealPath();File f=root.resolve("fixture.jpg").toFile();
        try{
            BufferedImage image=new BufferedImage(80,40,BufferedImage.TYPE_INT_RGB);
            ByteArrayOutputStream out=new ByteArrayOutputStream();check(ImageIO.write(image,"jpeg",out),"JPEG writer");
            byte[] jpeg=out.toByteArray();
            Files.write(f.toPath(),jpeg);BoundedPhotoJpeg.inspect(f);
            check(Arrays.equals(jpeg,Files.readAllBytes(f.toPath())),"original bytes untouched");
            reject(f,Arrays.copyOf(jpeg,jpeg.length-2));
            reject(f,new byte[]{(byte)255,(byte)216,(byte)255,(byte)217});
            ByteArrayOutputStream trailer=new ByteArrayOutputStream();trailer.write(jpeg);trailer.write(new byte[]{0,0,0,8,102,116,121,112});reject(f,trailer.toByteArray());
            trailer.reset();trailer.write(jpeg);trailer.write(jpeg);reject(f,trailer.toByteArray());
            // Forged MPF signature cannot authorize an unrelated second
            // image; no appended auxiliary format is qualified yet.
            trailer.reset();trailer.write(jpeg,0,2);trailer.write(new byte[]{(byte)255,(byte)226,0,6,'M','P','F',0});trailer.write(jpeg,2,jpeg.length-2);trailer.write(jpeg);
            byte[] mpf=trailer.toByteArray();reject(f,mpf);
            reject(f,Arrays.copyOf(mpf,mpf.length-1));
            trailer.write(jpeg);reject(f,trailer.toByteArray());
            trailer.write(7);reject(f,trailer.toByteArray());
            BoundedPhotoJpeg.dimensions(10000,9000);check(LocalMediaPresentation.photoSample(10000,9000)==16,"bounded 90MP sample");
            try{BoundedPhotoJpeg.dimensions(20000,20000);throw new AssertionError("large accepted");}catch(IOException expected){checks++;}
            try{BoundedPhotoJpeg.dimensions(65535,1);throw new AssertionError("edge accepted");}catch(IOException expected){checks++;}
            System.out.println("BoundedPhotoJpeg: "+checks+" checks passed; host structural only.");
        }finally{Files.deleteIfExists(f.toPath());Files.deleteIfExists(root);}
    }
}
