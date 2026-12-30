package com.meetmekit.syntheticnote;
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

/** Disposable emulator only: read allowlisted note controls or seven exact active viewport nodes from one owned active root, no input. */
public final class NoteSnapshot extends Instrumentation {
    private static final String PRODUCT="com.inpersonmeetkit.app",PREFIX=PRODUCT+":id/";
    private int nodes,regions;private boolean active,adaptive,activeSettling,captionSeen;private final Set<String> badgeTypes=new HashSet<>();
    private String activeFailure;
    private void activeNeed(boolean ok,String code){if(!ok){activeFailure=code;throw new IllegalStateException();}}
    private final Set<String> selected=new HashSet<>();
    @Override public void onCreate(Bundle args){super.onCreate(args);adaptive=args!=null&&"adaptive".equals(args.getString("mode"));active=adaptive||args!=null&&"active".equals(args.getString("mode"));start();}
    @Override public void onStart(){
        Bundle result=new Bundle();String failure="CONNECT";
        try {
            UiAutomation auto=getUiAutomation(UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES);
            AccessibilityServiceInfo info=auto.getServiceInfo();
            if(info==null)throw new IllegalStateException();
            info.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;info.flags&=~AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;auto.setServiceInfo(info);
            failure="ROOT_QUERY";
            AccessibilityNodeInfo root=null;
            // One newly connected read-only automation session. Only null
            // may settle; never retry a non-null foreign active root.
            for(int attempt=0;attempt<5;attempt++){
                root=auto.getRootInActiveWindow();
                if(root!=null)break;
                if(attempt<4)SystemClock.sleep(150);
            }
            if(root==null){failure="ROOT_NOT_READY";throw new IllegalStateException();}
            failure="ROOT_SCOPE";
            if(!PRODUCT.contentEquals(root.getPackageName())){root.recycle();throw new IllegalStateException();}
            failure="TRAVERSAL";
            ByteArrayOutputStream bytes=new ByteArrayOutputStream();XmlSerializer xml=Xml.newSerializer();xml.setOutput(bytes,"UTF-8");
            xml.startDocument("UTF-8",true);xml.startTag(null,"hierarchy");
            try {if(active)walkActive(root,xml,0);else walk(root,xml,false,0);} finally {root.recycle();}
            xml.endTag(null,"hierarchy");xml.endDocument();xml.flush();
            if(active){activeNeed(selected.size()==7&&(!adaptive||captionSeen),"ACTIVE_MISSING");activeNeed(!activeSettling,"ACTIVE_SETTLING");}
            if((!active&&regions!=1)||bytes.size()>16384)throw new IllegalStateException();
            result.putString("snapshot",Base64.encodeToString(bytes.toByteArray(),Base64.NO_WRAP));finish(Activity.RESULT_OK,result);
        }catch(Exception e){result.clear();result.putString("status",activeFailure==null?failure:activeFailure);finish(Activity.RESULT_CANCELED,result);}
    }
    private void walkActive(AccessibilityNodeInfo n,XmlSerializer xml,int depth)throws Exception{
        activeNeed(++nodes<=240&&depth<=40,"ACTIVE_BOUND");activeNeed(PRODUCT.contentEquals(n.getPackageName()),"ACTIVE_FOREIGN");
        String id=n.getViewIdResourceName(),cls=n.getClassName()==null?"":n.getClassName().toString();
        String key=id!=null&&id.startsWith(PREFIX)?id.substring(PREFIX.length()):"";
        activeNeed(!("android.widget.EditText".equals(cls)&&n.isFocused()),"ACTIVE_EDIT_FOCUS");
        if(n.isVisibleToUser()){
            String label=null;boolean field=false;
            switch(key){
                case "capture_status":case "capture_elapsed":field=true;break;
                case "capture_photo":label="Take photo";break;
                case "capture_add_note":label="Add note";break;
                case "capture_mark":label="Mark important moment";break;
                case "capture_pause":label="Pause microphone";break;
                case "capture_finish":label="Finish meeting";break;
                default:break;
            }
            if(adaptive&&!field&&label==null){
                String text=n.getText()==null?"":n.getText().toString(),desc=n.getContentDescription()==null?"":n.getContentDescription().toString();
                if("Meeting elapsed (includes breaks)".equals(text)){
                    activeNeed(!captionSeen&&"android.widget.TextView".equals(cls)&&desc.isEmpty()&&!n.isClickable()&&(id==null||id.isEmpty()),"ACTIVE_ACTION");
                    captionSeen=true;
                    if(!activeSettling){emit(n,xml,"",cls,text,desc);xml.endTag(null,"node");}
                }else if(desc.startsWith("Persisted ")&&desc.contains(" entry, meeting elapsed ")){
                    // Only the two explicit synthetic journal moments in this capture.
                    String kind=desc.startsWith("Persisted note entry, ")?"note":desc.startsWith("Persisted highlight entry, ")?"highlight":"";
                    activeNeed(!kind.isEmpty()&&badgeTypes.add(kind)&&badgeTypes.size()<=2&&"android.widget.TextView".equals(cls)&&!n.isClickable()&&(id==null||id.isEmpty()),"ACTIVE_ACTION");
                    String prefix="Persisted "+kind+" entry, meeting elapsed ",type="note".equals(kind)?"Note":"Mark";
                    boolean valid;
                    if((prefix+"unavailable").equals(desc))valid=(type+"\nTime ?").equals(text);
                    else{
                        String suffix=" seconds including breaks";
                        String number=desc.startsWith(prefix)&&desc.endsWith(suffix)?desc.substring(prefix.length(),desc.length()-suffix.length()):"";
                        activeNeed(number.matches("0|[1-9][0-9]{0,5}"),"ACTIVE_ACTION");long seconds=Long.parseLong(number);activeNeed(seconds<360000,"ACTIVE_ACTION");
                        String offset=seconds<3600?String.format(java.util.Locale.ROOT,"%02d:%02d",seconds/60,seconds%60):String.format(java.util.Locale.ROOT,"%dh%02dm",seconds/3600,seconds%3600/60);
                        valid=(type+"\n+"+offset).equals(text);
                    }
                    activeNeed(valid,"ACTIVE_ACTION");
                    if(!activeSettling){emit(n,xml,"",cls,text,desc);xml.endTag(null,"node");}
                }
            }
            if(field||label!=null){
                activeNeed(selected.add(id),"ACTIVE_DUPLICATE");
                String text=n.getText()==null?"":n.getText().toString(),desc=n.getContentDescription()==null?"":n.getContentDescription().toString();
                if(field){
                    activeNeed("android.widget.TextView".equals(cls),"ACTIVE_CLASS");
                    if("capture_status".equals(key)){
                        activeNeed(desc.isEmpty(),"ACTIVE_STATUS_DESC");
                        boolean clean="Microphone recording\nSynthetic product capture A".equals(text)||"Paused · microphone off\nSynthetic product capture A".equals(text);
                        // Rated as settling only for exact two-line fixture presentation from
                        // MainActivity's known busy/uncertain copy. Fault/diagnostic/foreign text
                        // is never exported or retried as a transient state.
                        boolean pending=text.matches("(?:Microphone recording|Paused · microphone off|Microphone status unconfirmed · Pause available)\\n(?:RECORDING|PAUSED|STARTING) • Synthetic product capture A • [0-9]{1,3} saved items");
                        activeNeed(clean||pending,"ACTIVE_STATUS");if(pending)activeSettling=true;
                    }else{
                        String prefix="Meeting elapsed (includes breaks): ";
                        boolean clean=text.matches("(?:[0-9]{2,}:)?[0-5][0-9]:[0-5][0-9]")&&(prefix+text).equals(desc);
                        boolean pending="--:--".equals(text)&&(prefix+"unavailable").equals(desc);
                        activeNeed(clean||pending,"ACTIVE_TIMER");if(pending)activeSettling=true;
                    }
                }else activeNeed("android.widget.Button".equals(cls)&&desc.isEmpty()&&(label.equals(text)||"capture_pause".equals(key)&&"Resume recording".equals(text)),"ACTIVE_ACTION");
                Rect bounds=new Rect();n.getBoundsInScreen(bounds);activeNeed(bounds.left>=0&&bounds.top>=0&&bounds.right<=720&&bounds.bottom<=1280&&bounds.left<bounds.right&&bounds.top<bounds.bottom,"ACTIVE_BOUNDS");
                // A settling read carries no snapshot across the helper boundary.
                if(!activeSettling){emit(n,xml,id,cls,text,desc);xml.endTag(null,"node");}
            }
        }
        for(int i=0;i<n.getChildCount();i++){
            AccessibilityNodeInfo c=n.getChild(i);if(c==null)continue;
            try{walkActive(c,xml,depth+1);}finally{c.recycle();}
        }
    }
    private void walk(AccessibilityNodeInfo n,XmlSerializer xml,boolean inRegion,int depth)throws Exception{
        if(++nodes>240||depth>40||!PRODUCT.contentEquals(n.getPackageName()))throw new IllegalStateException();
        String id=n.getViewIdResourceName(),cls=n.getClassName()==null?"":n.getClassName().toString();
        boolean scroll=n.isVisibleToUser()&&"android.widget.ScrollView".equals(cls);
        if(scroll){if(inRegion||++regions!=1)throw new IllegalStateException();emit(n,xml,"","android.widget.ScrollView","","");}
        boolean inside=inRegion||scroll;
        boolean isAdd=(PREFIX+"capture_add_note").equals(id),isNote=(PREFIX+"capture_note").equals(id),isSave=(PREFIX+"capture_save_note").equals(id),isMark=(PREFIX+"capture_mark").equals(id);
        if("android.widget.EditText".equals(cls)&&n.isFocused()&&!isNote)throw new IllegalStateException();
        if(n.isVisibleToUser()&&(isAdd||isNote||isSave||isMark)){
            if(!inside||!selected.add(id))throw new IllegalStateException();
            String text=n.getText()==null?"":n.getText().toString(),desc=n.getContentDescription()==null?"":n.getContentDescription().toString();
            if(isNote){if(!"android.widget.EditText".equals(cls)||!"Quick note".equals(desc)||!(text.isEmpty()||"Quick note".equals(text)||"Synthetic fixture note A".equals(text)))throw new IllegalStateException();}
            else {if(!"android.widget.Button".equals(cls)||!desc.isEmpty()||!(isAdd?"Add note":isSave?"Save note":"Mark important moment").equals(text))throw new IllegalStateException();}
            emit(n,xml,id,cls,text,desc);xml.endTag(null,"node");
        }
        for(int i=0;i<n.getChildCount();i++){
            AccessibilityNodeInfo c=n.getChild(i);if(c==null)continue;
            try{walk(c,xml,inside,depth+1);}finally{c.recycle();}
        }
        if(scroll)xml.endTag(null,"node");
    }
    private static void emit(AccessibilityNodeInfo n,XmlSerializer xml,String id,String cls,String text,String desc)throws Exception{
        Rect r=new Rect();n.getBoundsInScreen(r);if(r.left<0||r.top<0||r.right>720||r.bottom>1280||r.left>=r.right||r.top>=r.bottom)throw new IllegalStateException();
        xml.startTag(null,"node");String[] keys={"package","resource-id","class","text","content-desc","visible-to-user","clickable","enabled","focused","focusable","scrollable","bounds"};
        String[] values={PRODUCT,id,cls,text,desc,"true",Boolean.toString(n.isClickable()),Boolean.toString(n.isEnabled()),Boolean.toString(n.isFocused()),Boolean.toString(n.isFocusable()),Boolean.toString(n.isScrollable()),"["+r.left+","+r.top+"]["+r.right+","+r.bottom+"]"};
        for(int i=0;i<keys.length;i++)xml.attribute(null,keys[i],values[i]);
    }
}
