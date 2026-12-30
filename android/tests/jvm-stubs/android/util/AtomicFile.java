package android.util;
import java.io.*;
import java.nio.file.*;
/** Local test double implementing atomic replacement; Android fault behavior requires instrumentation. */
public final class AtomicFile {
    private final File base,pending;
    /** Test-only simulates a finishWrite that silently fails to replace base. */
    public static volatile boolean skipNextFinish;
    public static volatile String skipFinishForName;
    public AtomicFile(File file){base=file;pending=new File(file.getPath()+".test-new");}
    public FileOutputStream startWrite()throws IOException{return new FileOutputStream(pending);}
    public byte[] readFully()throws IOException{return Files.readAllBytes(base.toPath());}
    public void finishWrite(FileOutputStream stream)throws IOException{stream.getFD().sync();stream.close();if(skipNextFinish||base.getName().equals(skipFinishForName)){skipNextFinish=false;skipFinishForName=null;Files.deleteIfExists(pending.toPath());return;}Files.move(pending.toPath(),base.toPath(),StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);}
    public void failWrite(FileOutputStream stream){try{stream.close();Files.deleteIfExists(pending.toPath());}catch(IOException ignored){}}
}
