package com.inpersonmeetkit.app;
import java.io.*;import java.nio.file.*;import java.util.*;
public final class LegacyCameraAdmissionTest {
    static int n;
    static void expect(boolean ok){n++;if(!ok)throw new AssertionError(n);}
    static final String M="00000000-0000-0000-0000-000000000001",P="00000000-0000-0000-0000-000000000002",G="00000000-0000-0000-0000-000000000003",NEW="00000000-0000-0000-0000-000000000004";
    static boolean eligible(long actual,boolean fg,boolean busy,String mic,String generation,boolean receipt,boolean conflict){
        return LegacyCameraAdmission.eligible(M,G,1,M,"recording",mic,M,generation,actual,fg,true,true,busy,receipt,conflict);
    }
    static void fails(Work w)throws Exception{try{w.run();throw new AssertionError("unexpected accept");}catch(IOException expected){n++;}}
    interface Work{void run()throws Exception;}
    public static void main(String[] a)throws Exception{
        Path tmp=Files.createTempDirectory("camera-alias-proof");try{
            Path actual=Files.createDirectory(tmp.resolve("actual")),osAlias=Files.createSymbolicLink(tmp.resolve("alias"),actual);
            Path root=Files.createDirectory(actual.resolve("meetings"));Files.createDirectory(root.resolve(M));
            File trusted=LegacyCameraAdmission.trustedMeetingRoot(osAlias.toFile());
            expect(trusted.equals(root.toFile().getCanonicalFile()));
            File target=LegacyCameraAdmission.target(trusted,M,P);expect(target.getParentFile().getCanonicalFile().equals(root.resolve(M).toFile()));
            Files.createSymbolicLink(target.toPath(),tmp.resolve("outside"));fails(()->LegacyCameraAdmission.target(trusted,M,P));
            Files.delete(target.toPath());Files.createDirectory(root.resolve(NEW));Files.createSymbolicLink(root.resolve(G),root.resolve(NEW));fails(()->LegacyCameraAdmission.target(trusted,G,P));
            Path other=Files.createDirectory(tmp.resolve("other"));Files.createSymbolicLink(other.resolve("meetings"),root);fails(()->LegacyCameraAdmission.trustedMeetingRoot(other.toFile()));
            expect(eligible(1,true,false,M,G,true,false));
            expect(!eligible(1,false,false,M,G,true,false)); // background
            expect(!eligible(2,true,false,M,G,true,false)); // left/returned: stale epoch
            expect(!eligible(1,true,true,M,G,true,false)); // notification pause pending
            expect(!eligible(1,true,false,"",G,true,false)); // pause complete
            expect(!eligible(1,true,false,M,NEW,true,false)); // resumed different generation
            expect(!eligible(1,true,false,M,G,false,false)); // durable request absent
            expect(!eligible(1,true,false,M,G,true,true)); // conflicting pending selection
            System.out.println(n+" synthetic camera admission checks passed");
        }finally{try(java.util.stream.Stream<Path> paths=Files.walk(tmp)){paths.sorted(Comparator.reverseOrder()).forEach(p->{try{Files.deleteIfExists(p);}catch(IOException e){throw new UncheckedIOException(e);}});}}
    }
}
