package com.inpersonmeetkit.app;

/** Lab-only fault injection oracle. Never simulate missing receipt until
 * actual native decode, recognizer finish/close and pack close all succeeded. */
final class V7UnknownCleanupProof {
 private enum Stage{NEW,ENGINE_OPEN,DECODED,ENGINE_FINISHED,ENGINE_CLOSED,WITHHELD,FAILED}
 private Stage stage=Stage.NEW;
 void opened(){advance(Stage.NEW,Stage.ENGINE_OPEN,true);}
 void decoded(LegacyTranscriptWorkerSpike.Decoded actual,long expected,boolean released){
  advance(Stage.ENGINE_OPEN,Stage.DECODED,actual!=null&&actual.sourceFrames==expected&&actual.resampledFrames==expected&&actual.sourceRate==16000&&actual.sourceChannels==1&&released);
 }
 void finished(String actual){advance(Stage.DECODED,Stage.ENGINE_FINISHED,actual!=null&&!actual.trim().isEmpty());}
 void engineClosed(boolean actual){advance(Stage.ENGINE_FINISHED,Stage.ENGINE_CLOSED,actual);}
 void packClosed(boolean actual){advance(Stage.ENGINE_CLOSED,Stage.WITHHELD,actual);}
 private void advance(Stage expected,Stage next,boolean valid){stage=stage==expected&&valid?next:Stage.FAILED;}
 boolean withhold(){return stage==Stage.WITHHELD;}
 boolean report(Exception failure,boolean actualDecoderReleased,boolean actualRuntimeHealthy,boolean empty,boolean restartRequired){
  return withhold()&&actualDecoderReleased&&actualRuntimeHealthy&&empty&&restartRequired&&failure!=null&&"processing_restart_required".equals(failure.getMessage())&&failure.getCause()!=null&&"processing_restart_required".equals(failure.getCause().getMessage());
 }
}
