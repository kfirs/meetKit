package com.inpersonmeetkit.app;

import java.nio.charset.StandardCharsets;
import java.security.PublicKey;
import java.security.Signature;
import java.security.interfaces.RSAPublicKey;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Optional detached approval verifier, no shipped public key or credential.
 * Caller independently pins the release authority key and checks revocation/current owner. */
final class VoiceModelReleaseApproval {
    private static final long MAX_VALID_SECONDS=366L*24*3600;
    static final class Approval {
        final String scopeSha,descriptorSha,keySha;final long issued,expires;
        private final byte[] signature;
        Approval(String s,String d,String k,long start,long end,byte[] proof)throws Exception{
            scopeSha=sha(s);descriptorSha=sha(d);keySha=sha(k);
            need(start>=0&&end>start&&end-start<=MAX_VALID_SECONDS&&proof!=null&&proof.length>=256&&proof.length<=512,"approval_bounds");
            issued=start;expires=end;signature=proof.clone();
        }
        byte[] signatureBytes(){return signature.clone();}
        byte[] body(){return fields("voice-release-approval-v1",scopeSha,descriptorSha,keySha,issued,expires).getBytes(StandardCharsets.UTF_8);}
        String receipt()throws Exception{return digest(fields("voice-release-receipt-v1",new String(body(),StandardCharsets.UTF_8),hex(signature)));}
    }
    static String verify(Approval a,Scope scope,Descriptor descriptor,PublicKey pinned,long now)throws Exception{
        need(a!=null&&scope!=null&&descriptor!=null&&pinned instanceof RSAPublicKey,"approval_authority");
        int bits=((RSAPublicKey)pinned).getModulus().bitLength();
        need(bits>=2048&&bits<=4096&&a.signature.length==(bits+7)/8,"approval_key");
        need(a.keySha.equals(hex(java.security.MessageDigest.getInstance("SHA-256").digest(pinned.getEncoded())))&&
            a.scopeSha.equals(scope.digest)&&a.descriptorSha.equals(descriptor.digest)&&descriptor.qualification==Qualification.QUALIFIED&&
            now>=a.issued&&now<a.expires,"approval_scope_or_expired");
        Signature v=Signature.getInstance("SHA256withRSA");v.initVerify(pinned);v.update(a.body());need(v.verify(a.signature),"approval_signature");
        return a.receipt();
    }
}
