package com.inpersonmeetkit.app;

import android.content.Context;import android.util.AtomicFile;
import org.json.*;import java.io.*;import java.time.Instant;import java.util.*;import java.security.MessageDigest;

final class MeetingStore {
    static String now(){return Instant.now().toString();}
    static String id(){return UUID.randomUUID().toString();}
    static boolean validId(String s){try{return UUID.fromString(s).toString().equals(s);}catch(Exception e){return false;}}
    static File root(Context c){File f=new File(c.getFilesDir(),"meetings");f.mkdirs();return f;}
    static File dir(Context c,String id){if(!validId(id))throw new IllegalArgumentException("Invalid meeting ID");return new File(root(c),id);}
    static File asset(Context c,String id,String name){if(!name.matches("[0-9a-f-]{36}\\.(m4a|jpg)"))throw new IllegalArgumentException("Invalid filename");return new File(dir(c,id),name);}
    static synchronized JSONObject load(Context c,String id) throws Exception {
        return new JSONObject(new String(new AtomicFile(new File(dir(c,id),"meeting.json")).readFully(),java.nio.charset.StandardCharsets.UTF_8));
    }
    static synchronized void save(Context c,JSONObject j)throws Exception {
        File d=dir(c,j.getString("meeting_id")); if(!d.exists()&&!d.mkdirs())throw new IOException("Cannot create meeting");
        AtomicFile af=new AtomicFile(new File(d,"meeting.json"));FileOutputStream o=af.startWrite();
        try{o.write(j.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));af.finishWrite(o);}catch(Exception e){af.failWrite(o);throw e;}
    }
    static synchronized JSONObject create(Context c,String title,String endpoint,String key,boolean upload)throws Exception{
        JSONObject j=new JSONObject().put("meeting_id",id()).put("title",title).put("started_at",now()).put("consent",true)
          .put("items",new JSONArray()).put("state","recording").put("automatic_upload",upload).put("endpoint",endpoint).put("token_key",key);
        save(c,j);return j;
    }
    static synchronized void add(Context c,String meeting,JSONObject item)throws Exception{JSONObject j=load(c,meeting);j.getJSONArray("items").put(item);save(c,j);}
    static JSONObject media(String item,String kind,File f,String when)throws Exception{
        MessageDigest h=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)h.update(b,0,n);}
        StringBuilder hex=new StringBuilder();for(byte b:h.digest())hex.append(String.format(Locale.ROOT,"%02x",b&255));
        return new JSONObject().put("id",item).put("kind",kind).put("captured_at",when).put("filename",f.getName())
          .put("mime",kind.equals("audio")?"audio/mp4":"image/jpeg").put("sha256",hex.toString()).put("size_bytes",f.length());
    }
    static synchronized void addText(Context c,String meeting,String kind,String text)throws Exception{add(c,meeting,new JSONObject().put("id",id()).put("kind",kind).put("captured_at",now()).put("text",text));}
    static String active(Context c){return c.getSharedPreferences("state",0).getString("active","");}
    static void active(Context c,String id){c.getSharedPreferences("state",0).edit().putString("active",id).commit();}
    static synchronized void state(Context c,String id,String state)throws Exception{JSONObject j=load(c,id);j.put("state",state);save(c,j);}
    static synchronized JSONObject finish(Context c,String id)throws Exception{
        JSONObject j=load(c,id);j.put("ended_at",now()).put("state","finished").put("delivery",j.getBoolean("automatic_upload")?"pending":"local");save(c,j);return j;
    }
    static synchronized void delivery(Context c,String id,String status)throws Exception{JSONObject j=load(c,id);j.put("delivery",status);save(c,j);}
    static JSONObject manifest(JSONObject j)throws Exception{
        JSONObject m=new JSONObject();for(String key:new String[]{"meeting_id","title","started_at","ended_at","consent","items"})m.put(key,j.get(key));return m;
    }
    static List<JSONObject> list(Context c){ArrayList<JSONObject> out=new ArrayList<>();File[] dirs=root(c).listFiles();if(dirs!=null)for(File d:dirs)try{out.add(load(c,d.getName()));}catch(Exception ignored){}out.sort((a,b)->b.optString("started_at").compareTo(a.optString("started_at")));return out;}
}
