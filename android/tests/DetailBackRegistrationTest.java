package com.inpersonmeetkit.app;
import java.util.*;
public final class DetailBackRegistrationTest {
    static int checks;static void yes(boolean ok){checks++;if(!ok)throw new AssertionError("case "+checks);}
    public static void main(String[] args){
        DetailBackRegistration fence=new DetailBackRegistration();List<Runnable> callbacks=new ArrayList<>();int[] removed={0},closed={0};
        DetailBackRegistration.Registrar register=commit->{callbacks.add(commit);return ()->removed[0]++;};
        Runnable close=()->{yes(removed[0]>0);closed[0]++;};
        fence.update(false,0,register,close);yes(callbacks.isEmpty());
        fence.update(true,1,register,close);fence.update(true,1,register,close);yes(callbacks.size()==1&&removed[0]==0);
        // Opening a different meeting invalidates previous predictive gesture.
        fence.update(true,2,register,close);yes(callbacks.size()==2&&removed[0]==1);
        callbacks.get(0).run();yes(closed[0]==0);
        callbacks.get(1).run();yes(closed[0]==1&&removed[0]==2);
        callbacks.get(1).run();yes(closed[0]==1);
        // Pause/stop retires; resume requires a fresh registration.
        fence.update(true,3,register,close);fence.clear();callbacks.get(2).run();yes(closed[0]==1&&removed[0]==3);
        fence.update(true,3,register,close);yes(callbacks.size()==4);
        fence.update(false,3,register,close);callbacks.get(3).run();yes(closed[0]==1&&removed[0]==4);
        // A detached platform unregister failure must still retire the token.
        List<Runnable> late=new ArrayList<>();fence.update(true,4,cb->{late.add(cb);return ()->{throw new IllegalStateException();};},close);
        fence.clear();late.get(0).run();yes(closed[0]==1);
        // Unavailable registration leaves default/manual navigation, no stale action.
        fence.update(true,5,cb->{late.add(cb);throw new IllegalStateException();},close);late.get(1).run();yes(closed[0]==1);
        fence.update(true,5,register,close);yes(callbacks.size()==5);
        fence.clear();yes(removed[0]==5);
        System.out.println("DETAIL_BACK_REGISTRATION checks="+checks);
    }
}
