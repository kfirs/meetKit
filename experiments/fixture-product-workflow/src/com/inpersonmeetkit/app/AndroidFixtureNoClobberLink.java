package com.inpersonmeetkit.app;

import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;

/** Lab-only native, no-overwrite hard-link publication. No rename/copy or
 * fallback on unsupported filesystems. Finite diagnostics expose no paths. */
final class AndroidFixtureNoClobberLink {
    enum Stage { LINK_PATH, LINK_SOURCE_IDENTITY, LINK_EXISTS, LINK_PERMISSION, LINK_UNSUPPORTED, LINK_RESOURCE, LINK_OS_REJECTED, LINK_RESULT_IDENTITY }
    static final class Held extends IOException {
        private static final long serialVersionUID=1L;
        final Stage stage;
        Held(Stage stage){super(stage.name());this.stage=stage;}
    }
    private AndroidFixtureNoClobberLink(){}
    static void publish(Path destination,Path syncedTemp)throws Exception {
        final Path dest=destination.toAbsolutePath().normalize(),source=syncedTemp.toAbsolutePath().normalize(),parent=dest.getParent();
        final StructStat parentBefore;
        try{
            if(parent==null||!parent.equals(source.getParent())||source.equals(dest)||!Files.isDirectory(parent,LinkOption.NOFOLLOW_LINKS)||!parent.toFile().getCanonicalFile().equals(parent.toFile()))throw new Held(Stage.LINK_PATH);
            for(Path p=parent;p!=null;p=p.getParent())if(Files.isSymbolicLink(p))throw new Held(Stage.LINK_PATH);
            parentBefore=Os.lstat(parent.toString());if(!OsConstants.S_ISDIR(parentBefore.st_mode))throw new Held(Stage.LINK_PATH);
        }catch(Exception invalid){throw new Held(Stage.LINK_PATH);}
        final StructStat before;
        try{before=Os.lstat(source.toString());if(!OsConstants.S_ISREG(before.st_mode)||before.st_nlink!=1||before.st_dev!=parentBefore.st_dev||before.st_size<=0)throw new Held(Stage.LINK_SOURCE_IDENTITY);}catch(Exception invalid){throw new Held(Stage.LINK_SOURCE_IDENTITY);}
        if(Files.exists(dest,LinkOption.NOFOLLOW_LINKS)||Files.isSymbolicLink(dest))throw new Held(Stage.LINK_EXISTS);
        try{Os.link(source.toString(),dest.toString());}catch(ErrnoException rejected){throw new Held(classify(rejected.errno));}catch(Exception rejected){throw new Held(Stage.LINK_OS_REJECTED);}
        // Never remove an uncertain destination or overwrite an existing one.
        // Caller still syncs directory metadata before acknowledging success.
        try{
            StructStat p=Os.lstat(parent.toString()),a=Os.lstat(source.toString()),b=Os.lstat(dest.toString());
            if(!OsConstants.S_ISDIR(p.st_mode)||!same(parentBefore,p)||!OsConstants.S_ISREG(a.st_mode)||!OsConstants.S_ISREG(b.st_mode)||!same(before,a)||!same(a,b)||a.st_nlink!=2||b.st_nlink!=2||a.st_size!=before.st_size||b.st_size!=before.st_size)throw new Held(Stage.LINK_RESULT_IDENTITY);
        }catch(Exception uncertain){throw new Held(Stage.LINK_RESULT_IDENTITY);}
    }
    private static boolean same(StructStat a,StructStat b){return a.st_dev==b.st_dev&&a.st_ino==b.st_ino;}
    private static Stage classify(int errno){
        if(errno==OsConstants.EEXIST)return Stage.LINK_EXISTS;
        if(errno==OsConstants.EPERM||errno==OsConstants.EACCES)return Stage.LINK_PERMISSION;
        if(errno==OsConstants.ENOSYS||errno==OsConstants.EOPNOTSUPP||errno==OsConstants.EXDEV)return Stage.LINK_UNSUPPORTED;
        if(errno==OsConstants.ENOSPC||errno==OsConstants.EROFS)return Stage.LINK_RESOURCE;
        return Stage.LINK_OS_REJECTED;
    }
}
