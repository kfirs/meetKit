package com.inpersonmeetkit.app;

import android.content.Context;
import java.util.Objects;

/**
 * Unregistered composition entry. The host must supply a current trusted atomic
 * authority spanning canonical headers, owner/device/room and derived/return
 * sources. No such authority is implemented by the existing whole-file store.
 */
final class NativeOwnerHistoryBinding {
    private final NativeOwnerHistoryRepository repository;
    private final OwnerMeetingHistory model;
    NativeOwnerHistoryBinding(Context privateAppContext,NativeOwnerHistoryRepository.Identity owner,
                              NativeOwnerHistoryRepository.Authority trustedAuthority){
        Context app=Objects.requireNonNull(Objects.requireNonNull(privateAppContext).getApplicationContext());
        Objects.requireNonNull(owner);Objects.requireNonNull(trustedAuthority);
        // Clock is intentionally null: selecting persisted journal state cannot emit events.
        CanonicalMeetingStore canonical=new CanonicalMeetingStore(app,null,owner.scope.owner(),owner.device);
        repository=new NativeOwnerHistoryRepository(owner,trustedAuthority,
                new NativeOwnerHistoryIndex(new AndroidOwnerHistoryIndex(app)),
                new NativeOwnerHistoryRepository.FileSelected(canonical));
        model=new OwnerMeetingHistory(owner.scope,repository);
    }
    // Explicit owner-triggered background operation only, never startup or UI thread.
    void provision(boolean explicitlyConfirmed)throws Exception{repository.provision(explicitlyConfirmed);}
    // Explicit selected canonical history indexing; no directory scan.
    void indexSelected(String meeting,boolean explicitlyConfirmed)throws Exception{repository.indexSelected(meeting,explicitlyConfirmed);}
    // The host owns lifecycle, authentication invalidation and navigation. No route is registered here.
    OwnerMeetingHistoryView newView(Context activityContext){return new OwnerMeetingHistoryView(activityContext,model);}
}
