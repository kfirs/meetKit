package com.inpersonmeetkit.app;

import android.content.Context;
import android.os.Build;
import android.system.StructStat;
import java.io.*;
import java.lang.reflect.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Host executes actual platform adapter entry guards using only synthetic
 * SDK integer/null sentinel inputs; Android SDK stub methods must not run. */
public final class ProductHebrewTrustApiGateTest {
    private static int checks;
    interface Work{void run()throws Exception;}
    private static void check(boolean ok){checks++;if(!ok)throw new AssertionError("api_guard_"+checks);}
    private static void held(Work work)throws Exception{
        try{work.run();throw new AssertionError("unexpected_api_admission");}
        catch(InvocationTargetException wrapper){check(wrapper.getCause() instanceof IOException&&"product_hebrew_api_unavailable".equals(wrapper.getCause().getMessage()));}
        catch(IOException denied){check("product_hebrew_api_unavailable".equals(denied.getMessage()));}
    }
    private static Method method(Class<?> c,String name,Class<?> arg)throws Exception{
        Method m=c.getDeclaredMethod(name,arg);m.setAccessible(true);return m;
    }
    public static void main(String[] args)throws Exception{
        String sha=String.join("",java.util.Collections.nCopies(64,"a"));
        ProductHebrewTrustIssuance.Pins pins=new ProductHebrewTrustIssuance.Pins("com.synthetic.local",sha,sha,sha);
        Method stamp=method(AndroidProductHebrewIdentity.class,"fileStamp",StructStat.class);
        Method signers=method(AndroidProductHebrewIdentity.class,"signers",Context.class);
        Method owner=method(AndroidProductHebrewIdentity.class,"ownerPath",Context.class);
        Method model=method(AndroidProductHebrewTrust.class,"modelStamp",File.class);
        Constructor<?> installed=AndroidProductHebrewIdentity.Installed.class.getDeclaredConstructors()[0];
        installed.setAccessible(true);
        for(int sdk=26;sdk<=28;sdk++){
            Build.VERSION.SDK_INT=sdk;
            held(()->AndroidProductHebrewIdentity.verify(null,null,null));
            held(()->stamp.invoke(null,(Object)null));held(()->signers.invoke(null,(Object)null));held(()->owner.invoke(null,(Object)null));
            held(()->AndroidProductHebrewIdentity.createOwner(null,null));
            held(()->AndroidProductHebrewIdentity.readOwner(null));
            held(()->AndroidProductHebrewIdentity.markRetirement(null,null,null));
            AndroidProductHebrewIdentity.Installed fake=(AndroidProductHebrewIdentity.Installed)installed.newInstance(null,null,null,null);
            check(!fake.current()); // no attempt to query package/signature/files
            held(()->model.invoke(null,(Object)null));
            ProductHebrewTrustIssuance.Tap tap=new ProductHebrewTrustIssuance.Tap(0);
            Gesture setup=new Gesture(Source.LOCAL_OWNER_UI,Action.ENABLE_LOCAL,"11111111-1111-4111-8111-111111111111",null);
            held(()->AndroidProductHebrewTrust.explicit(null,pins,tap,setup,()->false));check(tap.consume(0)); // no consent consumption on unsupported OS
            held(()->AndroidProductHebrewTrust.cold(null,pins,()->false));
            check(AndroidProductHebrewTrust.cold(null,null,()->false)==null); // default disabled stays disabled
            held(()->new AndroidProductHebrewSetupHost(null,null,null,null,false));
            held(()->new AndroidProductHebrewSetupHost.Distribution(null,null,null,null));
        }
        System.out.println("PRODUCT_HEBREW_TRUST_API_GUARD checks="+checks+" actual entry guards on synthetic API26–28; no Android runtime");
    }
}
