package android.content;
import java.util.HashMap;
import java.util.Map;
/** In-memory Android preferences double: no persistence fidelity claimed. */
public final class SharedPreferences {
    private final Map<String,String> values=new HashMap<>();
    public String getString(String k,String d){return values.getOrDefault(k,d);}
    public Editor edit(){return new Editor();}
    public final class Editor {
        private final Map<String,String> changes=new HashMap<>();
        public Editor putString(String k,String v){changes.put(k,v);return this;}
        public boolean commit(){values.putAll(changes);return true;}
    }
}
