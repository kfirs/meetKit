package com.inpersonmeetkit.app;
import java.io.IOException;
final class V7UnknownCleanupProofTest {
 static int checks;static void ok(boolean b){if(!b)throw new AssertionError();checks++;}
 static final IOException EXACT=new IOException("processing_restart_required",new IOException("processing_restart_required"));
 static final LegacyTranscriptWorkerSpike.Decoded PROPER=new LegacyTranscriptWorkerSpike.Decoded(254976,16000,1,254976);
 static V7UnknownCleanupProof success(){V7UnknownCleanupProof p=new V7UnknownCleanupProof();p.opened();p.decoded(PROPER,254976,true);p.finished("synthetic");p.engineClosed(true);p.packClosed(true);return p;}
 static boolean report(V7UnknownCleanupProof p){return p.report(EXACT,true,true,true,true);}
 public static void main(String[]args){
  V7UnknownCleanupProof p=success();ok(p.withhold()&&report(p));
  ok(!p.report(new IOException("decoder_error"),true,true,true,true));ok(!p.report(new IOException("processing_restart_required"),true,true,true,true));
  ok(!p.report(EXACT,false,true,true,true));ok(!p.report(EXACT,true,false,true,true));ok(!p.report(EXACT,true,true,false,true));ok(!p.report(EXACT,true,true,true,false));
  for(int omit=0;omit<5;omit++){p=new V7UnknownCleanupProof();if(omit!=0)p.opened();if(omit!=1)p.decoded(PROPER,254976,true);if(omit!=2)p.finished("synthetic");if(omit!=3)p.engineClosed(true);if(omit!=4)p.packClosed(true);ok(!p.withhold()&&!report(p));}
  for(int bad=0;bad<6;bad++){p=new V7UnknownCleanupProof();p.opened();p.decoded(bad==0?null:bad==1?new LegacyTranscriptWorkerSpike.Decoded(254975,16000,1,254976):bad==2?new LegacyTranscriptWorkerSpike.Decoded(254976,44100,1,254976):PROPER,254976,bad!=3);p.finished(bad==4?"":"synthetic");p.engineClosed(bad!=5);p.packClosed(true);ok(!p.withhold()&&!report(p));}
  p=new V7UnknownCleanupProof();p.opened();p.decoded(PROPER,254976,true);p.finished("synthetic");p.engineClosed(true);p.packClosed(false);ok(!report(p)&&!p.withhold());
  p=new V7UnknownCleanupProof();p.opened();p.engineClosed(true);p.packClosed(true);ok(!report(p)&&!p.withhold());
  System.out.println("V7_UNKNOWN_CLEANUP_ORACLE checks="+checks);
 }
}
