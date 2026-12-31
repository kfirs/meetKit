package com.inpersonmeetkit.app;

import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Files;
import java.nio.file.LinkOption;

/** Android-specific strict directory fsync for the isolated lab. Never turns
 * an unsupported or failed durability call into success. No fallback. */
final class AndroidSelectedTranscriptDirectorySync {
    enum Stage {DIRECTORY_PATH,DIRECTORY_OPEN,DIRECTORY_IDENTITY,DIRECTORY_FSYNC,DIRECTORY_CLOSE}
    static final class Held extends IOException {
        private static final long serialVersionUID=1L;
        final Stage stage;
        Held(Stage stage){super(stage.name());this.stage=stage;}
    }
    private AndroidSelectedTranscriptDirectorySync() {}
    static void sync(Path path)throws Exception {
        if(android.os.Build.VERSION.SDK_INT<27)throw new Held(Stage.DIRECTORY_OPEN);
        final Path directory=path.toAbsolutePath().normalize();
        final File file=directory.toFile();
        final StructStat before;
        try{
            if(!Files.isDirectory(directory,LinkOption.NOFOLLOW_LINKS)||!file.getCanonicalFile().equals(file))throw new Held(Stage.DIRECTORY_PATH);
            for(Path p=directory;p!=null;p=p.getParent())if(Files.isSymbolicLink(p))throw new Held(Stage.DIRECTORY_PATH);
            before=Os.lstat(file.getPath());
            if(!OsConstants.S_ISDIR(before.st_mode))throw new Held(Stage.DIRECTORY_PATH);
        }catch(Exception invalid){throw new Held(Stage.DIRECTORY_PATH);}
        final FileDescriptor fd;
        // Android public SDK does not expose O_DIRECTORY. O_NONBLOCK avoids
        // blocking on a substituted non-directory; fstat must prove the same
        // directory inode immediately, before any fsync.
        try{fd=Os.open(file.getPath(),OsConstants.O_RDONLY|OsConstants.O_NOFOLLOW|OsConstants.O_CLOEXEC|OsConstants.O_NONBLOCK,0);}
        catch(Exception invalid){throw new Held(Stage.DIRECTORY_OPEN);}
        Held failed=null;
        try {
            final StructStat opened;
            try{opened=Os.fstat(fd);requireSame(before,opened);}catch(Exception invalid){throw new Held(Stage.DIRECTORY_IDENTITY);}
            try{Os.fsync(fd);}catch(Exception invalid){throw new Held(Stage.DIRECTORY_FSYNC);}
            try{requireSame(opened,Os.lstat(file.getPath()));}catch(Exception invalid){throw new Held(Stage.DIRECTORY_IDENTITY);}
        } catch(Held unavailable){failed=unavailable;throw unavailable;}
        finally{try{Os.close(fd);}catch(Exception unavailable){if(failed==null)throw new Held(Stage.DIRECTORY_CLOSE);}}
    }
    private static void requireSame(StructStat a,StructStat b)throws IOException {
        if(!OsConstants.S_ISDIR(a.st_mode)||!OsConstants.S_ISDIR(b.st_mode)||a.st_dev!=b.st_dev||a.st_ino!=b.st_ino)throw new Held(Stage.DIRECTORY_IDENTITY);
    }
}
