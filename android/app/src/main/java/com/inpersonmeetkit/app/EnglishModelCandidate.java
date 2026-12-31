package com.inpersonmeetkit.app;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Unregistered English model candidate, not a pack/setup/worker grant.
 * Keep the existing Hebrew model receipt/witness namespace unchanged.
 * No network, JNI, directory creation, download or authority issuance. */
final class EnglishModelCandidate {
    static final String LANGUAGE="en";
    static final String REVISION="672fbf1b30579d6585301139bb363f42a0ad4a24";
    static final String FAMILY="zipformer2-int8-en-left128";
    static final String MODEL_TYPE="zipformer2";
    static final String RUNTIME_VERSION="2.0.4";
    static final String AAR_SHA="1a0408dd0b315e20c2f7a340476c56e5581e923f44e0dc38e9f7750640905efc";
    static final long MODEL_BYTES=72654782L;
    static final String PACK_NAMESPACE="local-model-pack-en-v1";
    private static final String[] names={"encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"};
    private static final long[] sizes={71083163L,1307236L,259335L,5048L};
    private static final String[] shas={
        "563fde436d16cf7607cf408cd6b30909819d03162652ef389c2450ced3f45ac1",
        "98da299f471e38bb4e1a8df579b8cc9122d6039576a77e357b3c60f17dd83b02",
        "d944208d660d67c8d72cd2acaeac971fa5ceb8c80e76c1968148846fedd6e297",
        "49e3c2646595fd907228b3c6787069658f67b17377c60aeb8619c4551b2316fb"};
    interface Source {Set<String> inventory()throws Exception;InputStream open(String role)throws Exception;}
    /** This probe requires a current explicit local test action at every bounded
     * read. It never asserts product owner or grants capture/processing. */
    interface Gate {void check()throws Exception;}
    static boolean productAvailable(){return false;}
    static boolean isExplicitEnglish(String selected){return LANGUAGE.equals(selected);}
    static Set<String> roles(){return Collections.unmodifiableSet(new LinkedHashSet<>(Arrays.asList(names)));}
    private static void need(boolean condition,String reason)throws IOException{if(!condition)throw new IOException(reason);}
    private static String hex(byte[] bytes){StringBuilder s=new StringBuilder();for(byte b:bytes){int v=b&255;s.append("0123456789abcdef".charAt(v>>>4)).append("0123456789abcdef".charAt(v&15));}return s.toString();}
    /** Digest of the candidate metadata only; not owner/install/receipt proof.
     * Versioned and domain-separated from existing Hebrew model versions. */
    static String fingerprint()throws Exception{
        StringBuilder s=new StringBuilder("meetmekit:english-model-candidate:v1\n");
        s.append(LANGUAGE).append('\n').append(FAMILY).append('\n').append(REVISION).append('\n')
         .append(MODEL_TYPE).append('\n').append(RUNTIME_VERSION).append('\n').append(AAR_SHA).append('\n')
         .append(MODEL_BYTES).append('\n');
        for(int i=0;i<names.length;i++)s.append(names[i]).append(':').append(sizes[i]).append(':').append(shas[i]).append('\n');
        return hex(MessageDigest.getInstance("SHA-256").digest(s.toString().getBytes(StandardCharsets.UTF_8)));
    }
    /** Explicit candidate integrity probe. No paths or arbitrary model revision
     * accepted, no writes. Caller must independently qualify source and gate. */
    static String verify(String selected,Source source,Gate gate)throws Exception{
        need(isExplicitEnglish(selected),"english_explicit_selection_required");
        need(source!=null&&gate!=null,"candidate_source_gate_required");
        gate.check();need(roles().equals(source.inventory()),"english_candidate_inventory");
        long total=0;byte[] buffer=new byte[65536];
        for(int i=0;i<names.length;i++){
            gate.check();MessageDigest hash=MessageDigest.getInstance("SHA-256");long read=0;
            try(InputStream input=source.open(names[i])){
                need(input!=null,"english_candidate_missing");
                while(true){
                    gate.check();int n=input.read(buffer);gate.check();if(n==-1)break;
                    need(n>0&&n<=sizes[i]-read,"english_candidate_size");
                    read+=n;hash.update(buffer,0,n);
                }
            }
            need(read==sizes[i]&&shas[i].equals(hex(hash.digest())),"english_candidate_digest");
            total+=read;
        }
        gate.check();need(total==MODEL_BYTES&&roles().equals(source.inventory()),"english_candidate_inventory");
        gate.check();return fingerprint();
    }
}
