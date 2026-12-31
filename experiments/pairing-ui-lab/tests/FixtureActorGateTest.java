package com.inpersonmeetkit.app;
public final class FixtureActorGateTest {
    private static int checks;
    private static void check(boolean b){checks++;if(!b)throw new AssertionError("actor_gate_"+checks);}
    public static void main(String[] args){
        FixtureActorGate gate=new FixtureActorGate();
        check(!gate.ready()&&gate.begin()==null);gate.resume();check(gate.ready());
        FixtureActorGate.Ticket old=gate.begin();check(old!=null&&!gate.ready()&&gate.current(old)&&gate.begin()==null);
        gate.pause();check(!gate.current(old)&&!gate.ready());gate.resume();
        check(!gate.ready()&&!gate.current(old)&&gate.begin()==null); // old operation still drains
        check(gate.complete(old)==FixtureActorGate.Completion.RETIRED&&gate.ready());
        FixtureActorGate.Ticket next=gate.begin();check(next!=null&&gate.current(next));
        check(gate.complete(old)==FixtureActorGate.Completion.UNKNOWN&&!gate.ready()&&gate.current(next));
        check(gate.complete(next)==FixtureActorGate.Completion.CURRENT&&gate.ready());
        FixtureActorGate.Ticket p=gate.begin();gate.pause();
        check(gate.complete(p)==FixtureActorGate.Completion.RETIRED&&!gate.ready());gate.resume();check(gate.ready());
        FixtureActorGate.Ticket dying=gate.begin();gate.destroy();gate.resume();
        check(!gate.current(dying)&&!gate.ready()&&gate.begin()==null);
        check(gate.complete(dying)==FixtureActorGate.Completion.RETIRED&&!gate.ready());
        System.out.println("FIXTURE_ACTOR_GATE checks="+checks);
    }
}
