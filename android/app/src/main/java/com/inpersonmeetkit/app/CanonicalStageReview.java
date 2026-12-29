package com.inpersonmeetkit.app;

import java.io.*;
import java.util.*;
import org.json.*;

/** Metadata only, one explicitly selected meeting; never returns raw paths or opens media. */
final class CanonicalStageReview {
    static final int MAX_PAGE=20;
    interface Proofs{boolean cleanupAvailable(String meeting,String photo);}
    private static final class Request {
        final String photo;final int sequence;String result="pending";
        Request(String photo,int sequence){this.photo=photo;this.sequence=sequence;}
    }
    private static List<Request> requests(String meeting,JSONObject view)throws Exception{
        JSONArray events=view.getJSONArray("events");
        if(events.length()>NativeTimeline.MAX_EVENTS)throw new IOException("camera_review_limit");
        List<Request> list=new ArrayList<>();Request pending=null;
        for(int n=0;n<events.length();n++){
            JSONObject e=events.getJSONObject(n);
            if(!meeting.equals(e.getString("meeting_id")))throw new IOException("camera_review_scope");
            String type=e.getString("type");JSONObject p=e.getJSONObject("payload");
            if("photo_requested".equals(type)){pending=new Request(p.getString("photo_id"),e.getInt("sequence"));list.add(pending);}
            else if("photo_saved".equals(type)||"photo_canceled".equals(type)){
                if(pending==null||!pending.photo.equals(p.getString("photo_id")))throw new IOException("camera_review_conflict");
                pending.result="photo_saved".equals(type)?"saved":"canceled";pending=null;
            }else if("interrupted".equals(type)&&pending!=null){pending.result="interrupted";pending=null;}
        }
        return list;
    }
    private static JSONObject metadata(File root,String meeting,Request r,Proofs proofs)throws Exception{
        long bytes=-1;String availability="unavailable";boolean cleanup=false;
        try{
            File file=CanonicalPhotoStaging.stage(root,meeting,r.photo);
            if(file.isFile()){
                bytes=file.length();availability=bytes>CanonicalPhotoStaging.MAX_BYTES?"retained_oversize":"retained";
                cleanup="canceled".equals(r.result)&&bytes==0&&proofs.cleanupAvailable(meeting,r.photo);
            }
        }catch(IOException unsafe){/* metadata remains unavailable; never expose path */}
        return new JSONObject().put("photo_id",r.photo).put("request_sequence",r.sequence).put("journal_result",r.result)
            .put("availability",availability).put("observed_bytes",bytes<0?JSONObject.NULL:bytes)
            .put("closure",cleanup?"never_exposed_this_process":"unproven").put("cleanup_available",cleanup);
    }
    static JSONObject page(File root,String meeting,JSONObject view,int beforeSequence,Proofs proofs)throws Exception{
        if(beforeSequence<0||beforeSequence>NativeTimeline.MAX_EVENTS+1)throw new IOException("camera_review_cursor");
        List<Request> all=requests(meeting,view);JSONArray items=new JSONArray();int next=0;
        int cursor=beforeSequence==0?NativeTimeline.MAX_EVENTS+1:beforeSequence;
        for(int n=all.size()-1;n>=0;n--){
            Request r=all.get(n);if(r.sequence>=cursor)continue;
            if(items.length()==MAX_PAGE){next=items.getJSONObject(items.length()-1).getInt("request_sequence");break;}
            items.put(metadata(root,meeting,r,proofs));
        }
        return new JSONObject().put("meeting_id",meeting).put("items",items).put("next_before_sequence",next);
    }
    static JSONObject selected(File root,String meeting,String photo,JSONObject view,Proofs proofs)throws Exception{
        if(!FoundationPolicy.validId(photo))throw new IOException("camera_review_scope");
        for(Request r:requests(meeting,view))if(r.photo.equals(photo))return metadata(root,meeting,r,proofs);
        throw new IOException("camera_review_scope");
    }
}
