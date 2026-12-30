package com.inpersonmeetkit.app;

import android.content.Context;
import java.util.Objects;

/** Unregistered local-only composition. No current Activity / recorder uses these APIs. */
final class TransactionalLocalHistoryBinding {
    private final TransactionalLocalHistory storage;
    private final OwnerMeetingHistory history;
    TransactionalLocalHistoryBinding(Context context,NativeOwnerHistoryRepository.Identity identity,
                                     TransactionalLocalHistory.OwnerLease authorizedOwner,NativeTimeline.Clock clock){
        Context app=Objects.requireNonNull(context.getApplicationContext());
        storage=new TransactionalLocalHistory(identity,authorizedOwner,new AndroidTransactionalLocalHistory(app),clock);
        history=new OwnerMeetingHistory(identity.scope,storage);
    }
    void provision(boolean explicitlyConfirmed)throws Exception{storage.provision(explicitlyConfirmed);}
    // Recorder integration remains deliberately unregistered pending capture owner/hardware/lifecycle qualification.
    TransactionalLocalHistory storage(){return storage;}
    OwnerMeetingHistoryView newView(Context activity){return new OwnerMeetingHistoryView(activity,history);}
}
