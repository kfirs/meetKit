package com.inpersonmeetkit.app;
import java.io.*;
final class V7CancelBarrierProofTest{
 static int checks;static void ok(boolean val){if(!val)throw new AssertionError();checks++;}
 static V7CancelBarrierProof done(boolean explicit,boolean stopped,boolean timely,boolean engine,boolean pack){
  V7CancelBarrierProof p=new V7CancelBarrierProof();p.opened();p.entered();p.canceled(explicit,stopped,timely);p.engineClosed(engine);p.packClosed(pack);return p;
 }
 static final InterruptedIOException EXACT=new InterruptedIOException("processing_canceled_or_stale");
 static boolean result(V7CancelBarrierProof p){return p.report(EXACT,true,true,true,true);}
 public static void main(String[]args){
  V7CancelBarrierProof p=done(true,true,true,true,true);ok(result(p));
  ok(!p.report(new IOException("processing_canceled_or_stale"),true,true,true,true));ok(!p.report(new InterruptedIOException("cancel_barrier_timeout"),true,true,true,true));ok(!p.report(new IOException("decoder_error"),true,true,true,true));
  ok(!p.report(EXACT,false,true,true,true));ok(!p.report(EXACT,true,false,true,true));ok(!p.report(EXACT,true,true,false,true));ok(!p.report(EXACT,true,true,true,false));
  ok(!result(done(false,true,true,true,true)));ok(!result(done(true,false,true,true,true)));ok(!result(done(true,true,false,true,true)));ok(!result(done(true,true,true,false,true)));ok(!result(done(true,true,true,true,false)));
  for(int omit=0;omit<5;omit++){p=new V7CancelBarrierProof();if(omit!=0)p.opened();if(omit!=1)p.entered();if(omit!=2)p.canceled(true,true,true);if(omit!=3)p.engineClosed(true);if(omit!=4)p.packClosed(true);ok(!result(p));}
  System.out.println("V7_CANCEL_BARRIER_ORACLE checks="+checks);
 }
}
