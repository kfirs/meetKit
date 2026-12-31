package com.inpersonmeetkit.app;

/** Main-thread registration fence for the selected-meeting window only.
 * A root screen keeps the system default; a stale gesture cannot close a
 * different meeting or publish after the Activity retires. */
final class DetailBackRegistration {
    interface Registrar { Runnable register(Runnable commit); }
    private static final class Token {
        final long selectionGeneration;
        Runnable unregister;
        Token(long generation){selectionGeneration=generation;}
    }
    private Token current;
    void update(boolean detailActive,long selectionGeneration,Registrar registrar,Runnable closeDetail){
        if(!detailActive){clear();return;}
        if(current!=null&&current.selectionGeneration==selectionGeneration)return;
        clear();
        Token token=new Token(selectionGeneration);current=token;
        try{
            Runnable end=registrar.register(()->{
                if(current!=token)return;
                // Invalidate and unregister before changing screens; late or
                // repeated committed callbacks cannot act on the next screen.
                clear();closeDetail.run();
            });
            if(end==null)throw new IllegalStateException("back registration unavailable");
            if(current==token)token.unregister=end;
            else remove(end);
        }catch(RuntimeException unavailable){if(current==token)clear();/* explicit Back UI remains available */}
    }
    void clear(){
        Token old=current;current=null;
        if(old!=null&&old.unregister!=null)remove(old.unregister);
    }
    private static void remove(Runnable unregister){try{unregister.run();}catch(RuntimeException detached){/* token retired first */}}
}
