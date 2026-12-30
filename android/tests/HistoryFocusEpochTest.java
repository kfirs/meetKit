package com.inpersonmeetkit.app;

final class HistoryFocusEpochTest {
    private static int checks;
    private static void require(boolean value){checks++;if(!value)throw new AssertionError("focus epoch");}
    public static void main(String[] args){
        HistoryFocusEpoch focus=new HistoryFocusEpoch();
        focus.advance(); // open selected meeting -> queued heading
        long heading=focus.snapshot();require(focus.current(heading));
        focus.advance(); // selected evidence page change
        long page=focus.snapshot();require(!focus.current(heading));require(focus.current(page));
        focus.advance(); // Back -> queued list focus
        long back=focus.snapshot();require(!focus.current(page));require(focus.current(back));
        focus.advance(); // leave history
        focus.advance(); // reenter same empty-selection history list
        require(!focus.current(back));require(focus.current(focus.snapshot()));
        long old=focus.snapshot();focus.advance(); // refresh/reopen same identity
        require(!focus.current(old));
        long pending=focus.snapshot();focus.advance(); // onStop
        require(!focus.current(pending));
        System.out.println("History focus epoch checks: "+checks);
    }
}
