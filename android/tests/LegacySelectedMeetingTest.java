package com.inpersonmeetkit.app;
import org.json.*;
import java.nio.file.*;
import java.io.*;
import java.util.*;

final class LegacySelectedMeetingTest{
    static int checks;
    static void ok(boolean pass){checks++;if(!pass)throw new AssertionError("check "+checks);}
    static final String MID="00000000-0000-4000-8000-000000000001";
    static final String AT="2026-12-29T10:00:00Z";
    static JSONObject base(String id,JSONArray items)throws Exception{return new JSONObject().put("meeting_id",id).put("state","finished").put("title","פגישה synthetic").put("started_at",AT).put("ended_at",AT).put("delivery","local").put("automatic_upload",false).put("items",items);}
    static JSONObject row(String kind,String name)throws Exception{return new JSONObject().put("kind",kind).put("filename",name).put("captured_at",AT);}
    static void rejected(JSONObject j)throws Exception{checks++;try{new LegacySelectedMeeting(MID,j,Collections.emptyList());}catch(IOException e){return;}throw new AssertionError("accepted wrong state");}
    public static void main(String[] args)throws Exception{
        Path dir=Files.createTempDirectory("inperson-meetkit-synthetic-detail-");
        try{
            String audio="00000000-0000-4000-8000-000000000002.m4a",missing="00000000-0000-4000-8000-000000000003.jpg",raw="00000000-0000-4000-8000-000000000004.jpg";
            Path a=Files.write(dir.resolve(audio),new byte[]{1,2,3}),r=Files.write(dir.resolve(raw),new byte[]{4,5});
            JSONArray items=new JSONArray().put(row("note","").put("text","Synthetic note")).put(row("audio",audio)).put(row("photo",missing)).put(row("highlight","").put("text","Marked")).put(row("audio","../../sample.m4a"));
            JSONObject fixture=base(MID,items);
            LegacySelectedMeeting m=new LegacySelectedMeeting(MID,fixture,Arrays.asList(a.toFile(),r.toFile()));
            ok(m.id.equals(MID)&&m.started.equals(AT)&&m.finished.equals(AT)&&m.title.startsWith("פגישה"));
            ok(m.rows.size()==5);ok(m.rows.get(0).text.equals("Synthetic note"));ok(m.rows.get(1).playable()&&m.rows.get(1).saved);
            ok(!m.rows.get(2).playable()&&m.rows.get(2).label.startsWith("Unavailable"));
            ok(m.rows.get(3).kind.equals("highlight"));ok(m.rows.get(4).playable()&&!m.rows.get(4).saved&&m.rows.get(4).time.equals("Time not verified"));
            ok(m.transferExplanation().contains("not enabled")&&m.agentExplanation().contains("Current settings do not retarget"));
            ok(m.agentExplanation().contains("unavailable"));
            LegacySelectedMeeting m2=new LegacySelectedMeeting(MID,fixture,Arrays.asList(r.toFile(),a.toFile()));
            ok(m.rows.get(1).sameMedia(m2.rows.get(1)));ok(!m.rows.get(1).sameMedia(m2.rows.get(4)));
            Files.write(a,new byte[]{1});LegacySelectedMeeting m3=new LegacySelectedMeeting(MID,fixture,Arrays.asList(a.toFile(),r.toFile()));ok(!m.rows.get(1).sameMedia(m3.rows.get(1)));
            LegacySelectedMeeting uploaded=new LegacySelectedMeeting(MID,base(MID,items).put("delivery","uploaded (server accepted: synthetic)").put("automatic_upload",true),Collections.emptyList());
            ok(uploaded.transferExplanation().contains("not agent delivery")&&uploaded.agentExplanation().contains("no verified agent handoff"));
            LegacySelectedMeeting recovery=new LegacySelectedMeeting(MID,base(MID,items).put("delivery","local (interrupted)").put("automatic_upload",true),Collections.emptyList());
            ok(recovery.recovery&&!recovery.autoUpload&&recovery.transferExplanation().contains("local only"));
            rejected(base("00000000-0000-4000-8000-000000000005",items));rejected(base(MID,items).put("state","recording"));
            ok(LegacySelectedMeeting.date("bad").equals("Time not verified"));ok(LegacySelectedMeeting.date("not even close").equals("Time not verified"));
            for(int n:new int[]{0,1,9,10,11,999,1000})for(int requested:new int[]{-1,0,1,99,100,1000}){
                int page=LegacySelectedMeeting.page(requested,n),from=page*LegacySelectedMeeting.PAGE,to=Math.min(n,from+LegacySelectedMeeting.PAGE);
                ok(from>=0&&to>=from&&to-from<=10&&to<=n);
            }
            JSONArray many=new JSONArray();for(int i=0;i<1001;i++)many.put(row("note","").put("text","row "+i));
            LegacySelectedMeeting capped=new LegacySelectedMeeting(MID,base(MID,many),Collections.emptyList());
            ok(capped.rows.size()==1000&&capped.truncated&&capped.rows.get(999).text.equals("row 999"));
            System.out.println("LegacySelectedMeeting: "+checks+" checks passed");
        }finally{try(java.util.stream.Stream<Path> files=Files.list(dir)){for(Path path:(Iterable<Path>)files::iterator)Files.deleteIfExists(path);}Files.deleteIfExists(dir);}
    }
}
