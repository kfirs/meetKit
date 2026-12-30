package com.inpersonmeetkit.app;
final class LivingProductStateTest{
 static int checks;
 static void eq(String actual,String expected){checks++;if(!actual.equals(expected))throw new AssertionError(actual);}
 public static void main(String[] args){
    eq(Boolean.toString(LivingProductState.mustShowCapture(false,false,false)),"false");
    eq(Boolean.toString(LivingProductState.mustShowCapture(true,false,false)),"true");
    eq(Boolean.toString(LivingProductState.mustShowCapture(false,true,false)),"true");
    eq(Boolean.toString(LivingProductState.mustShowCapture(false,false,true)),"true");
    eq(LivingProductState.captureStatus("paused",true,false),"Microphone recording");
    eq(LivingProductState.captureStatus("recording",false,true),"Capture not confirmed · microphone not observed");
    eq(LivingProductState.captureStatus("paused",false,true),"Paused · microphone off");
    eq(LivingProductState.captureStatus("pausing",false,true),"Microphone stopped · saving segment");
    eq(LivingProductState.captureStatus("finishing",false,true),"Microphone stopped · saving meeting");
    eq(LivingProductState.captureStatus("paused",false,false),"Capture status unavailable");
    eq(LivingProductState.captureStatus("interrupted",false,true),"Interrupted · review local evidence");
    eq(LivingProductState.delivery("local"),"Stored locally");
    eq(LivingProductState.delivery("local (interrupted)"),"Local only · recovery required");
    eq(LivingProductState.delivery("pending"),"Upload pending");
    eq(LivingProductState.delivery("blocked (failed)"),"Upload blocked · review or retry");
    eq(LivingProductState.delivery("uploaded (server accepted: synthetic)"),"Server upload reported · agent insights unverified");
    eq(LivingProductState.delivery("fake uploaded"),"Delivery status unverified");
    eq(LivingProductState.delivery("processing"),"Server processing reported · agent insights unverified");
    eq(LivingProductState.delivery("ready"),"Delivery status unverified");
    String a="https://private.example",b="https://other.example";
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-a",a+"/",false)),"true");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",b,"key-a",b,false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-b",a,false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-a",b,false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-a",a,true)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"",a,false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-a",a+"/private",false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-a",a+"?token=x",false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches("","",a,"key-a",a,false)),"false");
    eq(Boolean.toString(LivingProductState.uploadMatches(a,"key-a",a,"key-a","http://private.example",false)),"false");
    for(int n:new int[]{0,1,19,20,21,999,1000})for(int requested:new int[]{-1,0,1,49,50,1000}){
       int page=LivingProductState.pageIndex(requested,n),from=page*LivingProductState.PAGE_SIZE,to=Math.min(n,from+LivingProductState.PAGE_SIZE);
       checks++;if(from<0||to<from||to-from>20||to>n||page!=Math.max(0,Math.min(requested,Math.max(0,n-1)/20)))throw new AssertionError("page boundary");
    }
    System.out.println("LivingProductState: "+checks+" label checks passed");
 }
}
