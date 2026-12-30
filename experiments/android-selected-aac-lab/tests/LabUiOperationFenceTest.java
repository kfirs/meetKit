package com.inpersonmeetkit.app;
/** Host-only exact operation and UI scope, no Android Activity invocation. */
public final class LabUiOperationFenceTest {
 public static void main(String[] args){
  LabUiOperationFence f=new LabUiOperationFence();Object a=new Object(),b=new Object(),epoch=new Object(),newEpoch=new Object(),shortMeeting=new Object(),longMeeting=new Object();int n=0;
  LabUiOperationFence.Lease first=f.begin(a,epoch,shortMeeting);if(first==null||!f.busy())throw new AssertionError();n++;
  if(f.begin(a,epoch,longMeeting)!=null||f.begin(b,newEpoch,shortMeeting)!=null)throw new AssertionError();n++;
  if(!first.current(a,epoch,shortMeeting)||first.current(a,newEpoch,shortMeeting)||first.current(a,epoch,longMeeting)||first.current(b,epoch,shortMeeting))throw new AssertionError();n++;
  if(!f.complete(first)||f.busy())throw new AssertionError();n++;
  LabUiOperationFence.Lease second=f.begin(b,newEpoch,longMeeting);if(second==null||!f.busy()||f.complete(first)||!f.busy())throw new AssertionError();n++;
  if(f.complete(null)||!f.complete(second)||f.busy()||f.complete(second))throw new AssertionError();n++;
  String committed="LAB_SELECTED_COMMITTED_BEFORE_CANCEL_REOPEN_EXPLICITLY";
  for(String message:new String[]{committed,"LAB_SELECTED_RESULT\nSynthetic receipt text","LAB_SELECTED_ALREADY_READY\nSynthetic receipt text"}){if(!committed.equals(LabUiOperationFence.canceledMessage(message)))throw new AssertionError();n++;}
  for(String message:new String[]{"LAB_SELECTED_CANCELED","LAB_SELECTED_HELD","LAB_SELECTED_REOPEN\nSynthetic receipt text","LAB_SELECTED_NO_READY_VERSION","LAB_SELECTED_PACK_VERIFIED"}){if(!"LAB_SELECTED_CANCELED".equals(LabUiOperationFence.canceledMessage(message)))throw new AssertionError();n++;}
  if(!"LAB_SELECTED_RESTART_REQUIRED".equals(LabUiOperationFence.canceledMessage("LAB_SELECTED_RESTART_REQUIRED")))throw new AssertionError();n++;
  System.out.println("LAB_UI_MAIN_THREAD_FENCE checks="+n);
 }
}
