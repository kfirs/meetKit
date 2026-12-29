package com.meetmekit.syntheticobserver;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Base64;
import android.util.Xml;
import android.view.accessibility.AccessibilityNodeInfo;
import org.xmlpull.v1.XmlSerializer;
import java.io.ByteArrayOutputStream;
import java.util.HashSet;
import java.util.Set;

/** One read-only active-root snapshot on the disposable emulator. No idle wait or UI actions.
 * Does not target/instrument the product process, inspect other windows, request permissions,
 * persist content, or transmit anything. Output is restricted to synthetic playback controls.
 */
public final class PlaybackSnapshot extends Instrumentation {
    private static final String PRODUCT="com.inpersonmeetkit.app";
    private static final String PREFIX=PRODUCT+":id/";
    private static final int MAX_NODES=160,MAX_DEPTH=32;
    private static final Set<String> IDS=new HashSet<>();
    static {
        for (String x:new String[]{"playback_play","playback_pause","playback_status","playback_time"}) IDS.add(PREFIX+x);
    }
    private int nodes;
    private final Set<String> seen=new HashSet<>();
    @Override public void onCreate(Bundle args){super.onCreate(args);start();}
    @Override public void onStart(){
        Bundle result=new Bundle();
        String failureCode="CONNECT";
        try {
            UiAutomation automation=getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES);
            AccessibilityServiceInfo info=automation.getServiceInfo();
            if(info==null)throw new IllegalStateException();
            info.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
            info.flags&=~AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
            automation.setServiceInfo(info);
            // Deliberately no waitForIdle(): a playing timeline changes every 500ms.
            failureCode="HELPER_FAILURE";
            AccessibilityNodeInfo root=null;
            // The accessibility connection is new on each instrumentation call.
            // A null active root may be transient even with the verified product
            // window foreground. Poll only null in this same connection; any
            // non-null foreign root immediately fails, never retry across it.
            for(int attempt=0;attempt<5;attempt++){
                root=automation.getRootInActiveWindow();
                if(root!=null)break;
                if(attempt<4)SystemClock.sleep(150);
            }
            if(root==null){failureCode="ROOT_NOT_READY";throw new IllegalStateException();}
            failureCode="ROOT_SCOPE";
            if(!PRODUCT.contentEquals(root.getPackageName())) { root.recycle();throw new IllegalStateException(); }
            failureCode="TRAVERSAL";
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();
            XmlSerializer xml=Xml.newSerializer();xml.setOutput(bytes,"UTF-8");
            xml.startDocument("UTF-8",true);xml.startTag(null,"hierarchy");
            try { walk(root,xml,0); } finally { root.recycle(); }
            xml.endTag(null,"hierarchy");xml.endDocument();xml.flush();
            if(bytes.size()>16384)throw new IllegalStateException();
            failureCode="NODES_MISSING";
            if(!seen.contains(PREFIX+"playback_status")||!seen.contains(PREFIX+"playback_time"))throw new IllegalStateException();
            failureCode="HELPER_FAILURE";
            result.putString("snapshot",Base64.encodeToString(bytes.toByteArray(),Base64.NO_WRAP));
            finish(Activity.RESULT_OK,result);
        }catch(Exception failure){
            // Never return arbitrary framework exception text, windows, or raw hierarchy.
            result.clear();result.putString("status",failureCode);finish(Activity.RESULT_CANCELED,result);
        }
    }
    private void walk(AccessibilityNodeInfo node,XmlSerializer xml,int depth)throws Exception {
        if(++nodes>MAX_NODES||depth>MAX_DEPTH||!PRODUCT.contentEquals(node.getPackageName()))throw new IllegalStateException();
        String id=node.getViewIdResourceName();
        if(id!=null&&IDS.contains(id)&&node.isVisibleToUser()){
            if(!seen.add(id))throw new IllegalStateException();
            String key=id.substring(PREFIX.length());
            String text=node.getText()==null?"":node.getText().toString();
            String desc=node.getContentDescription()==null?"":node.getContentDescription().toString();
            String klass=node.getClassName()==null?"":node.getClassName().toString();
            if(!validValue(key,text,desc,klass))throw new IllegalStateException();
            Rect r=new Rect();node.getBoundsInScreen(r);
            if(r.left<0||r.top<0||r.right>10000||r.bottom>10000||r.left>=r.right||r.top>=r.bottom)throw new IllegalStateException();
            xml.startTag(null,"node");
            attr(xml,"package",PRODUCT);attr(xml,"resource-id",id);attr(xml,"class",klass);attr(xml,"text",text);attr(xml,"content-desc",desc);
            attr(xml,"visible-to-user","true");attr(xml,"clickable",Boolean.toString(node.isClickable()));attr(xml,"enabled",Boolean.toString(node.isEnabled()));
            attr(xml,"bounds","["+r.left+","+r.top+"]["+r.right+","+r.bottom+"]");xml.endTag(null,"node");
        }
        for(int i=0;i<node.getChildCount();i++){
            AccessibilityNodeInfo child=node.getChild(i);
            if(child==null)continue;
            try {walk(child,xml,depth+1);} finally {child.recycle();}
        }
    }
    private static void attr(XmlSerializer xml,String key,String value)throws Exception {xml.attribute(null,key,value);}
    private static boolean validValue(String key,String text,String desc,String klass){
        switch(key){
            case "playback_status":
                return "android.widget.TextView".equals(klass)&&desc.isEmpty()&&("Playing".equals(text)||"Ready or paused".equals(text)||"Preparing audio…".equals(text)||"Unable to play this local audio. Original file retained.".equals(text));
            case "playback_time":
                return "android.widget.TextView".equals(klass)&&desc.isEmpty()&&text.matches("Position [0-9]{1,2}:[0-5][0-9] · Duration [0-9]{1,2}:[0-5][0-9]");
            default:
                return "android.widget.Button".equals(klass)&&desc.isEmpty()&&(
                    "playback_play".equals(key)&&"Play".equals(text)||
                    "playback_pause".equals(key)&&"Pause".equals(text));
        }
    }
}
