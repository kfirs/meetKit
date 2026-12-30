package com.inpersonmeetkit.app;

/** Synthetic lab main-thread lease. Only exact completion releases the busy slot. */
final class LabUiOperationFence {
    static final class Lease {
        final Object owner,epoch,selection;
        private Lease(Object o,Object e,Object s){owner=o;epoch=e;selection=s;}
        boolean current(Object o,Object e,Object s){return owner==o&&epoch==e&&selection==s;}
    }
    private Lease active;
    boolean busy(){return active!=null;}
    Lease begin(Object owner,Object epoch,Object selection){
        if(active!=null||owner==null||epoch==null||selection==null)return null;
        return active=new Lease(owner,epoch,selection);
    }
    boolean complete(Lease expected){if(expected==null||expected!=active)return false;active=null;return true;}
    /** Current owner/epoch only: never expose text on a canceled completion. */
    static String canceledMessage(String message){
        String committed="LAB_SELECTED_COMMITTED_BEFORE_CANCEL_REOPEN_EXPLICITLY";
        if("LAB_SELECTED_RESTART_REQUIRED".equals(message))return message;
        if(committed.equals(message)||message.startsWith("LAB_SELECTED_RESULT\n")||message.startsWith("LAB_SELECTED_ALREADY_READY\n"))return committed;
        return "LAB_SELECTED_CANCELED";
    }
}
