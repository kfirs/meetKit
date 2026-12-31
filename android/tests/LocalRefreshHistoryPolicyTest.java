package com.inpersonmeetkit.app;
import java.util.*;
import java.time.*;
public final class LocalRefreshHistoryPolicyTest {
    static int checks;
    static void check(boolean p){checks++;if(!p)throw new AssertionError("check "+checks);}
    static String id(int n){return String.format(Locale.ROOT,"00000000-0000-0000-0000-%012x",n);}
    public static void main(String[] args){
        LocalRefreshGate g=new LocalRefreshGate();
        check(g.begin(false)==null);g.start();check(g.pending());check(g.begin(true)==null);
        LocalRefreshGate.Ticket a=g.begin(false);check(a!=null);check(g.begin(false)==null);
        for(int i=0;i<100;i++)g.invalidate();check(g.pending());check(!g.complete(a,true));
        LocalRefreshGate.Ticket b=g.begin(false);check(b!=null);check(g.complete(b,true));check(!g.pending());
        for(int i=0;i<2250;i++)check(g.begin(false)==null);
        g.invalidate();a=g.begin(false);g.stop();g.start();check(g.begin(false)==null);check(!g.complete(a,true));b=g.begin(false);check(g.complete(b,true));
        check(!g.complete(b,true));g.invalidate();a=g.begin(false);check(!g.complete(a,false));check(!g.pending()); // no error spin; next explicit event retries
        System.out.println("Local policy checks: "+checks);
    }
}
