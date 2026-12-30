package com.inpersonmeetkit.app;
import android.content.Context;
import java.io.*;
import java.nio.file.*;
final class MeetingStore {static String active="";static String legacyPreference(Context c){return active;}}
final class CaptureService {static boolean idle=true;static boolean processingQuiescent(){return idle;}}
final class CaptureOwnership {
 enum Mode {NONE,LEGACY,CANONICAL}
 static boolean provisioned;static Mode mode=Mode.NONE;
 static final class Owner {final Mode mode;Owner(Mode m){mode=m;}}
 static boolean provisionedOrRequired(Context c){return provisioned;}
 static Owner current(Context c){return new Owner(mode);}
 static boolean anyFile(File f){return f.exists()||new File(f.getPath()+".bak").exists()||new File(f.getPath()+".new").exists();}
}
final class LegacyAudioSealPlatform {static String owner;static String installation(Context c){return owner;}}
final class LegacyCameraAdmission {static File trustedMeetingRoot(File f)throws IOException{return new File(f.getCanonicalFile(),"meetings");}}
final class CanonicalPhotoStaging {static boolean safe(File f)throws IOException{return !Files.isSymbolicLink(f.toPath())&&f.getCanonicalFile().equals(f.getAbsoluteFile());}}
