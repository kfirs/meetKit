package com.inpersonmeetkit.app;

import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import static com.inpersonmeetkit.app.LocalHebrewPilotAuthorization.*;

/** Recheck pinned installed package artifact and every exact license/native
 * member. Trusted approval receipt is separately injected; SHA equality is
 * not a signer, licensing, device or runtime qualification decision. */
final class ProductHebrewDistribution {
    static final long MAX_APK_BYTES=512L*1024*1024, MIN_FREE_BYTES=160L*1024*1024;
    interface Source {
        Identity identity()throws Exception;
        String approvalReceiptSha()throws Exception;
        boolean current()throws Exception;
        String abi()throws Exception;
        long freeBytes()throws Exception;
        InputStream artifact()throws Exception;
        InputStream entry(String fixedPath)throws Exception;
    }
    private static final class Pin {final String path,sha;final long bytes;Pin(String p,long b,String s){path=p;bytes=b;sha=s;}}
    private static final Pin[] PINS={
        new Pin("assets/licenses/CC-BY-4.0.txt",17023,"d557539df68e771cc1eedcc91d13f70fca930e508d11eedcafa4b15db49e3744"),
        new Pin("assets/licenses/icefall-Apache-2.0.txt",11358,"cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
        new Pin("assets/licenses/kotlin-Apache-2.0.txt",11358,"cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
        new Pin("assets/licenses/onnxruntime-MIT.txt",1073,"2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c"),
        new Pin("assets/licenses/onnxruntime-third-party.txt",325054,"0e07b95f3a8d6230037707c5c4a2b554d12c4cb67369669ac255635528ffcee2"),
        new Pin("assets/licenses/sherpa-Apache-2.0.txt",11358,"cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
        new Pin("assets/licenses/zipformer-model-card.md",5003,"22682db4469f60a4da510fc6ee552696890f8dc8ef11c8b408df6f2813a8a9fa"),
        new Pin("assets/NOTICES.txt",1020,"4dfa4599e0505cb52f5a526f1f542adba2699b91e519ab2f9ab44886e5c784e3"),
        new Pin("lib/arm64-v8a/libonnxruntime.so",22249560,"33847ad43bffe204699fd4a27f7f3603452a8cdaf2f9a44983a0bc31ffcf2da1"),
        new Pin("lib/arm64-v8a/libsherpa-onnx-jni.so",6957408,"1df70a2f964d0a5d0ecc91c68fb989c2d3e65a012da20d64e7118994dac49853")
    };
    private static void check(Source s,Identity i,SealedAacPcm.Cancellation stop)throws Exception{need(!stop.canceled()&&!Thread.currentThread().isInterrupted()&&s.current()&&i.same(s.identity()));}
    private static void verify(InputStream in,long limit,long exact,String expected,Source s,Identity i,SealedAacPcm.Cancellation stop)throws Exception{
        need(in!=null);try(InputStream source=in){
            MessageDigest digest=MessageDigest.getInstance("SHA-256");long count=0;byte[] b=new byte[65536];
            for(int n;(n=source.read(b))!=-1;){check(s,i,stop);need(n>0);count+=n;need(count<=limit);digest.update(b,0,n);}
            StringBuilder sha=new StringBuilder();for(byte x:digest.digest())sha.append(String.format(Locale.ROOT,"%02x",x&255));
            need(count>0&&(exact<0||count==exact)&&expected.equals(sha.toString()));
        }
    }
    static String verify(Source s,Identity i,SealedAacPcm.Cancellation stop)throws Exception{
        need(s!=null&&i!=null&&stop!=null);check(s,i,stop);String proof=sha(s.approvalReceiptSha());
        need("arm64-v8a".equals(s.abi())&&s.freeBytes()>=MIN_FREE_BYTES);
        verify(s.artifact(),MAX_APK_BYTES,-1,i.artifactSha,s,i,stop);
        for(Pin p:PINS){check(s,i,stop);verify(s.entry(p.path),p.bytes,p.bytes,p.sha,s,i,stop);}
        LocalTranscriptLab.verifyPinnedAssets(n->s.entry("assets/models/"+n),()->{
            try{check(s,i,stop);return false;}catch(Exception unavailable){return true;}
        });
        need(proof.equals(s.approvalReceiptSha()));check(s,i,stop);return proof;
    }
}
