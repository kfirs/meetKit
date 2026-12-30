package com.inpersonmeetkit.app;

/** Per-generation hardware stop/release receipt. Never calls storage. */
final class LegacyStopFence {
    interface Native {void stop();void detach();void release();}
    private final Native port;
    private boolean started,attempted,finalized,detached,released,failed;
    LegacyStopFence(Native port){this.port=port;}
    synchronized void started(){if(attempted)throw new IllegalStateException("already stopped");started=true;}
    synchronized boolean released(){return released;}
    synchronized boolean clean(){return released&&finalized&&!failed;}
    synchronized void stop(){
        if(released)return;
        try{
            if(!attempted){attempted=true;if(started)try{port.stop();finalized=true;}catch(RuntimeException e){failed=true;}catch(Error fatal){failed=true;throw fatal;}}
        }finally{
            try{
                // Native callback must be unregistered while handle still valid.
                if(!detached){try{port.detach();detached=true;}catch(RuntimeException e){failed=true;}catch(Error fatal){failed=true;throw fatal;}}
            }finally{
                // Never skip physical release, even after stop or detach failure.
                try{port.release();released=true;}catch(RuntimeException e){failed=true;}catch(Error fatal){failed=true;throw fatal;}
            }
        }
    }
}
