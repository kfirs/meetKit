package com.inpersonmeetkit.app;
import java.time.ZoneId;
import java.util.Locale;
public final class FinishUiOutcomeTest {
 static int checks;
 static void ok(boolean yes){checks++;if(!yes)throw new AssertionError(checks);}
 public static void main(String[] args){
  ok(FinishUiOutcome.evaluate("finished",false,false,false,false,100).contains("saved locally"));
  for(int mask=1;mask<16;mask++)ok(FinishUiOutcome.evaluate("finished",(mask&1)!=0,(mask&2)!=0,(mask&4)!=0,(mask&8)!=0,5000).isEmpty());
  ok(FinishUiOutcome.evaluate("interrupted",false,false,false,false,100).contains("retained"));
  ok(FinishUiOutcome.evaluate("finishing",true,true,false,false,300000).equals(FinishUiOutcome.SAVING));
  ok(FinishUiOutcome.evaluate("pausing",true,true,false,false,330000).equals(FinishUiOutcome.SAVING));
  ok(FinishUiOutcome.evaluate("finishing",true,true,true,false,300000).isEmpty());
  ok(FinishUiOutcome.evaluate("finishing",true,true,false,true,300000).isEmpty());
  ok(!FinishUiOutcome.terminal("finishing",true,true,false,false));
  ok(FinishUiOutcome.evaluate("recording",true,false,false,true,2999).isEmpty());
  ok(FinishUiOutcome.evaluate("recording",true,false,false,true,3000).contains("not confirmed"));
  ok(FinishUiOutcome.evaluate("unavailable",false,false,false,false,2999).isEmpty());
  ok(FinishUiOutcome.evaluate("unavailable",false,false,false,false,3000).contains("could not be confirmed"));
  String when=FinishUiOutcome.localTiming("2026-12-29T19:29:57Z","2026-12-29T19:30:46Z",ZoneId.of("Asia/Jerusalem"),Locale.US);
  ok(when.contains("49s (includes breaks)")&&!when.contains("19:29:57Z")&&when.contains("9:29")&&when.contains("PM"));
  ok(!FinishUiOutcome.localTiming("2026-12-29T19:30:46Z","2026-12-29T19:29:57Z",ZoneId.of("Asia/Jerusalem"),Locale.US).contains("Elapsed"));
  ok(FinishUiOutcome.localWhen("bad",ZoneId.of("Asia/Jerusalem"),Locale.US).equals("Time not verified"));
  ok(FinishUiOutcome.localWhen("2026-12-29T10:00:00Z",ZoneId.of("UTC"),Locale.US).equals("Dec 29, 2026, 10:00 AM"));
  ok(FinishUiOutcome.localWhen("2026-12-29T10:00:00Z",ZoneId.of("Asia/Jerusalem"),Locale.US).equals("Dec 29, 2026, 12:00 PM"));
  ok(FinishUiOutcome.localWhen("2026-12-29T10:00:00Z",ZoneId.of("America/Los_Angeles"),Locale.US).equals("Dec 29, 2026, 2:00 AM"));
  // A timeout or unavailable projection is never a terminal receipt. A later
  // exact finished state can still supply success, only after proven inactive.
  ok(!FinishUiOutcome.terminal("unavailable",false,false,false,false));
  ok(!FinishUiOutcome.terminal("recording",true,false,false,true));
  ok(!FinishUiOutcome.terminal("paused",true,false,false,false));
  ok(FinishUiOutcome.terminal("finished",false,false,false,false));
  ok(FinishUiOutcome.terminal("interrupted",false,false,false,false));
  ok(!FinishUiOutcome.terminal("finished",true,false,false,false));
  ok(!FinishUiOutcome.terminal("finished",false,false,false,true));
  System.out.println("FinishUiOutcome: "+checks+" checks passed");
 }
}
