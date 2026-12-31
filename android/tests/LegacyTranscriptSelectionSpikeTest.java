package com.inpersonmeetkit.app;
import java.nio.charset.StandardCharsets;
import java.util.*;
import org.json.*;
import static com.inpersonmeetkit.app.LegacyTranscriptSelectionSpike.*;
/** Pure synthetic manifest/authority reference; no file or Android service access. */
public final class LegacyTranscriptSelectionSpikeTest {
 static final String INSTALL="a1000000-0000-4000-8000-000000000001",OTHER="a1000000-0000-4000-8000-000000000002",MEETING="a1000000-0000-4000-8000-000000000003",A="a1000000-0000-4000-8000-000000000010",B="a1000000-0000-4000-8000-000000000011",PHOTO="a1000000-0000-4000-8000-000000000012",BREAK="a1000000-0000-4000-8000-000000000013",NOTE="a1000000-0000-4000-8000-000000000014",NOW="2026-12-30T00:00:00Z",SHA=String.join("",Collections.nCopies(64,"a"));
 static int assertions;interface Call{void run()throws Exception;}static void yes(boolean b){if(!b)throw new AssertionError();assertions++;}static void reject(Call c)throws Exception{try{c.run();throw new AssertionError("must reject");}catch(Exception expected){assertions++;}}
 static Permit permit(){return new Permit(INSTALL,MEETING,"he",1,true,true,true,true);}
 static Permit p(String installation,String language,long generation,boolean explicit,boolean foreground,boolean idle,boolean model){return new Permit(installation,MEETING,language,generation,explicit,foreground,idle,model);}
 static JSONObject media(String id,String kind)throws Exception{return new JSONObject().put("id",id).put("kind",kind).put("captured_at",NOW).put("filename",id+(kind.equals("audio")?".m4a":".jpg")).put("mime",kind.equals("audio")?"audio/mp4":"image/jpeg").put("sha256",SHA).put("size_bytes",123);}
 static JSONObject text(String id,String kind,String value)throws Exception{return new JSONObject().put("id",id).put("kind",kind).put("captured_at",NOW).put("text",value);}
 static JSONObject fixture()throws Exception{return new JSONObject().put("meeting_id",MEETING).put("title","Synthetic only").put("state","finished").put("started_at",NOW).put("ended_at",NOW).put("consent",true).put("automatic_upload",false).put("delivery","local").put("endpoint","").put("token_key","").put("items",new JSONArray().put(media(A,"audio")).put(text(BREAK,"break","Pause")).put(media(PHOTO,"photo")).put(text(NOTE,"note","test")).put(media(B,"audio")));}
 static List<String> names(){return Arrays.asList("meeting.json",A+".m4a",B+".m4a",PHOTO+".jpg");}
 static Snapshot snapshot(JSONObject j)throws Exception{return new Snapshot(INSTALL,MEETING,1,j.toString().getBytes(StandardCharsets.UTF_8),names());}
 static Selection bindFixture(JSONObject j)throws Exception{return bind(permit(),p->snapshot(j));}
 static void bad(String field,Object value)throws Exception{reject(()->bindFixture(fixture().put(field,value)));}
 public static void main(String[]args)throws Exception{
  JSONObject j=fixture();Selection s=bindFixture(j);yes(s.ordered.size()==2&&s.ordered.get(0).id.equals(A)&&s.ordered.get(1).id.equals(B));yes(s.legacy&&!s.verifiedClosedAudioSet&&s.key.matches("[0-9a-f]{64}")&&!s.key.equals(s.sourceDigest));yes(bindFixture(j).key.equals(s.key));
  for(Permit invalid:Arrays.asList(p(INSTALL,"en",1,true,true,true,true),p(INSTALL,"he",1,false,true,true,true),p(INSTALL,"he",1,true,false,true,true),p(INSTALL,"he",1,true,true,false,true),p(INSTALL,"he",1,true,true,true,false),p(INSTALL,"he",0,true,true,true,true),p(OTHER,"he",1,true,true,true,true)))reject(()->bind(invalid,x->snapshot(fixture())));
  reject(()->bind(permit(),x->new Snapshot(INSTALL,MEETING,2,j.toString().getBytes(StandardCharsets.UTF_8),names())));reject(()->bind(permit(),x->new Snapshot(INSTALL,OTHER,1,j.toString().getBytes(StandardCharsets.UTF_8),names())));
  bad("consent",false);bad("consent","true");bad("automatic_upload",true);bad("automatic_upload","false");bad("delivery","pending");bad("delivery","local (recovery)");bad("state","recording");bad("endpoint","https://example.invalid");bad("token_key","not-read");bad("meeting_id",OTHER);bad("manifest_accepted",true);bad("acknowledged_items",new JSONArray().put(A));bad("recovery_required",true);bad("open_segment",new JSONObject());bad("open_photo",new JSONObject());bad("retained_camera_sources",new JSONArray().put(new JSONObject().put("id",PHOTO)));
  JSONObject changed=fixture();changed.getJSONArray("items").getJSONObject(0).put("sha256",String.join("",Collections.nCopies(64,"b")));yes(!bindFixture(changed).key.equals(s.key));reject(()->requireSameAtCommit(s,permit(),x->snapshot(changed)));requireSameAtCommit(s,permit(),x->snapshot(j));assertions++;
  JSONObject reordered=fixture();JSONArray arr=reordered.getJSONArray("items");JSONObject a=arr.getJSONObject(0),b=arr.getJSONObject(4);arr.put(0,b);arr.put(4,a);Selection next=bindFixture(reordered);yes(!next.key.equals(s.key)&&next.ordered.get(0).id.equals(B));
  for(String invalid:Arrays.asList("../"+A+".m4a",A+".jpg",B+".m4a")){JSONObject m=fixture();m.getJSONArray("items").getJSONObject(0).put("filename",invalid);reject(()->bindFixture(m));}
  for(Object invalid:Arrays.asList("123",-1,MAX_AUDIO_BYTES+1)){JSONObject m=fixture();m.getJSONArray("items").getJSONObject(0).put("size_bytes",invalid);reject(()->bindFixture(m));}
  String decimal=fixture().toString().replace("\"size_bytes\":123","\"size_bytes\":123.0");reject(()->bind(permit(),x->new Snapshot(INSTALL,MEETING,1,decimal.getBytes(StandardCharsets.UTF_8),names())));
  JSONObject duplicate=fixture();duplicate.getJSONArray("items").getJSONObject(4).put("id",A);reject(()->bindFixture(duplicate));
  for(List<String> inventory:Arrays.asList(Arrays.asList("meeting.json",A+".m4a",PHOTO+".jpg"),Arrays.asList("meeting.json",A+".m4a",B+".m4a",PHOTO+".jpg",OTHER+".m4a"),Arrays.asList("meeting.json",A+".m4a",B+".m4a",PHOTO+".jpg","meeting.json.bak")))reject(()->bind(permit(),x->new Snapshot(INSTALL,MEETING,1,j.toString().getBytes(StandardCharsets.UTF_8),inventory)));
  for(String invalid:Arrays.asList("{\"state\":\"finished\",\"state\":\"recording\"}","{\"state\":\"finished\",\"\\u0073tate\":\"recording\"}","{'state':'finished'}","{state:\"finished\"}","{} trailing","{\"m\":01}","{\"m\":\"\\uD800\"}","{\"m\":[1,]}","{\"m\":NaN}"))reject(()->bind(permit(),x->new Snapshot(INSTALL,MEETING,1,invalid.getBytes(StandardCharsets.UTF_8),names())));
  reject(()->bind(permit(),x->new Snapshot(INSTALL,MEETING,1,new byte[]{(byte)0xc3,0x28},names())));
  byte[] source=j.toString().getBytes(StandardCharsets.UTF_8);Snapshot snap=new Snapshot(INSTALL,MEETING,1,source,names());Arrays.fill(source,(byte)'x');yes(bind(permit(),x->snap).key.equals(s.key));
  JSONObject withEmoji=fixture();withEmoji.put("title","Synthetic \uD83D\uDE00");yes(bindFixture(withEmoji).ordered.size()==2);
  System.out.println("LEGACY_TRANSCRIPT_UNBOUND_SYNTHETIC checks="+assertions);
 }
}
