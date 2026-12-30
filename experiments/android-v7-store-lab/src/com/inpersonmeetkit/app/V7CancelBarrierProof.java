package com.inpersonmeetkit.app;
import java.io.InterruptedIOException;

/** Lab-only evidence: actual engine open + actual PCM callback, timely
 * explicit UI cancel, exact worker gate exception and actual resource close. */
final class V7CancelBarrierProof {
 private enum Stage{NEW,ENGINE_OPEN,PCM_ENTERED,CANCEL_OBSERVED,ENGINE_CLOSED,PACK_CLOSED,FAILED}
 private Stage stage=Stage.NEW;
 void opened(){advance(Stage.NEW,Stage.ENGINE_OPEN,true);}
 void entered(){advance(Stage.ENGINE_OPEN,Stage.PCM_ENTERED,true);}
 void canceled(boolean explicit,boolean stopped,boolean timely){advance(Stage.PCM_ENTERED,Stage.CANCEL_OBSERVED,explicit&&stopped&&timely);}
 void engineClosed(boolean actual){advance(Stage.CANCEL_OBSERVED,Stage.ENGINE_CLOSED,actual);}
 void packClosed(boolean actual){advance(Stage.ENGINE_CLOSED,Stage.PACK_CLOSED,actual);}
 private void advance(Stage expected,Stage next,boolean valid){stage=stage==expected&&valid?next:Stage.FAILED;}
 boolean report(Exception failure,boolean decoderReleased,boolean runtimeHealthy,boolean empty,boolean unemployed){
  return stage==Stage.PACK_CLOSED&&failure instanceof InterruptedIOException&&"processing_canceled_or_stale".equals(failure.getMessage())&&decoderReleased&&runtimeHealthy&&empty&&unemployed;
 }
}
