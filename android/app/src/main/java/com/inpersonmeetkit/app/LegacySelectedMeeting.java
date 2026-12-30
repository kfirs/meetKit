package com.inpersonmeetkit.app;

import org.json.*;
import java.io.*;
import java.time.*;
import java.util.*;

/** Read-only projection of ONE legacy local record. Never infer agent or transcript authority. */
final class LegacySelectedMeeting {
    static final int PAGE=10, CAP=1000;
    static final class Row {
        final String kind,label,text,time,filename;
        final boolean saved,present;final long length,modified;
        Row(String kind,String label,String text,String time,String filename,boolean saved,File file){
            this.kind=kind;this.label=label;this.text=text;this.time=time;this.filename=filename;this.saved=saved;
            present=file!=null;length=present?file.length():0;modified=present?file.lastModified():0;
        }
        boolean playable(){return present&&!filename.isEmpty()&&("audio".equals(kind)||"photo".equals(kind));}
        boolean sameMedia(Row other){return playable()&&other.playable()&&kind.equals(other.kind)&&filename.equals(other.filename)&&saved==other.saved&&length==other.length&&modified==other.modified;}
    }
    final String id,title,started,finished,delivery;
    final boolean recovery,autoUpload,truncated;final int retainedCameraSources;
    final List<Row> rows;
    LegacySelectedMeeting(String id,JSONObject m,List<File> files)throws Exception{
        if(!FoundationPolicy.validId(id)||!id.equals(m.getString("meeting_id"))||!"finished".equals(m.getString("state")))throw new IOException("Meeting unavailable");
        this.id=id;JSONArray sources=m.optJSONArray("retained_camera_sources");JSONObject pendingCamera=m.optJSONObject("open_photo");retainedCameraSources=(sources==null?0:sources.length())+(pendingCamera!=null&&pendingCamera.optInt("stage_version")!=1?1:0);title=limited(m.optString("title","Meeting"),240);
        started=date(m.optString("started_at"));finished=date(m.optString("ended_at"));delivery=m.optString("delivery","");
        recovery=m.optBoolean("recovery_required")||delivery.startsWith("local (");autoUpload=m.optBoolean("automatic_upload")&&!recovery;
        LinkedHashMap<String,File> available=new LinkedHashMap<>();
        for(File f:files)if(FoundationPolicy.validAsset(f.getName())&&f.isFile()&&f.length()>0)available.put(f.getName(),f);
        Set<String> committed=new HashSet<>();List<Row> result=new ArrayList<>();boolean cut=false;
        JSONArray items=m.getJSONArray("items");
        for(int i=0;i<items.length();i++){
            JSONObject item=items.getJSONObject(i);String k=item.optString("kind"),name=item.optString("filename"),time=date(item.optString("captured_at"));
            if("note".equals(k)||"highlight".equals(k)){
                if(result.size()<CAP)result.add(new Row(k,"note".equals(k)?"Saved note":"Marked moment",limited(item.optString("text"),4000),time,"",true,null));else cut=true;
            }else if(("audio".equals(k)&&name.endsWith(".m4a")||"photo".equals(k)&&name.endsWith(".jpg"))&&FoundationPolicy.validAsset(name)&&committed.add(name)){
                File f=available.get(name);if(result.size()<CAP)result.add(new Row(k,(f==null?"Unavailable saved ":"Saved local ")+("audio".equals(k)?"audio":"photo"),"",time,name,true,f));else cut=true;
            }
        }
        for(Map.Entry<String,File> f:available.entrySet())if(!committed.contains(f.getKey())){
            if(result.size()>=CAP){cut=true;break;}
            String k=f.getKey().endsWith(".m4a")?"audio":"photo";result.add(new Row(k,"Unverified partial "+k,"","Time not verified",f.getKey(),false,f.getValue()));
        }
        truncated=cut;rows=Collections.unmodifiableList(result);
    }
    static String limited(String value,int max){return value.length()<=max?value:value.substring(0,max)+"…";}
    static String date(String value){try{return Instant.parse(value).toString();}catch(Exception bad){return "Time not verified";}}
    static int page(int requested,int count){return Math.max(0,Math.min(requested,Math.max(0,count-1)/PAGE));}
    String transferExplanation(){return retainedCameraSources>0?"Camera source retained privately · local only. Safe cleanup not yet available.":recovery?"Recovery required · local only":autoUpload?"Private server upload was enabled for this meeting. This is not agent delivery.":"Automatic upload was not enabled for this meeting.";}
    String agentExplanation(){return ProductPreferences.agentEligibility(delivery)+" Current settings do not retarget previous meetings.";}
}
