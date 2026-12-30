package android.content;
import java.io.File;
/** Synthetic test only. */
public final class Context{
 public final File dir;public Context(File d){dir=d;}
 public File getFilesDir(){return new File(dir,"files");}
 public File getNoBackupFilesDir(){return new File(dir,"no_backup");}
}
