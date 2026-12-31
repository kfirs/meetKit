package com.inpersonmeetkit.app;

import java.io.*;
import java.util.*;
import static com.inpersonmeetkit.app.VoiceModelRegistry.*;

/** Strict bounded binary metadata codec. No model bytes, audio, credentials or
 * graph execution. Decoding historical data does not authenticate a release. */
final class VoiceModelRegistryMetadata {
    static final int MAX_DESCRIPTOR=16384,MAX_APPROVAL=2048;
    private static final int DESCRIPTOR=0x564d4401,APPROVAL=0x564d4101;
    static byte[] descriptor(Descriptor d)throws Exception{
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        try(DataOutputStream o=new DataOutputStream(bytes)){
            o.writeInt(DESCRIPTOR);o.writeUTF(d.kind.name());o.writeUTF(d.model);o.writeUTF(d.revision);o.writeUTF(d.architecture);o.writeUTF(d.adapter);
            o.writeUTF(d.mode.name());o.writeUTF(d.configSha);o.writeUTF(d.runtime.engine);o.writeUTF(d.runtime.version);o.writeUTF(d.runtime.abi);o.writeUTF(d.runtime.artifactSha);
            o.writeInt(d.languages.size());for(String l:d.languages)o.writeUTF(l);
            o.writeUTF(d.input.name());o.writeUTF(d.output.name());o.writeUTF(d.license);o.writeLong(d.frames);o.writeInt(d.segments);o.writeLong(d.workingBytes);o.writeInt(d.maxItems);o.writeUTF(d.qualification.name());
            o.writeInt(d.assets.size());for(Asset a:d.assets.values()){o.writeUTF(a.name);o.writeUTF(a.role.name());o.writeLong(a.bytes);o.writeUTF(a.sha);}
            o.writeUTF(d.digest);
        }
        byte[] out=bytes.toByteArray();need(out.length<=MAX_DESCRIPTOR,"descriptor_bound");return out;
    }
    static Descriptor descriptor(byte[] raw)throws Exception{
        need(raw!=null&&raw.length>0&&raw.length<=MAX_DESCRIPTOR,"descriptor_bound");
        try(DataInputStream i=new DataInputStream(new ByteArrayInputStream(raw))){
            need(i.readInt()==DESCRIPTOR,"descriptor_version");Kind kind=Kind.valueOf(i.readUTF());String model=i.readUTF(),revision=i.readUTF(),arch=i.readUTF(),adapter=i.readUTF();
            Mode mode=Mode.valueOf(i.readUTF());String config=i.readUTF();
            VoiceModelRegistry.Runtime rt=new VoiceModelRegistry.Runtime(i.readUTF(),i.readUTF(),i.readUTF(),i.readUTF());
            int n=i.readInt();need(n>0&&n<=16,"language_bound");Set<String> languages=new TreeSet<>();for(int j=0;j<n;j++)need(languages.add(i.readUTF()),"duplicate_language");
            Input input=Input.valueOf(i.readUTF());Output output=Output.valueOf(i.readUTF());String license=i.readUTF();long frames=i.readLong();int segments=i.readInt();long memory=i.readLong();int items=i.readInt();
            Qualification q=Qualification.valueOf(i.readUTF());int count=i.readInt();need(count>0&&count<=32,"asset_bound");List<Asset> assets=new ArrayList<>();
            for(int j=0;j<count;j++)assets.add(new Asset(i.readUTF(),Role.valueOf(i.readUTF()),i.readLong(),i.readUTF()));
            Descriptor d=new Descriptor(kind,model,revision,arch,adapter,mode,config,rt,languages,input,output,license,assets,frames,segments,memory,items,q);
            need(d.digest.equals(i.readUTF())&&i.read()==-1&&Arrays.equals(raw,descriptor(d)),"descriptor_encoding");return d;
        }catch(IllegalArgumentException bad){throw new IOException("descriptor_encoding",bad);}
    }
    static byte[] approval(VoiceModelReleaseApproval.Approval a)throws Exception{
        ByteArrayOutputStream b=new ByteArrayOutputStream();
        try(DataOutputStream o=new DataOutputStream(b)){
            o.writeInt(APPROVAL);o.writeUTF(a.scopeSha);o.writeUTF(a.descriptorSha);o.writeUTF(a.keySha);o.writeLong(a.issued);o.writeLong(a.expires);
            byte[] sig=a.signatureBytes();o.writeInt(sig.length);o.write(sig);o.writeUTF(a.receipt());
        }
        byte[] out=b.toByteArray();need(out.length<=MAX_APPROVAL,"approval_bound");return out;
    }
    static VoiceModelReleaseApproval.Approval approval(byte[] raw)throws Exception{
        need(raw!=null&&raw.length>0&&raw.length<=MAX_APPROVAL,"approval_bound");
        try(DataInputStream i=new DataInputStream(new ByteArrayInputStream(raw))){
            need(i.readInt()==APPROVAL,"approval_version");String s=i.readUTF(),d=i.readUTF(),k=i.readUTF();long start=i.readLong(),end=i.readLong();int n=i.readInt();
            need(n>=256&&n<=512,"approval_signature_bound");byte[] sig=new byte[n];i.readFully(sig);
            VoiceModelReleaseApproval.Approval a=new VoiceModelReleaseApproval.Approval(s,d,k,start,end,sig);
            need(a.receipt().equals(i.readUTF())&&i.read()==-1&&Arrays.equals(raw,approval(a)),"approval_encoding");return a;
        }
    }
}
