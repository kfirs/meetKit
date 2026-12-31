package com.inpersonmeetkit.app;

import java.util.Objects;
import java.util.concurrent.atomic.AtomicReference;

/** Process-scoped, value-free change notifications. No Activity references. */
final class LocalChanges {
    private static final AtomicReference<LocalChangeBus.Dispatcher> dispatcher=new AtomicReference<>();
    static final LocalChangeBus BUS=new LocalChangeBus(task->{
        LocalChangeBus.Dispatcher current=dispatcher.get();
        return current!=null&&current.post(task);
    });
    private LocalChanges(){}
    static void install(LocalChangeBus.Dispatcher mainDispatcher){
        dispatcher.compareAndSet(null,Objects.requireNonNull(mainDispatcher));
        BUS.retryPending();
    }
    static void capture(){BUS.signal(LocalChangeBus.CAPTURE);}
    static void journal(){BUS.signal(LocalChangeBus.CAPTURE|LocalChangeBus.JOURNAL);}
    static void config(){BUS.signal(LocalChangeBus.CONFIG);}
    static void processing(){BUS.signal(LocalChangeBus.CAPTURE|LocalChangeBus.PROCESSING);}
}
