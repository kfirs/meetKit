package com.inpersonmeetkit.app;

/** Ordinary lifecycle state checks; no Android instance, disk or real meeting. */
public final class QuickNoteDraftTest {
    private static final QuickNoteDraft.Scope A=QuickNoteDraft.Scope.of("11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222");
    private static final QuickNoteDraft.Scope B=QuickNoteDraft.Scope.of("33333333-3333-4333-8333-333333333333","44444444-4444-4444-8444-444444444444");
    private static final QuickNoteDraft.Scope NEW_SEGMENT=QuickNoteDraft.Scope.of(A.meeting,B.generation);
    private static int checks;
    private static void yes(boolean x){if(!x)throw new AssertionError("check "+checks);checks++;}
    private static QuickNoteDraft draft(QuickNoteDraft.Scope scope,String text){
        QuickNoteDraft d=new QuickNoteDraft();yes(d.open(scope));yes(d.edit(scope,text));return d;
    }
    public static void main(String[] args){
        yes(QuickNoteDraft.Scope.of(null,A.generation)==null);yes(QuickNoteDraft.Scope.of(A.meeting,"invalid")==null);
        QuickNoteDraft first=draft(A,"  local draft  ");
        first.suspend();yes(!first.shown(A));yes(first.text(A).isEmpty());
        QuickNoteDraft.Retained retained=first.retain(A);
        yes(retained!=null);yes(first.scope()==null&&first.text(A).isEmpty());
        QuickNoteDraft restored=QuickNoteDraft.restore(retained);
        yes(!restored.shown(A));yes(restored.text(A).isEmpty());yes(!restored.takeRestoredReveal(A));yes(restored.beginSave(A,"  local draft  ")==null);
        restored.observe(A,false);yes(!restored.shown(A));
        restored.observe(A,true);yes(restored.shown(A)&&restored.text(A).equals("  local draft  "));yes(restored.takeRestoredReveal(A)&&!restored.takeRestoredReveal(A));
        yes(QuickNoteDraft.restore(retained).scope()==null); // one-shot only
        QuickNoteDraft second=QuickNoteDraft.restore(restored.retain(A));
        // Two rapid configuration recreations before any fresh observation.
        QuickNoteDraft third=QuickNoteDraft.restore(second.retain(A));yes(!third.shown(A));
        third.observe(A,true);yes(third.shown(A)&&third.text(A).equals("  local draft  "));
        second=QuickNoteDraft.restore(third.retain(A));
        second.observe(B,true);yes(second.scope()==null&&!second.shown(B));
        QuickNoteDraft wrongGen=QuickNoteDraft.restore(draft(A,"old generation").retain(A));
        wrongGen.observe(NEW_SEGMENT,true);yes(wrongGen.scope()==null&&!wrongGen.shown(NEW_SEGMENT));
        yes(draft(A,"other owner").retain(B)==null);yes(draft(A,"finished").retain(null)==null);
        QuickNoteDraft processDeath=QuickNoteDraft.restore(null);processDeath.observe(A,true);yes(!processDeath.shown(A)&&processDeath.scope()==null);
        QuickNoteDraft ignoredObject=QuickNoteDraft.restore("not nonconfiguration");yes(ignoredObject.scope()==null);
        QuickNoteDraft bounded=draft(A,"x");String huge=new String(new char[4001]).replace('\0','x');
        yes(!bounded.edit(A,huge)&&bounded.text(A).equals("x"));yes(!bounded.edit(B,"other"));yes(!bounded.canSubmit(A,"changed"));
        yes(bounded.edit(A,"   ")&&!bounded.canSubmit(A,"   "));
        QuickNoteDraft pending=draft(A,"submitted only once");
        QuickNoteDraft.SaveTicket ticket=pending.beginSave(A,"submitted only once");
        yes(ticket!=null&&ticket.outcome()==QuickNoteDraft.Outcome.PENDING);
        yes(!pending.shown(A)&&pending.text(A).isEmpty()&&pending.beginSave(A,"submitted only once")==null&&!pending.open(A));
        QuickNoteDraft afterRotation=QuickNoteDraft.restore(pending.retain(A));
        yes(afterRotation.text(A).isEmpty()&&!afterRotation.shown(A));
        afterRotation.observe(A,true);yes(!afterRotation.open(A)&&!afterRotation.unknown(A));
        ticket.settle(false);yes(ticket.outcome()==QuickNoteDraft.Outcome.UNKNOWN);
        ticket.settle(true);yes(ticket.outcome()==QuickNoteDraft.Outcome.UNKNOWN); // no outcome rewrite
        yes(afterRotation.unknown(A)&&afterRotation.takeUnknownNotice(A)&&!afterRotation.takeUnknownNotice(A));
        yes(!afterRotation.open(A)&&!afterRotation.acknowledgeUnknownAndOpenBlank(B));
        QuickNoteDraft unknownAgain=QuickNoteDraft.restore(afterRotation.retain(A));
        yes(!unknownAgain.unknown(A));unknownAgain.observe(A,true);yes(unknownAgain.unknown(A)&&unknownAgain.text(A).isEmpty());
        yes(unknownAgain.acknowledgeUnknownAndOpenBlank(A)&&unknownAgain.shown(A)&&unknownAgain.text(A).isEmpty());
        yes(unknownAgain.beginSave(A,"submitted only once")==null);
        yes(unknownAgain.edit(A,"deliberately new")&&unknownAgain.canSubmit(A,"deliberately new"));
        unknownAgain.clear();yes(unknownAgain.scope()==null&&unknownAgain.retain(A)==null);
        QuickNoteDraft sameActivity=draft(A,"save in place");QuickNoteDraft.SaveTicket sameTicket=sameActivity.beginSave(A,"save in place");
        yes(!sameActivity.completeSaved(A,sameTicket));sameTicket.settle(true);
        yes(!sameActivity.completeSaved(B,sameTicket)&&sameActivity.completeSaved(A,sameTicket)&&sameActivity.scope()==null);
        yes(sameActivity.open(A)&&sameActivity.edit(A,"later draft")&&!sameActivity.completeSaved(A,sameTicket));
        QuickNoteDraft saved=draft(A,"one actual save");QuickNoteDraft.SaveTicket savedTicket=saved.beginSave(A,"one actual save");
        QuickNoteDraft rotatedSaved=QuickNoteDraft.restore(saved.retain(A));savedTicket.settle(true);rotatedSaved.observe(A,true);
        yes(rotatedSaved.scope()==null&&!rotatedSaved.shown(A)&&rotatedSaved.text(A).isEmpty());
        QuickNoteDraft old=draft(A,"pending old meeting");QuickNoteDraft.SaveTicket oldTicket=old.beginSave(A,"pending old meeting");
        QuickNoteDraft changed=QuickNoteDraft.restore(old.retain(A));changed.observe(B,true);yes(changed.scope()==null);
        yes(changed.open(B)&&changed.edit(B,"new meeting text"));oldTicket.settle(false);
        yes(changed.shown(B)&&changed.text(B).equals("new meeting text")&&!changed.unknown(B));
        QuickNoteDraft discarded=draft(A,"discarded");discarded.clear();yes(discarded.retain(A)==null);
        QuickNoteDraft noOwner=draft(A,"session gone");noOwner.retireUnless(null);yes(noOwner.scope()==null);
        System.out.println("QUICK_NOTE_DRAFT_PASS:"+checks);
    }
}
