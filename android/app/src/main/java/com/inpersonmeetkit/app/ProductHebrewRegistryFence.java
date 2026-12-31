package com.inpersonmeetkit.app;

/** Process-only pointer fence; no Android callbacks, disk or authority work
 * under this monitor. A token is valid in exactly one registry revision. */
final class ProductHebrewRegistryFence<T> {
    static final class View<T> {
        final T active;final boolean retiring;
        private View(T active,boolean retiring){this.active=active;this.retiring=retiring;}
    }
    private View<T> state=new View<>(null,false);
    synchronized View<T> available(){return state.retiring?null:state;}
    synchronized boolean current(View<T> exact){return exact!=null&&state==exact&&!state.retiring;}
    synchronized View<T> publish(View<T> exact,T next){
        if(!current(exact)||exact.active!=null||next==null)return null;
        state=new View<>(next,false);return state;
    }
    synchronized View<T> beginRetirement(T exact){
        if(state.retiring||exact==null||state.active!=exact)return null;
        state=new View<>(exact,true);return state;
    }
    synchronized boolean completeRetirement(View<T> exact,boolean known){
        if(exact==null||state!=exact||!state.retiring||!known)return false;
        state=new View<>(null,false);return true;
    }
}
