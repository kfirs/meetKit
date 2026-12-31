package com.inpersonmeetkit.app;
import android.content.Context;import android.security.keystore.KeyGenParameterSpec;import android.security.keystore.KeyProperties;import android.util.Base64;
import java.security.KeyStore;import javax.crypto.*;import javax.crypto.spec.GCMParameterSpec;
final class Secrets {
    private static final String ALIAS="meeting-upload-aes";
    private static synchronized javax.crypto.SecretKey key(boolean create)throws Exception{
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);if(!ks.containsAlias(ALIAS)){
            if(!create)throw new java.security.KeyStoreException("Stored key unavailable");
            KeyGenerator g=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");
            g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setRandomizedEncryptionRequired(true).build());g.generateKey();
        }
        java.security.Key key=ks.getKey(ALIAS,null);if(!(key instanceof javax.crypto.SecretKey))throw new java.security.KeyStoreException("Stored key unavailable");return (javax.crypto.SecretKey)key;
    }
    static String put(Context c,String secret)throws Exception{
        if(secret.trim().isEmpty())throw new IllegalArgumentException("Token required");String id=MeetingStore.id();Cipher ci=Cipher.getInstance("AES/GCM/NoPadding");ci.init(Cipher.ENCRYPT_MODE,key(true));ci.updateAAD(id.getBytes(java.nio.charset.StandardCharsets.UTF_8));byte[] enc=ci.doFinal(secret.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        if(!c.getSharedPreferences("secrets",0).edit().putString(id,Base64.encodeToString(ci.getIV(),Base64.NO_WRAP)+":"+Base64.encodeToString(enc,Base64.NO_WRAP)).commit())throw new java.io.IOException("Could not store secret");return id;
    }
    static String get(Context c,String id)throws Exception{
        String s=c.getSharedPreferences("secrets",0).getString(id,null);if(s==null)throw new IllegalStateException("Missing token");String[] p=s.split(":");Cipher ci=Cipher.getInstance("AES/GCM/NoPadding");ci.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Base64.decode(p[0],Base64.NO_WRAP)));ci.updateAAD(id.getBytes(java.nio.charset.StandardCharsets.UTF_8));return new String(ci.doFinal(Base64.decode(p[1],Base64.NO_WRAP)),java.nio.charset.StandardCharsets.UTF_8);
    }
}
