package android.content;
import java.io.File;
import java.util.HashMap;
import java.util.Map;
/** Host test double, never included in Android app. */
public final class Context {
    private final File dir;
    private final Map<String,SharedPreferences> preferences=new HashMap<>();
    public Context(File dir){this.dir=dir;}
    public File getFilesDir(){return dir;}
    public Context getApplicationContext(){return this;}
    public String getPackageName(){return "com.inpersonmeetkit.app";}
    public File getNoBackupFilesDir(){File backup=new File(dir,"no_backup");backup.mkdirs();return backup;}
    public SharedPreferences getSharedPreferences(String key,int mode){return preferences.computeIfAbsent(key,k->new SharedPreferences());}
}
